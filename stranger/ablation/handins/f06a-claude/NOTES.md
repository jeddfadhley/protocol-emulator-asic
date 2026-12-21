# f06a TALLY receiver

**Grade claimed: pass.** The firmware does the edge finding, timing windows,
burst counting, DAT level, framing, bit unpacking, padding, length and check
byte. The host only collects words: `0xFF00 | byte` is a message byte, `1` ends
a message the firmware found good, `2` means "error, drop the bytes since the
last end". It makes no writes while receiving.

## Programs

| Engine | File | Words | Of these, padding that never runs |
|---|---|---:|---:|
| 0 | `tally_clk.pasm`: CLK windows, pulse count, framing, errors | 413 | 139 |
| 1 | `tally_bits.pasm`: symbols to bytes, check byte, padding, length, FIFO | 228 | 66 |
| 2 | `tally_dat.pasm`: DAT edge rules | 45 | 0 |

`tally_clk` and `tally_bits` are unrolled by `gen_pasm.py`; the hand-in loads
only the `.pasm` files. `check.py` is the test. Neither is used by `handin.py`.

- Engine 0 stamps TIME 8 ticks after each edge and reads it 1 tick after the
  next, so lengths are exact to one clock. It classifies a low at its end,
  except after an end marker, where it polls for 600 low clocks and then
  reports the message (there may be no further edge).
- Engines talk through flags: V0-V2 the symbol, EV "take it", CTL "it is
  start/end/error", DATE and DERR from engine 2, NEQ private to engine 1.
- A byte is sent to the host only when the next one is complete, so the check
  byte is never sent.

## How it was checked

`check.py` holds a signal generator and a plain reference decoder, both written
from TASK.md. It ran 408 signals on the model through the kit's own
`rxcommon.run`, all as expected:

- 48 random tests of 8 to 16 messages: rate 0.97, 1.03 and random between,
  jitter +-2 samples on every edge, message gaps from 1000 up to 25,000, DAT
  edges nominal, as early or as late as the 20-sample rule allows, or anywhere
  between; half of them with 220 clocks added to each host access.
- Fastest and slowest data (all 0x00, all 0xFF), 1 and 15 bytes, minimum gaps,
  and message gaps up to 100,000, with and without the 220 clocks.
- The receiver's exact windows, all combinations: high 40/60, low 40/60,
  burst gap 160/240, boundary 600 (601 with high 40, see below) and 1000.
- Single faults in one message: run lengths one outside each window, DAT edges
  around the 20-sample limits, DAT pulses inside bursts, wrong check byte,
  padding, symbol count, length and markers. The bad message was not returned;
  the good ones around it were, except as noted below.

Four of the signals also went through `run_receive.py` under
`ablation_check.py`, each plain and with `--slow 220`: all messages right,
rules OK, `ABLATION RULE: OK`. The RTL is not available here, so it was not run.

## Known limits (none concerns a signal a TALLY sender can make)

- After a boundary of exactly 600, engine 0 sees the next rise 1 clock late,
  so a first pulse of exactly 40 is then rejected. From 601 on it is exact.
- After a message cut off without an end marker, the error is found at the next
  rise, and the message that starts there is dropped too. At the end of a
  capture a cut-off message is simply never reported.
- A glitch that starts and ends within about 39 clocks after a CLK edge, or
  DAT pulses of a few clocks, can go unseen.
- Lengths are modulo 65,536 clocks (TIME). This matters only for a pause in the
  middle of a message, which is an error anyway.
- Error 1 (first and last sample not idle) is not checked: the firmware cannot
  know which sample is the last.
- The host may make about 16 reads per message plus 64, and 4 more per byte. It
  spreads them over `info["clocks"]`, waiting at most 1,700 clocks inside a
  message and 4,000 between messages so the 4-word FIFO cannot overflow. Average
  message gaps far above 60,000 clocks would exhaust the reads.

## Unavailable features I would have used

- **Wait timeouts**: to detect the 600-clock low after an end marker. Instead:
  a counted `jmp pin` / `jmp x--` loop.
- **Packet RAM and DMA**: to buffer messages so the host could read them late
  and only when good. Instead: the 4-word FIFO, paced host polling, and a
  good/bad word after the bytes.
- **CRC register**: as a spare register in engine 1. Instead: the multiply
  unit's ACC counts bytes and its LGQ holds "last byte matched". The CRC unit
  itself does not fit this check byte (a rotate and XOR by bytes).
- The line decoder and late pin writes would not have helped.

## The manual: hard, missing or unclear

- isa.md 2.5 / MOV ops: there is no XOR or AND, and no hint for one. I used
  "bit 0 of a sum of two bits" (`mov x, ::osr`, `mov x, x + y`, `in x, 1`).
- isa.md section 3 and programming.md "Syntax": constants above 31 are costly
  in a tight path. Doubling with `mov y, y + y` and negating with `~` helps;
  the manual shows only the ISR method. That `x + x` is legal had to be
  inferred from "add a source".
- programming.md "Syntax": there is no page-align directive, so unrolled code
  needs padding worked out by hand or by a script.
- isa.md 2.5: `wake` takes one condition, and only `JMP_PIN` can be a pin in
  it, so watching two pins needs one of them there and the other in the `wait`.
- isa.md 8.3: `mac.bias` with value 1 (clear ACC) touches no RAM but is
  unavailable here; `mac.mul` with 0 clears ACC instead.

Decided unsure: engine 1 pushes with a blocking `push`, so a late host delays
it (by up to about 150 clocks without loss) instead of losing a word at once.
