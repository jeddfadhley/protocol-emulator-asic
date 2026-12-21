# f11b SKEW-PAIR, send

**Claimed grade: pass.** The host writes N = len(data) and then the plain
values, one per word: N + 1 words, the limit is N + 4. The framing, bit order,
CRC, padding, cells and all timing come from the firmware.

## Programs

| Engine | File | Instructions | Job |
|---|---|---|---|
| 0 | framer.pasm | 75 | N, data and CRC-8 as a bit stream, end of message |
| 1 | wave.pasm | 57 | announce, lead and lag edges, gap between messages |
| 2 | grouper.pasm | 43 | bits to 3-bit cells, zero padding to an even K |

175 in total, all at CLKDIV 0. U = 100 clocks (2 us), so S = 1200.
The engines hand over through event flags 0-7 (listed in each file). The
waveform engine has its own fixed-length loop of 600 ticks per cell. The next
cell is ready long before it is needed (about 150 clocks of work per 600), so
data and host speed do not move an edge. If the host stopped feeding words in
the middle of a message, an edge would be late; at SPI speed (about 440 clocks
per word, against 1600 clocks of signal per byte) that does not happen.
After each message both wires stay high for more than 2000 clocks.

## Unavailable features: what I would have used

- **CRC unit**: for the check byte. Instead, engine 0 computes the CRC in
  software. There is also no XOR instruction, so it keeps the last 8 feedback
  bits f in ISR and uses c7(t) = f(t-3) ^ f(t-4) ^ f(t-8), which is the same CRC
  written as a recurrence. XOR is a conditional complement (`skip` + `mov y, ~y`).
  The initial value 0xFF corresponds to the history 0xEF.
- **CRC register as a spare**: for the count of bytes left. Instead, the
  multiply unit's accumulator counts (`mac.mula`, `mac.mul`, `mac.macc`).
- **Packet RAM / DMA**: could have buffered a message. The TX FIFO is enough.
- Wait timeouts, the line decoder and late pin writes: not needed.

## How I checked the waveform

- `check.py` is a strict decoder written from TASK.md (announce, S, unit
  windows, alternation of wires, padding, CRC, 1000-sample gap, cut-off). With
  `--exact` every interval must also be exactly k x 100 clocks: zero jitter.
  Its CRC gives both values in TASK.md (0xF7 and 0x1E).
- `run_tx.py` through `ablation_check.py` with `msgs.json` (10 messages, output
  in `run.log`, pins in `trace.txt`): host rule OK, ABLATION RULE OK, decoded with
  no error. The first message, [167], equals TASK.md's example edge for edge.
- `selftest.py`: 7 message sets (every length 0-15, runs of empty messages,
  all-0x00 and all-0xFF data, random sets of 8-16), each with the host at model
  speed and with 220 and 300 idle clocks before each access: 21 cases, all
  decoded exactly with exact timing.
- Not checked: the RTL (it is not available here), and a second, independent
  decoder. The slow-host cases only imitate SPI timing on the model.

## Manual: hard, missing or unclear

- isa.md sections 2.5 and 3: there is no XOR (or AND) instruction, and the manual
  does not say so or suggest the `skip` + `~` idiom. This was the hardest part
  without the CRC unit.
- isa.md, "Event flags": there is no advice on handing over data in flags. The
  consumer's `wait 1 flag` clears the flag before it has read the data flags, so
  the producer must hold off for a few ticks. I used delays of 15 and 31 ticks.
- programming.md, "Assembler": what happens with a `jmp` across a page is stated,
  but you must count words yourself to know which jumps need `ljmp`.
- isa.md section 8: that the multiply unit makes a usable spare counter is not
  mentioned.

## Decisions taken when unsure

- U = 100: the middle of the range, and the value of the worked example.
- N is sent to the CRC as a full byte, and engine 2 drops its 4 high bits.
- `finish()` polls until engine 0 waits for a new message with an empty FIFO,
  then runs 6000 clocks for the last cells. It makes no host write.
