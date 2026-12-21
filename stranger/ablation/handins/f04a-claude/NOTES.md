# QUARUN (f04a) receiver: notes

**Grade claimed: pass.** Edges, run timing, class windows, flags, stuffing, tail,
idle, symbols to bytes, length and CRC-8 are all done in firmware. The host reads
a status word (the message's length), then that many bytes, two to a word. When
the length is odd, the low byte of the last word is the check byte, already
checked on the chip, and the host leaves it out by the length.

## Programs

| File | Engine | Words | Job |
|---|---|---|---|
| `runs_a.pasm` | 0 | 250 (49 of them page padding) | times each run, classifies it, does the framing, stores payload words 0-3, sends symbols and events to engine 1 through flags 0-3 |
| `runs_b.pasm` | 2 | 250 (same padding) | the same run timing in step, no flag writes, stores payload words 4-7 (made from `runs_a.pasm` by `gen_b.py`) |
| `check.pasm` | 1 | 81 | CRC-8, symbol count, status word |

- **Timing a run.** After `wait any edge`, `~time` goes to OSR at a fixed tick, so
  every length is exact to one sample. The windows are the exact ones of TASK.md,
  without rate tracking. The longest path from an edge to the next wait is 33 ticks,
  and the shortest legal run is 43.
- **CRC without CRC unit or XOR.** ISR holds the LFSR's past feedback bits; the
  next one is data ^ f(i-3) ^ f(i-5) ^ f(i-6) ^ f(i-7) ^ f(i-8). Bit 0 of a sum is
  the XOR of the bits 0, so `mov x, x + osr` on shifted copies does it. The check
  byte is right when the last 8 feedback bits are 0. At most 34 ticks a symbol.
- **FIFO room.** The two data FIFOs hold one whole 16-byte message, so the host
  can poll every 1,150 clocks. With long gaps that would use too many reads, so
  the host then polls more slowly and looks at engine 0's FIFO level instead.

## Unavailable features I would have used

- **CRC unit**: for the check byte. Instead: the sums above, on an engine of its own.
- **Packet RAM and DMA**: to buffer whole messages, so that the host could be slow.
  Instead: a second copy of the slicer, only for its FIFO, and paced polling.
- **Wait timeouts**: for the 600-sample idle and for frames cut off in the middle.
  Instead: a counted `jmp pin` loop for the idle; a run that never ends is only
  judged at its next edge (see "Decided" below).
- Line decoder and half-clock writes: no use for them here.

## How it was checked

`test_f04a.py` has a sender written from TASK.md, a decoder written from the
"Receiver (normative)" text, and the kit's host rule. The CRC code gives both of
TASK.md's worked values, and `[242]` gives the example's runs. All on the model;
I had no RTL. Host accesses were slowed by 0, 204 and 220 clocks. Results for the
final hand-in, no failures:

- `valid`: 125 captures of 8-16 messages of 1-16 bytes (random, all 0x00, all
  0xFF, mixes). Rate 0.97, 1.0, 1.03 or random between; jitter 0, random +-2
  samples, or every edge alternately +2/-2; gaps from 20 us up to 500 us.
- `stress`: 83 captures: 16 long messages back to back at the fastest rate with
  the shortest gap, and gaps up to 2 ms with short messages.
- `windows`: 120 captures: each run of the example frame at every class limit, one
  sample inside and outside, with a good frame before and after.
- `bad`: 70 captures with a damaged frame between good ones (runs at window limits,
  changed, removed or too long; idles of 500, 598-601), against the decoder.
- The kit's `run_receive.py` under `ablation_check.py`, with and without
  `--slow 220`: exact messages, rules OK, ablation rule OK.

Bugs these tests found, now fixed: engine 2 pushed a word per symbol, because its
ISR count was already full when its half began; an "idle too short" report
removed an earlier good message; gaps up to 2 ms used up the host's reads.

Limits: gaps averaging well above 1 ms leave too few host reads to follow a burst
of long messages in the same capture. A capture with many broken frames can use up
the host's reads too, as its messages earn few.

## Unclear or hard

- isa.md 2.4: an ISR count that has saturated stays full, so `push iffull` fires on
  every following symbol. The text allows it, but a warning would help.
- isa.md 2.5: a cancelled instruction still takes its delay. This is stated, but
  easy to miss with `skip` + `jmp x [d]`.
- programming.md "Assembler": `ljmp x [d]` puts the delay on the second word only.
  I read that in asm.py. There is no alignment directive, so pages are padded by
  hand.
- There is no way to test the ISR count except `push iffull`, so the firmware does
  not blank the check byte in the last word of an odd message.

## Decided, not sure

- A run inside a frame that is low for 600 samples or more is an error, but also
  counts as the idle that ends the skip ("skip to the next low run of >= 600").
  TIME has 16 bits, so its length is known modulo 65,536.
- A good message is reported as soon as its frame closes. If the idle after it is
  then shorter than 600 samples, the firmware sends a second report and the host
  takes that message out. This cannot happen with a sender inside the spec.
- `receive()` has no way to say "invalid capture", so after an error it returns
  the good messages.
