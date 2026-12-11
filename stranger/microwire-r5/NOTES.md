# Microwire (93LC46B, x16) on Chronium — notes

## Claimed grade: pass

All seven instructions (EWEN, EWDS, ERAL, WRAL, ERASE, WRITE, READ with 1-4
words) are put on the wire by firmware. The host passes only the message's
fields:

- word 0: `[15:12]` command index, `[11:6]` addr, `[5:3]` words (READ only);
  the index is just the command's position in TASK.md's list (EWEN = 2 ...
  READ = 8; it starts at 2 because `out pc, 4` jumps to that word and words
  0-1 are the main loop). It is an enumeration, not the opcode: the firmware
  turns it into the start bit, opcode and the `XXXX`/`11`/`10`/`01`/`00`
  extension bits.
- word 1 (WRITE, WRAL): the data word as given.

So 1 or 2 host writes per message (limit 5-7). The host never computes bits,
timing or the busy wait. `finish()` only reads STATUS (no writes).

## Programs

`microwire.pasm`, engine 0, CLKDIV 49 (1 tick = 1 µs), side-set 1 (SK).
92 words: **75 instructions** + 17 `.word 0` padding words (unreachable) so
that page 1 starts at word 64. Page 0 (47 words): main loop, command table,
header build and send. Page 1 (28 words): post-header routines (READ clocks,
data bits, erase/write wait), reached by `page 1` + `mov pc, y`; the wrap
window (0..91) brings page 1 back to `main` at word 0.

Waveform per message:
- CS rises with SK low and DI low; SK cell = 1 µs low (DI changes as SK falls)
  + 1 µs high: SK period 2 µs (500 kHz), TCKH = TCKL = 1000 ns,
  TDIS = TDIH = 1000 ns, TCSS = 2 µs, SK low ≥ 1 µs before CS falls, CS low
  ≥ several µs between messages.
- Start bit, 2 opcode bits, 6 address bits; then 16 data bits (WRITE/WRAL), or
  16 × words clocks with DI low (READ). DO is not read.
- Erase/write cycle: event flag 0 tracks "writes enabled" (set by EWEN, cleared
  by EWDS, clear at setup = power-up state). After WRITE/ERASE/ERAL while
  enabled the firmware waits 6168 ticks (6.168 ms) from CS falling before
  going back for the next message; after WRAL 15420 ticks (15.42 ms). No wait
  when writes are disabled (the device ignores the write and is not busy), so
  the 200 ms budget is not spent on nothing. Ready/busy polling is not used:
  the model's cycles last exactly the maximum, so polling would gain nothing,
  and fixed waits do not depend on DO.

## How I checked the waveform

`check.py` (my own decoder, written from TASK.md and the data sheet as I know
it) reads `run_handin.py --trace` output and checks: one CS-high period per
message; CS rises and falls with SK low; no SK movement while CS low; the bits
sampled on every SK rising edge equal the expected start/opcode/address/data/
READ-dummy bits; TCSS ≥ 100 ns, TCKH ≥ 250 ns, TCKL ≥ 200 ns, SK period ≥ 500 ns,
TDIS/TDIH ≥ 100 ns, TCSL ≥ 250 ns; the next start bit no earlier than 6 ms
(15 ms for WRAL) after the CS fall of an erase/write sent while enabled; run
≤ 10 M clocks. `mkmsgs.py` makes random message lists (first EWEN, all
commands, edge addresses 0/63, data 0/FFFF/AAAA/5555/random, words 1-4).
I also checked that the checker fails a mutated trace (one DI edge flipped:
it reports the bad bit and the TDIS violation), and read the first message by
eye in the trace (EWEN = `1 00 11 0000`, SK rising every 100 clocks, CS
falling 150 clocks after the last SK fall).

### Runs (all `host rule: OK`, checker `OK`)
- `.tmp/m0.json`: 11 messages, every command, READ with 1-4 words, addresses
  0/63, writes after EWDS (no wait): 43,762 clocks.
- seed 2, 14 messages (enabled WRITE x3, WRAL x2 (one disabled), ERAL disabled,
  EWEN/EWDS repeats): 1,432,062 clocks (28.6 ms), 1-2 host writes each.
- seed 7, 16 messages (enabled WRITE x4, WRAL, ERAL, READ 1-2 words, writes
  after EWDS, re-EWEN): 2,365,012 clocks (47.3 ms).

Not checked here: the RTL (not available to me; the manual says the model
matches it every clock) and the judge's EEPROM model on DO (my firmware never
reads DO, so its behaviour cannot change the waveform).

Time budget: each enabled erase/write costs ~6.2 ms (WRAL ~15.4 ms), so a
run with more than about 30 enabled writes would pass 200 ms; that limit is
the device's own write time, which the judge's model holds at its maximum.

## Manual: hard, missing or unclear

- isa.md "Program memory and pages": clear, but the 64-word page limit is
  easy to hit; the assembler only says "jump target in another page". There is
  no `.org`/align directive, so I padded with `.word 0` and assert the label
  address in handin.py.
- programming.md "Syntax": `set` takes only numbers/`.define`s, not labels, so
  a computed jump (`mov pc, y`) needs a table at a known address.
- isa.md 3 "Pin writes": "side-set wins over the instruction's own pin write"
  — I assumed per pin (a `set pins` of CS/SK/DI with side-set SK changes CS
  and DI and leaves SK to side-set). The trace confirms it.
- Simulation speed (not the manual): the Python model runs ~70 k clocks/s,
  so a 30 ms run takes minutes; only a few long runs were possible.
- The host-side `bench.send()` helper (sw/pemu/hostapi.py) gives up after
  100,000 STATUS polls (~6 ms), shorter than a 15 ms WRAL wait; I poll with
  my own loop.
- Decided: READ data on DO is not captured (TASK.md says it need not be).
- Decided: the busy wait follows the device's write-enable state (EWEN/EWDS),
  as TASK.md says the device is busy only for writes sent while enabled.
