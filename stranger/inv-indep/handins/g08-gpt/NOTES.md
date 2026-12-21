# Trailheads receiver

**Claimed grade — pass** for the specified 8–16 messages and timing range.
The host sends an end-of-capture marker, reads firmware status and the DMA
position, and groups already decoded words six at a time. All wire and
message processing, including checks, runs on Chronium.

| Engine | Program | Assembled words | Function |
| --- | --- | ---: | --- |
| 0 | `edges.pasm` | 79 | Run timing, Manchester phase, preamble, stop and gap |
| 1 | `readings.pasm` | 89 | Fields, endpoint reconstruction, range, cuts and parity |
| 2 | `guard.pasm` | 10 | Initial low and short-pulse detection |

Counts are from `len(pemu.assemble_file(...))`, including both instructions
of each `ljmp`. All three run at CLKDIV 0. No pin writes are needed.

## Timing and framing

* Engine 0 uses pin 8 and timestamps both ends of each run. Complementing
  TIME at rise + 3 and adding TIME at fall + 1 gives first high width
  minus 3. For every later run the start timestamp is taken at +2 and
  the end at +1, giving width minus 2. Thus the unsigned tests are
  [287,308), [92,105) and [190,207). Wait timeouts keep the measured
  intervals below a counter wrap. Idle itself can last indefinitely.
* The preamble low begins like the second half of a bit. A single half
  switches between midpoint and boundary. Two halves can only go from
  midpoint to midpoint. Engine 0 signals engine 1 to read the new level
  at each data midpoint. At the expected stop it checks for a rise,
  exactly one high half and then the low gap.
* A wait cannot see a brief reversal during the arithmetic following an
  edge. Engine 2 immediately waits for the opposite level for the next
  70 clocks and fails if it appears. Engine 0 is already watching again
  by clock 32, well before the guard rearms or a legal run can end.
* The bit flag is set 16 or 28 clocks after the midpoint. Engine 1
  reads DATA two clocks later. Consecutive midpoints are at least 188
  clocks apart, leaving at least 176 clocks between strobes. Even the
  longest work after an anchor fits in 150 clocks. An even stretch has
  at most four differences, each taking at most eight clocks to scan
  and sixteen to replay. An odd stretch has at most five to replay.
* On the stop fall, engine 0 starts the gap wait at +15 with TIMEOUT
  1940. A rise through +1955 fails. Staying low through that tick traps
  directly to the next start wait at +1956. A timeout elsewhere leaves
  flag 4 clear, so another rise goes to fault. This avoids resync.

## Readings

The OSR contains five codes, an extra 11 and four zero bits. After consuming
a cut, a nonzero OSR means a real cut because the extra 11 is still ahead.
Each real cut flips the anchor direction, even after a singleton. For a
right anchor the firmware first subtracts all the differences up to the cut,
restores the saved OSR and then walks forward. This gives the same left
endpoint as subtracting in reverse order, and the forward pass checks
every reading. An unsigned test of (current − previous + 1) modulo 65536
against 0 through 2 rejects unnecessary cuts.

The CRC polynomial 0x8000 accumulates parity on single-bit IN instructions.
The other CRC half stores the previous endpoint. The stop is handled
separately. DMA1 saves six words per frame into words 0–95. They remain
provisional until the capture passes. A fault in any frame discards the
whole result. The list-only API has no error field, so I return [] on
failure and leave the error observable in hardware (flag 6 set or flag 4
clear at end). An idle capture returns [] with clean status. A physical
input bit can only have levels 0 and 1.

## Manual and interface decisions

* ISA §2.6 describes Manchester recovery but I needed the precise
  independent run windows from TASK.md. I used TIME and WAIT instead.
  The hardest part was covering every sample during the interval between
  waits. ISA §3, “WAIT sources”, makes clear why the first evaluation of
  an any-edge wait cannot detect an earlier glitch.
* I used the inclusive local limits in “Timing tolerance”, including
  1956 for a gap, even though the nominal gap in “Framing” is 40 μs.
  The kit includes the 2000 lead clocks in `info["clocks"]`. Its playback
  drives each sample for the following clock and ISA §1 adds two clocks
  of synchronization.
* The input holds its last level after playback, so an unfinished final
  gap needs an explicit end marker. Flag 7 wakes the gap wait. The host
  measures call durations to compensate for the runner's optional leading
  padding. On the model, the marker becomes visible immediately after the
  final synchronized sample, including with `--slow 220`.
* “Test bench” in programming.md gives the total SPI call length but
  doesn't specify the precise write clock within that call. ISA §4 says
  the write lands on the last data bit. I allow 23 full bit periods
  before that bit. This keeps the marker from arriving early for a valid
  minimum gap. With a 204-clock SPI call it could arrive up to 19 clocks
  late, so a malformed final gap short by a few clocks might pass on
  physical SPI. Interframe gaps are checked entirely on chip. I had no
  RTL bench here.

## Checks on the reference model

I matched the example's edges and decoded its six values. I also ran
the kit with 16 messages per capture at all minimum widths, all maximum
widths, independent random legal widths, both 0.98 and 1.02 with edge
jitter, and random rates with jitter and variable gaps. All six cases
returned 16/16 with `--slow 220`. The random capture also passed without
padding. Host accounting was 99 reads and 3 writes for 16 messages
(limits 512 and 128). The maximum-width and minimum-width tests use
1956-clock gaps and one leading low sample.

I separately simulated 204-clock host calls on ModelBench with writes
landing at offsets 184 and 203. Both received the random 16 messages with
the final gap set to 1956. This checks the scheduling margin for valid
input, without simulating the SPI electronics.

The extra checks use the kit's playback and host guard directly. Both
batches covering the 32 cut masks passed. I also tested idle, gaps over
65536 clocks, the 1955/1956 final-gap boundary with and without padding,
and rejection of malformed timings just outside the bounds, a bad pair,
one-sample glitches, missing or extra bits, bad parity and stop, out-of-range
readings, unnecessary cuts, truncation and stray activity. Several tests
put a bad frame between two good frames to check whole-capture rejection.

To reproduce from the repository root, replace `local` below with
`nominal`, `min`, `max`, `fast`, `slow` or `random` for the other cases.

```sh
python3 stranger/g08/sender.py local 439
python3 stranger/kit/run_receive.py g08 stranger/g08/signal.txt stranger/g08/msgs.json --slow 220
PYTHONPATH=sw:stranger/kit python3 stranger/g08/check.py
```
