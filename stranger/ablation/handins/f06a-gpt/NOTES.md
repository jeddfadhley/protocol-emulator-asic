# TALLY receive

I claim **pass** for the specified judging test of valid messages. The host
collects payload bytes up to each firmware commit word (0xffff), checks
firmware status, and returns the lists in order. All decoding, including the
rotate/XOR check, runs on the engines. I tested the reference model only.

| Engine | Source | Assembled 16-bit words | Job |
|---|---|---:|---|
| 0 | bytes.pasm | 118 | Reassemble bytes, check length, padding and checksum, push payload and commits |
| 1 | bursts.pasm | 131 | Measure CLK, count pulses, sample DAT, recognize markers and dispatch symbols |
| 2 | dat.pasm | 67 | Check initial/final levels and DAT timing |

Counts include page prefixes and padding. All dividers are zero. No engine
writes the pins.

## Decisions and timing

* A CLK level wait is already armed when the edge arrives. On synchronized
  edges R and F, complement TIME at R+1 and add TIME at F+1 to get high
  width minus one. For a low run use F+2 and the next R+3, giving the
  width itself. These are modular differences. The comparisons implement
  40..60 and 160..240 inclusive. DAT is sampled during the first high,
  where a legal sender must still hold the level at R.
* Engine 1 adds two per extra pulse to the sampled bit. It tags the start
  with an extra 16. The jump table on page 1 uses the resulting ISR as
  its index. Entries 0..7 send a symbol on flags 0..2 with strobe 3.
  Entry 25 accepts the start, and shorter starts hit rejection entries.
  A fifth pulse with DAT low after the start announces the end right
  away. Firmware checks for early restarts through F+599 and can accept
  another rise at F+600. A final message needs no subsequent rise.
* Flag 7 goes up at R+2 and down at F+20. For an isolated DAT change at
  t, engine 2 tests it at t+1 and samples CLK at t+19. The latter catches
  changes just before and at a rise, including before flag 7 is visible.
  Flag 6 remembers activity for the short-low check. The unrolled branches
  restart the setup check on further changes in samples 4..18.
* Engine 0 keeps a leading 1 above the accumulated bits. Once it crosses
  bit 7, extract a byte and keep the marked remainder. Look ahead one
  strobe to distinguish the check byte from payload. At the end, marked
  residues 1, 2 and 4 mean exactly zero, one or two zero pad bits. With
  whole 3-bit symbols this also checks S. Doubling a duplicated checksum
  byte puts the 8-bit rotation in the high byte. Each payload bit is
  conditionally inverted using X's sign bit. The MAC counts payload
  bytes by accumulating products of one.
* Successive single-pulse bursts start at least 200 clocks apart.
  Engine 0 finishes the checksum work and consumes the next symbol
  well inside that interval. Payload pushes come every two or three
  symbols. Even at minimum widths, five successive payload pushes span at
  least ten symbol intervals. The host starts a status read every 1500
  clocks, with the time spent draining the previous snapshot included.
  At 223 clocks per read a status read and four pops cost 1115 clocks.
  The final commit has the following boundary and start marker for slack.
* I used the runner's definition of info["clocks"], including the lead.
  The extra 650 clocks allow the last boundary check to finish. A TX
  word wakes engine 2 to inspect the held final sample. Flag 4 means
  idle/end, flag 5 is sticky rejection. The Host section defines no
  error-record format. I interpreted "any error rejects the capture" as
  returning [] on rejection, discarding even previously committed messages.
  There is no separate enumeration of errors.

## What the ablation changed

I would have used a WAIT timeout to delimit bursts and a packet RAM
DMA buffer for the output. Instead I use edge timestamps, immediate
recognition of the fifth pulse, a timed boundary loop, and periodic
drains of the four-word FIFO. The CRC register would have been useful
as scratch space. I used the allowed scalar MAC for the byte count and
kept the checksum and residual bits in ordinary registers. The line
decoder and late writes were unnecessary for this input-only protocol.

## Checks

From the repository root, for example,

```sh
python3 stranger/f06a/sender.py windows 496
python3 stranger/kit/ablation_check.py stranger/kit/run_receive.py f06a stranger/f06a/signal.txt stranger/f06a/msgs.json --slow 220
PYTHONPATH=sw:stranger/kit python3 stranger/f06a/check.py
```

The sender starts with the worked example and, except in example-only
and dense modes, includes all payload lengths 1..15. I used the following
runs with the ablation wrapper. All returned the exact list, passed the
host rules and printed ABLATION RULE OK. Each used three receive writes
(including the two bank switches).

| Sender mode | Seed | Extra clocks/access | Messages | Reads / limit |
|---|---:|---:|---:|---:|
| example | 496 | 0 | 1 | 9 / 88 |
| min | 1 | 220 | 16 | 232 / 808 |
| max | 496 | 0 | 16 | 288 / 808 |
| windows | 496 | 220 | 16 | 282 / 808 |
| fast | 496 | 220 | 16 | 273 / 808 |
| slow | 496 | 220 | 16 | 281 / 808 |
| random | 496 | 220 | 16 | 277 / 808 |
| dense | 496 | 220 | 16 | 368 / 1280 |

Fast and slow scale durations by 0.97 and 1.03, random varies the scale
per message, and all three jitter each edge by up to two samples. Min
and max use the inclusive window endpoints with exactly 20 clocks of
DAT setup or hold respectively. Windows draws widths independently over
the full acceptance windows and boundaries from 600..5000. Dense sends
16 messages of 15 zero bytes at the minimum widths and 600-clock gaps.

All 30 additional checks in check.py passed using the kit's playback and
host guard. They include idle, a one-sample tail, a 66136-clock boundary,
multiple DAT changes, just-outside timing cases, wrong markers, cutoffs,
length, extra symbols, both padding cases, corrupted check and rejection
of a capture containing a good frame followed by a truncated one.

## Limits and manual feedback

* The signal length is known but the positions of messages are unknown.
  Neither TASK nor the manual gives an upper bound on idle gaps or a
  blocking host wait for RX data that costs no polls. I assumed gaps
  short enough for FIFO polling. The host reserves the final flag read
  and increases its read allowance as extra payload bytes arrive. If
  unusually long idle periods exhaust that allowance it returns [].
  With fixed host traffic and four FIFO slots I cannot guarantee reception
  across arbitrarily long unknown gaps.
* The negative tests are not exhaustive. Very short CLK glitches between
  observations, extra DAT transitions while the monitor is branching or
  rearming, or malformed in-frame intervals aliasing through the 16-bit
  timer can escape detection. My pass claim covers reception of valid
  sender traffic within the polling budget.
* ISA 2.1 and 2.5 specify tick and TIME behavior well. The hard part was
  accounting for the different instruction offsets at the two ends of a
  measurement and the one-clock visibility of flags (ISA 3, Event flags).
  A worked two-engine timing diagram would have helped. In Programming,
  Assembler / Syntax, the lack of alignment and label arithmetic made
  MOV PC tables fragile. I checked the assembled label offsets, especially
  entries 17..25. Programming / Test bench gives nominal SPI costs but
  no polling schedule for a bounded read budget. I used bench.cycles to
  schedule from the start of each poll and tested with the supplied
  slower access model.
