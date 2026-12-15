# f03b: TESSERA receiver on Chronium

## Grade claimed: pass

The firmware does all of the receiving: it finds the edges, times every run
to the sample, classifies each run against the spec's windows (symbol lows,
period, START low/high, frame end at a high run >= 600), builds the channel
and the 12-bit values from the digits, checks the symbol count (n = 6k + 4,
1 <= k <= 9), and checks the two check digits. It writes tagged words to
packet RAM: `0x0010|C` for the channel, `0x2000|V` for each value, `0xFFFE`
for a complete frame with its count and check verified, and `0xFFFF` for an
error. The host waits for the signal to end. It then writes `RAM_ADDR` once
and reads words until it has k complete frames: 2 + k_i words per message,
plus at most one more. It only looks at the tag bits to put the words into
`{"ch", "vals"}` objects. The host does no decoding.

Host use during `receive()`: 1 write, and at most sum(2 + k_i) + 1 reads.
The limit is 4W + 64, and W >= 6 per message. In the final batch that was
43–119 reads against limits of 372–888.

## Programs and instruction counts

- `tessera_rx.pasm` (engine 0, CLKDIV 0): **139 instructions** in a
  178-word image over pages 0–2 (54 + 35 + 50 instructions). 39 words are
  `nop` padding that never runs. The assembler has no `.org`, and the
  dispatch stubs must sit at words 48–55 of pages 0 and 1. `handin.py`
  asserts that layout when it loads the program.
- `handin.py` writes these in `setup()` (no limit there):
  - the program and engine configuration
  - the line-decoder registers
  - MAC_CTRL (engine 0 owns the MAC)
  - an 800-word class table in packet RAM, and zeros in words 800–1023
    (about 1,250 writes, about 275,000 clocks over SPI at 220 clocks each)

How it works (details in the .pasm header):
- **Run timing.** Every edge is timestamped with `TIME` right after a
  `wait` on LINE. Widths are differences of timestamps, kept as ~t in the
  CRC register's V half. The digit weight w = 2i + 1 lives in the H half
  (`mov crc, crc swap`).
- **Classification.** A table lookup, `mput mac.rd, x` / `mget y, mac.rdq`,
  then a computed jump: `mov pc, y` for one 6-bit code field, and
  `mov pc, ::y` (bit-reversed) for the second field kept in bits 15..10.
  The page the jump runs in decides what a code means. This gives four
  window contexts with exact edges and no compare chains.
- **Fields.** Digits go into the ISR behind a 2-bit tag. The OSR count
  (`out null, 2`, PULL_THRESH 12) counts the digits of a field, and
  `mput mac.wr, isr` writes a finished field.
- **Check.** The MAC accumulates sum(w_i * code_i), where code_i ≡ d_i
  (mod 16). At the frame end, `-(w+2)a - (w+1)b` is added and ACC mod 16
  must be 0. That is the spec's K = 4a + b, rewritten because the check
  digits are only known to be check digits once the frame ends.
- **Frame end.** `wait 0 pin 0 timeout` with TIMEOUT = 586 traps exactly
  when the high run reaches 600 samples (599 → period error, 600 → frame
  end, both tested). The path from a rise to that wait has no branch.
- **START falls.** These come through engine 0's line decoder, used as a
  delay line: NRZ, SYNC_FALL, BITINC 64, SAMPLE 32. Each fall of LINE
  resets its phase, so RX_CLK toggles a fixed 128 clocks later, measured
  from the idle path's timestamp. The idle loop accepts a toggle only when
  RX_BIT (the level the decoder sampled) is 0, which tells the delayed
  START sample apart from the idle samples taken every 1024 clocks. The
  firmware therefore checks a frame
  right after its frame end and still times the next START fall exactly,
  even when it fell during that check (GAP = 600 works). The START-low
  table entries are shifted by those 128 clocks.

## How I checked it (model only; there is no RTL here)

All runs go through `stranger/kit/run_receive.py`, or the same
`rxcommon.run()` it uses, with my own sender written from TASK.md:
- `gen.py` places every edge at its nominal time × rate + jitter.
- `gen.decode()` implements the spec's "Errors" procedure, and every
  generated capture is checked with it first.
