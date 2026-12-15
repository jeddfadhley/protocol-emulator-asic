# f08a: RECEIVE OTQ-4 (Odd-Toggle Quad): notes

## Claimed grade: **pass**

All receiving happens in firmware on three engines at CLKDIV 0. That covers finding the events, the
XOR masks, digits, parity, interval timing, message framing, the event count, the closing
levels, the mod-509 check, and packing the 4-digit words. The host waits for the signal to
end, then reads FLAGS, the DMA address and the packet-RAM words. It splits the words into
messages at the 0xFFFF end markers the firmware pushes. It does no arithmetic on the data.

## Programs (instruction counts)

| file | engine | words | role |
|---|---|---|---|
| `edge.pasm`  | 2 | 25 | 2-tick poll of all pins against a settled snapshot. On the first change it raises strobe flags 0 and 1, checks the interval from the previous event (TIME difference: error unless 42..58 or >= 250), then resnapshots 16 ticks after detection |
| `words.pasm` | 0 | 99 loaded = 69 instructions + 30 padding `nop`s (the parity table must start at word 64) | on flag 0: sample, mask by XOR, parity table (`mov pc`), push the previous 4-digit group as a word, shift in the digit. A wait timeout ends a message: count check, closing-levels check, push marker 0xFFFF. The last group (3 check digits and the closing digit) is never pushed |
| `check.pasm` | 1 | 53 | on flag 1: the same digits, and the check kept as u = c + 51 (mod 509), so u' = 11u + v with a 4-digit delay line in the ISR. At the end it compares with the 3 received check digits |

How it works:
- **XOR.** The ISA has no XOR. I use the CRC unit with CRCPOLY = 0x0001 and CRC_OUT. V holds the old snapshot, and the new snapshot's bits go in through `out null, 1`. Each fed bit becomes old ^ new at bit 0, so V[3:0] = the mask and V[2:0] = the digit.
- **Mod 509.** The fold is (x mod 512) + 3·(x div 512), because 512 ≡ 3 (mod 509).
- **Message boundaries.** These come from the wait timeout (trap) about 150 samples after the last event. Any interval between 59 and 249 is flagged by engine 2 anyway.
- **Errors.** Errors set sticky flags 2..7: timing, even mask, count, closing levels, check, and first sample. `receive()` prints each problem to stderr. It still returns the messages, since the spec says they don't matter once there is an error.
- **Host access.** The host reads 2 + (words + messages). It writes once, to RAM_ADDR. In my runs that was 44–116 reads against limits of 404–912.

## How I checked it

There's no generator here, so I wrote one. `gen.py` builds the signal from TASK.md: random messages of 1..10 words, including all-0 and all-4095 ones, 8..16 messages per capture. The rate is uniform in 0.95..1.05, each edge has independent ±2 jitter, and gaps are 300..800 × rate. It reproduces the spec's worked example masks exactly. `gen.py` also has a reference decoder that follows the spec's 7-step receiver algorithm; it confirmed every generated signal valid with the same messages. `sweep.py` plays each signal through `stranger/kit/run_receive.py`. A run counts as clean only if the result is exact, the rules are OK, and nothing was printed to stderr.

- 52 random captures (seeds 100–111 and 1000–1039): all exact and clean.
- Corners at rate exactly 0.95 with 300-sample gaps and lead 0, and at exactly 1.05 with 800 gaps: 12 clean.
- Worst-case jitter (`--alt`): events alternately +2/−2 with 4 samples of skew inside each event, so intervals reach about 43.5 at 0.95 and about 56.5 at 1.05. All clean at 0.95 and 1.05 (8 runs), and with 16 one-word or 16 ten-word messages (15 runs).
- `--slow 220`: 5 captures, including worst-case 0.95, all clean.
- Outside the spec: rate 0.93 and 1.08 with worst-case jitter and 250–260 gaps: still exact (5 runs). So there is margin on both sides.
- Error injection: an even mask, a wrong check digit, and a mistimed event (d = 34 and 66) each give the expected problem report.

Timing range covered: the whole rate range 0.95..1.05, with jitter up to ±2 random and at the worst case, and gaps 300..800.

## Hard, missing or unclear in the manual

- **isa.md §3 / §2.5: no XOR, AND or shift-by-register.** I derived the XOR from the CRC definition (§2.3). The manual doesn't suggest it.
- **Waiting on a set of pins.** `wait any edge` watches one pin only, so detecting "any of 4 wires changed" meant polling. I gave that job to a dedicated engine that strobes the other two through flags (§3, "Event flags"); one flag per consumer, since `wait 1 flag` clears it.
- **isa.md §3 "Program memory and pages": jump tables.** `mov pc` takes the low 6 bits relative to ORIGIN, and restart starts at word 0. So a table indexed by mask 0..15 can't sit at the start of page 0, and the assembler has no `.org`. I padded with `nop`s and put the table at word 64 (page 1); `handin.py` asserts its position.
- **§2.6: masking the SPI pins.** Using the line decoder with BITINC = 0 to freeze pins 12–14 is my own reading of "BITINC = 0 never samples". I checked it in the model (`Line.view`); the outputs stay at 0.
- **Not sure: other pins in the poll.** Engine 2 compares all 16 pins, including the uio pins (released, pulled up per the kit's docstring) and ui_in[7]. I'm assuming those stay constant on the RTL bench as they do in the model.
- **programming.md "Syntax".** `set flag, n` needs the comma. Skip/wake have no "X == 0" condition, so I used `jmp !x`.

## Decided while unsure / known limits

- **Rule 7 (cut off) is not detected.** After the capture ends the wires just stay idle, so the firmware can't tell. Only the host knows the capture length, and I chose not to do protocol checks on the host.
- **A wire with two edges in one event** isn't detected directly. It shows up only if it upsets the parity or the closing levels.
- **Interval checks are accurate to ±1 sample** (2-tick poll). A valid sender's intervals (about 43.5..56.5, ≥ 281 between messages) can't be falsely flagged, but a bad interval of exactly 41 or 59 might be missed.
- **TIME wraps** (16 bits). An idle stretch of about 65,000+ samples before the first event could cause a false timing report, but that only prints to stderr.
- **Untested: the all-idle capture.** `run_receive.py` won't play a signal that never sets a bit. Nothing is pushed in that case, so it returns `[]`.
