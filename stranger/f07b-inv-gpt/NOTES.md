# f07b / SEESAW receive

**Claimed grade — pass.** All tags and lengths, including empty data, at
the full specified receive timing range. The host waits for playback and
firmware completion, reads the output DMA pointer and collects records.
It performs no wire, digit, timing, framing or CRC checks.

| Engine | Program | Assembled 16-bit instructions | Work |
|---|---|---:|---|
| 0 | edges.pasm | 128 | Detect edges, classify the changed wire, check intervals and levels, mark frame boundaries |
| 1 | bursts.pasm | 104 | Count runs, emit two-bit digits, validate first wire and end bursts |
| 2 | frame.pasm | 63 | Assemble tag and bytes, enforce length and CRC, commit records |

Counts are from `len(assemble_file(...))`, including both words of each
`ljmp` and padding. All three engines run at CLKDIV 0. No output instructions
or loopback are used.

## Why the timing works

Engine 0 uses four states for the previous (B,A) levels. In each state a
level WAIT on A has a WAKE for B, both looking for the opposite of the
saved level. The two inputs have the same synchronizer latency. A two-bit
sample one clock after the wait indexes a table with the previous sample.
The ISR holds 4 + levels for the wait table and 16 + 4 × old + new for the
transition table.

Relative to the clock on which WAIT succeeds, the TIME reads are at +6
and +23. Adding the complement of the preceding +23 reading to the new
+6 reading gives d − 18 modulo 65536. The lower limits in these units are
12 and 482. The next WAIT starts at +28. TIMEOUT = 122 makes +150 the
last evaluation, so an edge at exactly 150 still wins. The trap checks
the saved levels and sends EOF. There is then a single indefinite wait
for either wire. Engine 1 clears the gap marker after waiting about 1000
clocks for the next frame. This disables comparison well after the minimum
gap and before TIME can wrap. The first edge after a long silence can
therefore arrive on any clock.

Flags 0–3 pass edge events to engine 1. Flags 4–7 pass digits and frame
decisions to engine 2. A wire change ends one run and supplies edge one of
the next. A legal digit count is even, so the two end bursts must be A
then B. Each must have 5 or 6 edges. Checking both final levels at EOF
checks the parity of both end bursts because any subsequent burst is
forbidden. Actual pin history is retained across frames.

Engine 2 shifts four zero bits before the tag and then feeds each digit
MSB first with single-bit IN instructions. The CRC is left justified
(poly 0x1D00, init 0xFF00). Feeding the received C as well gives zero
residue exactly when C equals the computed CRC. A byte boundary and 2–16
complete bytes including tag and check imply D = 6, 10, ..., 62.

The MAC stages bytes in RAM 0–15. Only after validation does engine 2
push the data length, tag and data bytes to RX DMA, omitting C. RAM 32–287
holds 16 maximum-size records. Even a full record takes under 200 clocks
to check and copy after EOF, within the 500-clock minimum gap. Playback
holds the final sample, so the host allows 500 clocks after playback even
if the last edge is the last sample. There are three host writes and
one read plus two reads per message and one per data byte. Slow SPI is
off the receive path.

## Error reporting and decisions

TASK.md specifies a list of valid messages with no JSON slot for errors.
I used suppression plus on-chip diagnostics. The output pointer counts
only committed words. I charged a 151–499 gap to the following frame,
since the preceding frame was complete at the silence timeout.

* DMA 0, starting at word 544, logs 1 for a high initial level, 2 for a
  double change or a pulse already gone at the post-WAIT sample, 12 for
  a short edge interval, 482 for a short gap and 6 for nonzero end levels.
  A high last sample is covered by the level check.
* DMA 1, starting at word 288, logs 4 for starting on B, 5 for no end
  burst and 6 for bad end structure. A long B burst in the digit stream
  is rejected immediately because it cannot start a legal end pair.
* RAM words 16 and 17 count length and CRC failures respectively.

Diagnostics can omit secondary faults. A failed stage can discard
the frame before later checks. The
receiver is designed for the specified sender. For arbitrary malformed
waveforms, multiple illegal toggles that restore the same levels entirely
between the post-WAIT sample and the next WAIT may go unseen. The
diagnostic logs are finite. The record buffer is sized for the stated
maximum of 16 messages.

## Model checks

I wrote `sender.py` using TASK.md. It asserts both worked
CRCs, toggles bits 16 and 17, chooses end counts from actual levels and
ends the capture on the last edge. The following commands reproduce the fast case and the extra
checks from the repository root with bytecode writes disabled.

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 stranger/f07b/sender.py fast 11
python3 stranger/kit/run_receive.py f07b stranger/f07b/signal.txt stranger/f07b/msgs.json --slow 220
PYTHONPATH=sw:stranger/kit python3 stranger/f07b/check.py
```

I ran the kit runner with the following sender modes. Each returned the
exact expected list with rules OK.

| Mode | Coverage | Host |
|---|---|---|
| example | Worked tag 9, 24 edges, no data | normal |
| min, max | All 16 tags, lengths 0–14, all-zero data at 30 clocks or all-ones data at 150, gaps 500 | normal |
| mixed 2421 | Random bytes and independent intervals 30–150 | normal |
| fast 11, slow 21 | Scale 0.97 and 1.03, random nominal gaps 1000–2500, independent edge jitter −2..+2 | --slow 220 |
| jitter 12345 | Random scale, gaps and jitter | normal |
| capacity | 16 frames × 14 bytes, 257 reads of 1280 allowed and 3 writes of 320 | --slow 220 |
| errors | Two valid messages around corrupt, truncated, mistimed and malformed frames | normal |

`check.py` also uses the kit's guarded playback on ModelBench, then reads
diagnostics separately. It checked every integer interval 30–150 in one
frame, 16 empty messages, gaps at 500, around 566 and 1167, and 65539,
an idle-only capture, non-idle endpoints, simultaneous changes, intervals
1–29, short gaps including 151 and 499, bad CRC, bad lengths, wrong
starting wire, missing and extra bursts, and recovery with carried levels.
I used the reference model only. I did not run RTL or see the judged cases.

## Manual feedback

* ISA §§2.2, 2.5 and 3 (WAIT sources) together give the timing needed
  for two-wire waits. The hard part was counting from the *first WAIT
  evaluation*, after rearming, and allowing a success on the last one.
  A two-input example with a timeout and the inclusive boundary worked
  out would help. Repeated timed waits in the inter-frame silence would
  leave blind spots while rearming, so I used a separate engine's timer.
* ISA §3 (Program memory and pages) explains computed jumps. The assembler
  section in programming.md gave no way to align a table automatically.
  I used explicit padding, checked the assembled labels and kept the
  tables at fixed offsets. A SKIP only cancels one word of an LJMP.
* Programming.md (Host side and Tips) sketches loading and DMA. For the
  wide addresses and engine 2 I used ISA §§3a and 4 plus the actual
  `dma_wide`, `banked` and `start` signatures in sw/pemu/hostapi.py.
  The short DMA form wraps at 128, too small for this receive buffer.