- Results with the final firmware, every one passing:
  - 68 of 68 random captures within the sender tolerance through
    `run_receive.py` (8–16 messages each), 7 of them with `--slow 220`
  - 40 of 40 captures over the receiver's full windows (`stress.py`)
  - every case in `edge_test.py` (116 boundary cases)
  - `race_test.py`: 0 failures (132 cases)
  - `sweep_gap.py` over gaps of 600..1700 in steps of 2: 0 failures
    (2,200 captures)
  - `minfill.py`: 9 of 9
  - `run_receive.py` reported "rules: OK" every time

Timing range covered:
- **Sender tolerance**:
  - rate anywhere in 0.97–1.03, including both corners
  - jitter ±2 samples per edge, uniform or always at ±2
  - GAP 800–3000 nominal, including GAP = 800 at the 0.97 corner
  - 8–16 messages, k = 1–9, all-0 and all-3 digits
- **The receiver's whole windows** (`stress.py`, wider than any sender
  inside the tolerance): each symbol low uniform in its window, each period
  in 186..214, so fills go down to 16; START low 372..428, START high
  88..112, GAP 600..3000.
- **Every window edge** (`edge_test.py`), from both sides:
  - symbol lows 32/33, 47/48, 71/72, 88/89, 110/111, 129/130, 149/150,
    170/171
  - period 185/186, 214/215; START low 371/372, 428/429; START high
    87/88, 112/113
  - frame end 598–601
  - k = 0, 9 and 10; n = 11; all 16 check values; an idle capture; a
    cut-off capture
  - the START-low edges after gaps of 600 to 3001, and swept every 2
    clocks over gaps of 600..1700 (`sweep_gap.py`; more than one 1024-clock
    decoder period)
- `--slow 220` (the SPI host port stand-in) on several seeds.

## Hard, missing or unclear in the manual

- **isa.md 2.6, Receive line decoding.** For NRZ it does not give the exact
  delay from an accepted falling edge (SYNC_FALL) to the delivered bit, or
  what happens when an idle sample falls on the clock of the edge. I
  calibrated the delay (128 clocks from edge to my timestamp) on the
  model. One trap I fell into: my first idle loop tested LINE (`jmp pin`)
  after an RX_CLK toggle. When an idle sample came one clock before a
  START fall, LINE already read low, and the START was timed from the idle
  sample (2 of 63 random captures failed). Testing RX_BIT, the sampled
  level, fixed it. `race_test.py` puts the fall within ±5 clocks of an idle
  sample, after 1, 2 and 5 idle periods. This depends on the model matching the RTL, which the task
  says it does.
- **isa.md 2.2, Wait timeouts.** The count is in stalled evaluations from
  the wait's first evaluation. Turning that into "the run has reached 600
  samples" needs the input-synchronizer delay (section 1) and the exact
  path length, so I calibrated TIMEOUT (586) by testing 599 and 600.
- **programming.md, Syntax.** There is no `.org`/align directive, so a
  layout that needs fixed addresses (jump tables for `mov pc`) has to be
  padded with `nop`s by hand.
- The manual never says that `mput mac.rd` / `mget mac.rdq` works as a
  general table lookup, or that `mov pc, ::y` can dispatch on a second
  field. Both follow from sections 3 and 8, and both worked as read.
- programming.md names example programs that are not here; I did not need
  them.

## Decisions I am unsure of

- **Short glitches in IDLE.** A low run in IDLE shorter than about 128
  samples ends before the decoder reports it, so the firmware ignores it.
  The spec calls it an error (a START low outside 372..428). Low runs from
  about 130 to 371 are reported as errors. This only changes the result
  for invalid captures.
- **After an error** the firmware writes `0xFFFF` and stops. `receive()`
  then returns the frames completed before it. The spec says that list
  does not matter for an invalid capture.
- **Cut-off captures.** The firmware never finishes the cut-off frame, so
  `receive()` returns fewer than k messages. A line that is low when the
  capture starts is not flagged specially.
- **Waiting in `receive()`.** It waits `info["clocks"] + 4000` clocks with
  `bench.run()` before reading. The last frame is written about 650 clocks
  after its last rising edge, and the capture always ends at least 600
  high samples after that edge.
