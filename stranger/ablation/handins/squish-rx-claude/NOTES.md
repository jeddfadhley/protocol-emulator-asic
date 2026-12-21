# squish-rx: notes

**Claimed grade: pass.** The firmware does the edges, timing, bits, snaps,
bytes, framing and all of the spec's error checks. The host strips a tag from
each word and appends the byte to a list.

## Programs (170 instructions)

| Program | Engine | Instructions | Job |
|---|---|---|---|
| `symbols.pasm` | 0 | 114 (6 are padding) | times every flip with `TIME`, turns symbols into bits, checks every symbol |
| `bytes.pasm` | 1 | 38 | bits to bytes, bit count, end-of-message word |
| `idle.pasm` | 2 | 18 | reports a wire that has been still for 250+ samples |

- **No division.** Engine 0 keeps P = 5 x the last symbol's length. The next
  spacing d must satisfy d - P in 4..6 (bit 1) or -6..-4 (bit 0). It measures
  every d from flip to flip, so jitter does not add up.
- **Walls.** At P = 40 or 80 it moves to a second loop that accepts only
  59..61 (also used for the reference symbol).
- **Engine links.** Event flags only, listed at the top of `symbols.pasm`.
- **Words to the host.** `0x100 | byte`, then `0x200` (message good) or `0x300`
  (message had an error). No word is 0, so reading an empty FIFO is
  unambiguous and no status polls are needed. The host drops a message that
  ends in `0x300`.

## How it was checked

`test_squish.py` has a sender written from TASK.md and plays it through the
kit's own `rxcommon.run` on the model. It reproduces both of TASK.md's symbol
examples. All results below are for the final files.

| Check | Result |
|---|---|
| 90 captures of 8-16 messages, 1-16 bytes, random and extreme bytes, both rest levels. Symbols all -1, all 0, all +1, random -1/0/+1, random -1/+1. Gaps all 250, 250-460, 250-5,000. Half with `--slow 220` timing | 90/90, at most 49% of the read limit |
| Densest word streams (all symbols -1, all gaps 250, slow host), 6 patterns | all right |
| Every gap from 250 to 699 | 450/450 |
| Gaps of 65,535 to 65,785, where the 16-bit `TIME` wraps | 7/7 |
| Altered messages (one spacing changed to 20..249, or a wrong ending), compared with the spec's receiver written in Python | 1,449/1,449 agree; 1,394 of them had to be rejected |
| `ablation_check.py` with `run_receive.py`, 16 messages, normal and `--slow 220` | 16/16, rules OK, ABLATION RULE OK |

Not checked: the RTL (not available here). Flips closer than about 35 samples
are outside the spec's symbols and can be missed; TASK.md calls such a capture
invalid, and a flip pair that short could go unreported.

## Unavailable features

- **Wait timeouts** are what I would have used: `wait any edge 0 timeout` in
  engine 0 would find the end of a message. Instead, engine 2 polls the pin in
  a counted loop and raises flags after 250+ samples of stillness. If the next
  flip comes before that poll finishes, engine 0 sees d >= 250 itself and
  raises the end-of-message flag.
- **Packet RAM and DMA** would have buffered the words, so the host could
  read late. Instead the words go through the 4-word FIFO and the host reads at
  least every 1,100 clocks or so; the FIFO needs over 1,400 to overflow.
- The CRC unit, line decoder and late pin writes have no use here.

## Limits

The FIFO is small and reads are limited, so a signal with very long gaps would
use up the read limit. Worst case (8 one-byte messages): about 180 spare reads
of 1,100 clocks, or roughly 200,000 clocks (4 ms) in total. The host sleeps
longer between reads as `info["clocks"]` grows, up to 1,100.

## The manual: hard, missing or unclear

- **isa.md 2.5 / programming.md "Conditions".** There is no `x>y` or compare
  with a constant, so a range check costs 3-6 instructions. Fine once known.
- **programming.md "Syntax".** Constants above 31: the manual suggests building
  them in the ISR. `mov x, x + x` (doubling) is shorter and leaves the ISR
  free. isa.md allows it only by implication ("add a source"); a sentence
  would help.
- **programming.md "Syntax".** Jumps across a 64-word page need `ljmp` and
  hand padding; the assembler's error message made this easy to fix.
- **isa.md 2.5 `wake`.** Clear, but the wait's own flag and the armed flag have
  to be told apart afterwards by testing the armed one.

## Decisions made while unsure

- TASK.md does not say what `receive()` returns for a message with an error
  (it calls the whole capture invalid). I leave that message out.
- `receive()` returns as soon as the k-th end-of-message word arrives, and
  gives up 20,000 clocks after the signal's end if one is missing.
