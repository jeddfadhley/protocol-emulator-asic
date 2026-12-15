# AUD branch-trace transmitter on Chronium: notes

## Claimed grade: **pass**

The firmware does all of the protocol work: AUDCK, AUDSYNC, the command
nibbles, choosing the size (4/8/16/32 bits) by comparing with the previous
address, and putting the nibbles on the wire lowest first. The host only
passes each address as two 16-bit words, A[31:16] then A[15:0] (2 host writes
per message, limit 8; `finish()` uses 0 writes and only reads STATUS and PC1).

## Programs and instruction counts

| File | Engine | Words | What it does |
|---|---|---|---|
| `audck.pasm` | 0, CLKDIV 0 | 3 | AUDCK on pin 8 by side-set: 2 clocks low, 2 clocks high, forever (80 ns, 12.5 MHz) |
| `audtx.pasm` | 1, CLKDIV 1 | 64 (one full page) | AUDSYNC (side-set, pin 9) and AUDATA0-3 (`set`/`out`, pins 10-13); keeps the previous address; size choice; output |

How it works:

- Both engines are enabled and restarted by one CTRL write, so they tick in
  lock step (isa.md 2.1, "Enable, restart and step"). Engine 1 ticks every 2
  clocks, so its even ticks fall exactly on the AUDCK falling edges and its
  odd ticks on the rising edges. Every pin write in `audtx.pasm` (and every
  change of the AUDSYNC side-set value) is on an even tick, so AUDSYNC and
  AUDATA change in the same clock as AUDCK falls and are stable for the 2
  low clocks before each rise and the 2 high clocks after it.
- No instruction in engine 1 can stall: each `pull` is preceded by a 2-tick
  `skip txdata` / `jmp` loop, so the tick parity is static on every path
  (annotated E/O per line in the source). The AUDCK engine is independent, so
  the clock is free-running regardless of what the data engine or the host
  does.
- The previous address lives in the CRC register (V = upper half,
  H = lower half, swapped with `mov crc, crc swap`; CRC_IN/CRC_OUT off).
  Upper 16 compared with `skip x==y`; for the lower half the OSR (OUT_RIGHT,
  `out null, 4/8`) shifts both values right by 4 and 8 for the 28- and
  24-bit comparisons. The first message takes a path that preloads the
  "previous" upper half with the complement of the new one, so it always
  goes out as 32 bits.
- After each address one cycle of AUDSYNC high / 0011 is always output before
  the next command (TASK.md allows 0011 or the next command straight away).

## How I checked the waveform

- `check_aud.py` (in this folder) is a decoder written from TASK.md only. From
  a `run_handin.py --trace` file it checks: AUDCK exactly 2 high + 2 low
  clocks every period from its first rise to the end of the trace; AUDSYNC/
  AUDATA never change in a clock where AUDCK is high, and are equal in the
  clock before, the clock of and the clock after every rise; at each rise
  with AUDSYNC high, AUDATA is 0011 or a command; AUDSYNC is low for exactly
  the command's 1/2/4/8 nibbles; the reconstructed addresses (lower nibbles
  merged into the previous address) equal the messages in order, and each
  size equals the size TASK.md's rule demands (a separate implementation of
  the rule, `expected_sizes`).
- `gen_msgs.py` makes message lists that cover all four sizes, repeats of the
  same address (4 bits), 0, 0xFFFFFFFF, single-bit changes at bits 31, 16,
  15, and the TASK.md example 0xFFFF8A3C.
- Results: 3 random lists of 300 messages through `stranger/kit/run_handin.py`
  (the judge's host rule: "host rule: OK", 2 writes per send): all OK.
  0, 1 and 2 messages (0xFFFFFFFF twice -> sizes 32, 4): OK.
- Slow host (as over SPI on the RTL): `.tmp/slow.py` delays every host write
  and read by 0-400 clocks at random and sometimes pauses 0-2000 clocks
  between messages; 4 runs of 300 messages all decode correctly with no
  timing violation (this exercises the wait-for-second-word loop).
- The checker rejects corrupted traces (`.tmp/mutate.py`: a flipped AUDATA
  bit, a data change moved into the AUDCK-high phase, a truncated recording).
- I did not run the RTL (not available here). The design relies only on
  documented, cosim-checked behaviour (lock-step restart, side-set, skip).

## Manual: hard, missing or unclear; decisions

- **Page size (isa.md 3, "Program memory and pages").** The data program came
  out at 71 words first; the assembler then refuses a `jmp` across the page
  boundary. I compressed it to exactly 64 words (shared tail, first message
  merged into the main path) rather than use `ljmp` with its extra tick,
  which would have complicated the tick parity.
- **Phase of two engines with different CLKDIV (isa.md 2.1).** The manual
  gives tick times "w + 1 + m(N + 1)" for one engine and says engines restarted
  by one write tick together; that two engines at CLKDIV 0 and 1 then keep a
  fixed relative phase follows from it, but is not said outright. I relied
  on it and confirmed it on the model (the checker would see any slip).
- **Side-set is mandatory on every instruction** once `.side_set` is used
  (programming.md, Syntax), and is not written during delay ticks (isa.md
  2.1). There is no optional side-set as in RP2040 PIO; the manual does not
  say so explicitly. This is why AUDCK cannot share an engine with a
  program that stalls, and why I used a second engine for the clock.
- **No "TX FIFO holds 2 words" test.** Only `txdata` (>= 1 word) exists
  (isa.md 2.5), so the program polls before each of the two pulls.
- **skip polarity**: `skip cond` cancels the next instruction when cond
  holds (isa.md 2.5). Clear in the manual; I got it backwards once in my
  own code and the checker caught it.
- **Host API**: `bench.send()` (FIFO-level polling) is in `sw/pemu/hostapi.py`,
  not in the manual; I used it so that a full TX FIFO never drops a word.
- **Decision, timing at the falling edge.** In the per-clock recording,
  AUDSYNC/AUDATA change in the same clock as AUDCK goes low. I read "may
  change only while AUDCK is low" as allowing that (TASK.md: "output on the
  AUDCK falling edge"); they are then stable 40 ns before and 40 ns after
  each rise.
- **Decision, before the first rise.** Setup drives AUDCK low, AUDSYNC high
  and AUDATA 0011 through PIN_OUT before the engines start; the first AUDCK
  rise comes at restart + 4 clocks, so the first high phase is full length.
- **Decision, first message.** Always 32 bits (TASK.md), even if it happens
  to equal the chip's power-up register contents.
