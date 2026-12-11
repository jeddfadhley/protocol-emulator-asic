# T55xx downlink on Chronium: notes

## Claimed grade: **pass**

All four commands (write / protected write, read / protected read, AOR wake,
reset) with all their bits come from the firmware. The host only pushes the
message's fields, one TX-FIFO word per field (32-bit values as two 16-bit
halves), plus one header word that says which command it is and whether a
password is given. It does not order bits, add the opcode bits, count
anything or time anything. Host words per message: reset 1, read 3 (5 with
password), wake 3, write 6 (8 with password), all under the
ceil(bits/8)+4 limit.

## Programs and instruction counts

| File | Engine | Words | What it does |
|---|---|---|---|
| `carrier.pasm` | 0, CLKDIV 7 (8 clocks per tick) | 4 | 125 kHz square wave on pin 8 (200 clocks high, 200 low). `skip flag 0` before the rising-edge `set` drops whole carrier periods while flag 0 is set: that is a gap. Raises flag 1 once per period. |
| `sequencer.pasm` | 1, CLKDIV 0 | 121 (pages 0 and 1, origin 0) | Reads the header and the fields, puts the command bits in order (`1`, p, [P], L or `0`, [D], A; wake `1 0 P`; reset `0 0`), and times everything in whole carrier periods counted with `wait 1 flag 1`. Sets or clears flag 0 right after a period tick, so the carrier picks the change up at its next period. |

Timing as generated (N carrier periods on = N − 0.5 FC edge to edge; N
periods dropped = a gap of N + 0.5 FC):

| Item | Periods | On the pin | TASK.md window |
|---|---|---|---|
| start gap | 20 | 20.5 FC | 10..50 |
| write gap | 12 | 12.5 FC | 8..30 |
| bit 0 field on | 24 | 23.5 FC | 16..31 |
| bit 1 field on | 56 | 55.5 FC | 48..63 |
| field on after write | 800 (+1 sync) | 800.5 FC | ≥ 764 |
| after reset | 320 (+1) | 320.5 FC | ≥ 256 |
| after read / wake | 96 (+1) | 96.5 FC | ≥ 64 |
| power-up, before the 1st command | 256 (+ waiting for the host) | ≥ 256.5 FC | ≥ 192 |

The hold after a command is done by the firmware before it takes the next
header, so it is also there after the last message. `finish()` waits until
the sequencer is stalled on the header `pull` with an empty FIFO (only
reads: free).

## How I checked the waveform

- `check.py` (in this folder) is my own decoder written from TASK.md: it
  takes pin 8 from a `run_handin.py --trace` file, finds edges, splits at
  edge-free times > 2 FC into field-on runs and gaps, decodes runs between a
  start gap and a > 64 FC field-on as bits (0: 16..31 FC, 1: 48..63 FC),
  checks every start/write gap window, every carrier rising-to-rising period
  within a run (333..500 clocks), the field-on time before every start gap
  against the previous command's minimum (192 before the first one), the
  field-on time after the last command, and compares the decoded bits with
  the expected bit string built from each message.
- Runs: a hand-picked set of 6 (the TASK.md example, protected write with
  P = 0x12345678 and D = 0xFFFFFFFF; reset; read; wake with P = 0; write with
  D = 0; protected read with P = 0xFFFFFFFF), and a random set of 10 (seed 7,
  30 % all-0 / all-1 values). Both: all messages decoded, all limits met,
  host rule OK. The carrier half-periods are exactly 200 clocks everywhere
  (19,606 of 19,606 intervals in the first run), and only pin 8 changes.
- Duration: about 4,500 FC (1.8 M clocks) for a protected write, so about
  20 such writes fit in the 40 M-clock limit; the 6-message run took 4.9 M
  clocks.

## Hard, missing or unclear in the manual, and what I decided

- **No call/return.** isa.md section 3 has `mov pc` / `out pc` but no
  subroutine call. I pass a return address in Y and return with `mov pc, y`.
  `set` takes only 5 bits and the assembler does not accept a label as a
  `set` operand (programming.md "Syntax" does not say which operands may be
  labels), so the return addresses are `.define`d trampolines at words 1–15
  (each an `ljmp` to the real return point). I checked that the defines
  match the assembled labels.
- **`skip` before `ljmp`.** `ljmp` is two instructions (`page` + `jmp`,
  isa.md "Program memory and pages"); a `skip` cancels only the `page`, and
  the `jmp` then goes to the wrong page. programming.md's instruction table
  does not warn about this. I avoid it (a short `jmp` to a local `ljmp`).
- **Flag syntax.** programming.md lists `set flag, <n>` with a comma, but
  `wait 1 flag 1` without one; `set flag 1` gives an unhelpful
  "list index out of range" error from the assembler.
- **Two-engine timing.** isa.md "Event flags" says an engine sees another
  engine's flag change one clock later. My design is far from that edge:
  the sequencer changes flag 0 a few clocks after a period tick, and the
  carrier reads it about 390 clocks later. At the start of every command I
  clear flag 1 and wait for a fresh tick, so a tick left set while the
  sequencer was idle cannot shorten the start gap.
- **Decided unsure:**
  - How the host names the command. I send it as a header word with one bit
    for write, read and reset (none of them set = wake) and one bit for
    "password given". The opcode bits (`1`, `0`), the bit order and the
    "`0` instead of L for read" rule are all in the firmware.
  - Chosen timings are the datasheet's typical values (start gap and write
    gap a bit longer than the minimum, bits at the window centres), not the
    shortest. The gaps and field-on times are whole carrier periods (± 0.5
    FC from the edge-to-edge rule), so they do not jitter.
  - Before the first command the field has been on since setup (256+
    periods). The pin is low and has no edges before the carrier starts.
