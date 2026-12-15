# STAIRCASE-RUNS receiver

**Claimed grade — pass.** All framing, timing, digit recovery, field assembly
and checking run on Chronium. The Python host reads a firmware error flag,
the DMA write position, and records of the form [N, byte, ..., byte].
It returns the N bytes of each record as a list. I tested the reference
model, including the slow host approximation. I did not run RTL.

| Engine | Program | Assembled 16-bit instructions | Job |
| --- | --- | ---: | --- |
| 0 | receive.pasm | 311 | Measure, decode, check and push records |
| 1 | high.pasm | 6 | Reject short highs and an initially high input |
| 2 | low.pasm | 13 | Reject short lows and enforce the gap |

Counts include both words of every `ljmp` and 52 unreachable page-padding
NOPs in receive.pasm. Each program starts at origin 0, CLKDIV 0, with
IN_BASE and JMP_PIN set to 8. No program drives a pin.

## Receiver decisions

* A WAIT sees each edge two clocks after the pad. The first timestamp is
  complemented at edge +1, subsequent ones at +2, and elapsed time is
  evaluated at +1. Adding 1 on the first run and 2 on the rest compensates
  for the complement and the timestamp offsets. S uses the first and fifth
  timestamps directly. All differences work modulo 65536. The unbounded
  idle wait never needs a timestamp difference.
* I used the receiver's integer acceptance rule, including equality, even
  at the wider limits it admits beyond the sender's rate range. With
  Q = floor(S/4), the test is unsigned `16*n + Q - k*S < 2*Q + 1` in 16
  bits. This follows by dividing the original absolute-value inequality
  by four and using integral operands. Any negative result wraps well above
  the threshold. S is checked in [600,2700] and the 1500 timeout plus the
  processing time bounds each measured run below 1600 clocks. Thus no
  positive result wraps, and the negative magnitude is at most 8*2700.
* The MAC loads the threshold and -S into ACC0 and ACC1 using BIAS.
  RDQ holds Q-2*S. This lets the digit loop try the four windows by
  successive additions of -S. RAM words 0..3 save the four staircase
  widths scaled by 16. I defer checking those widths until the idle low
  after the end pulse, so the first digit can be timed immediately.
* A sentinel reaches ISR bit 15 after two length digits or four byte
  digits. Each digit feeds two one-bit INs, MSB first, to CRC-8 with
  polynomial 0x0700 left-justified. The omitted leading zero nibble
  of N-1 leaves the initial zero CRC unchanged. The other half of the CRC
  register stores the byte counter between swaps. The received check
  byte must bring the CRC to zero. The firmware also tests the 6U pulse.
* The shortest accepted run is ceil(7*600/64) = 66 clocks. Both guards
  evaluate the opposite level on clocks 1 through 65 after their edge
  (TIMEOUT 64). A timeout here means success. On a final falling edge,
  engine 0 sets flag 1 at +2. Engine 2 checks that flag at +66 and samples
  the gap at +99, +129, ..., +999. Engine 1 catches any high too brief
  to survive until a gap sample. A rise at +1000 is allowed.
* From one WAIT completion to the next WAIT's first evaluation, calibration
  takes 59 clocks. The longest digit path takes 60 (digit 3 at the end
  of the last data byte), including the jump back and timestamp restore.
  The end-pulse WAIT is armed within 43 clocks. I checked the path counts
  against model PC traces, including the 59 and 60 clock paths. Engine 0
  returns to its start wait 87 clocks after the final fall. This fits
  inside the gap, which the guards monitor throughout.
* Output words are provisional until all checks finish. Flag 0 is a
  sticky capture error from any engine. TASK.md gives no JSON error
  object, so I report the error and discard the whole capture, returning
  []. All-idle returns [] without an error. I used the runner's convention
  that sample 0 is held through setup and the last sample is held after
  playback. A cut-off message trips a timed WAIT. The host allows 4000
  extra clocks for this and for the deferred checks.
* DMA channel 0 uses the wide registers from word 32, separate from
  scratch RAM. At most 16*(16+1) = 272 words are needed in the stated
  test. Host reads are two plus the number of record words, with one
  RAM address write. There is no polling or host access during the signal.

## Checks

From the repository root, for example,

```sh
python3 stranger/f11a/sender.py fast
python3 stranger/kit/run_receive.py f11a stranger/f11a/signal.txt stranger/f11a/signal.json
python3 stranger/kit/run_receive.py f11a stranger/f11a/signal.txt stranger/f11a/signal.json --slow 220
PYTHONPATH=sw:stranger/kit python3 stranger/f11a/checks.py
```

The sender uses the byte-wise CRC from TASK.md, checks both CRC examples,
rounds cumulative edge times and applies jitter to the edges. I compared
the `example` edges to the worked example and got [[18, 197]] in the runner.
The following cases (seed 113) all gave exact lists and rules OK both
normally and with `--slow 220`.

| Sender case | Coverage | Correct per run | Reads / writes |
| --- | --- | ---: | ---: |
| fast | U=38.8, lengths 1..16, 1000 gap | 16/16 | 154 / 1 |
| slow | U=164.8, lengths 1..16, 1000 gap | 16/16 | 154 / 1 |
| mixed | Random units, common rate factor and variable gaps | 16/16 | 154 / 1 |
| capacity | 16 full frames carrying all byte values at U=38.8 | 16/16 | 274 / 1 |

Fast and slow include random jitter in [-2,2] and alternating extreme
jitter. Mixed also passed with seed 118921, randomized model SRAM
(`PEMU_MEMINIT=random:55`) and the slow host.

`checks.py` uses the kit's playback and host guard with ModelBench. Both
ends of the digit and end windows passed at S=600,601,602,603,640,2699,2700.
I also tested staircase boundaries while holding S fixed. The guards
accepted gaps 1000 and 65636 and rejected 1, 65, 66, 96, 500, 998, 999.
I checked the firmware error flag for initial high, an extra edge, cutoffs
at both levels, one-sample glitches, a flipped CRC bit, S=599 and 2701,
and one sample outside either side of each staircase, digit and end
window at U=40. All were rejected. All-idle passed with no error.

## Manual feedback

* ISA 2.2 and 3 (WAIT sources) were the hardest timing details. Counting
  the first evaluation, trap tick and first handler instruction matters
  for a one-clock boundary. I interpreted TIMEOUT 64 as a trap on failed
  evaluation 65 and handler execution on 66. A small timing diagram for
  two consecutive waits would have helped.
* ISA 2.3 explains that H holds in 16-bit CRC mode and that only one-bit
  INs feed the CRC. I relied on both properties to use H as storage and
  to insert a sentinel without changing the check. Programming, Tips,
  covers the ordinary CRC use less directly than the ISA.
* ISA 3 (Program memory and pages) and Programming, Assembler, required
  some manual page bookkeeping. I used explicit padding because I found
  no page-alignment directive. SKIP cancels one word, so skipping an
  `ljmp` would cancel just its PAGE and still execute the JMP. I used
  local branches to far-jump stubs instead.
* ISA 8.3 and 8.4 give the needed MAC timings and results. The useful
  idea for this task was to load two independent constants via BIAS and
  a third via RD, without using a multiply. I found no missing instruction.
