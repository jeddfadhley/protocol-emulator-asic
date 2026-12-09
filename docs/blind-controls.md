# Blind-judge controls

The blind test ([stranger/README.md](../stranger/README.md)) passes an attempt when sigrok's
decoder shows the expected texts exactly, with no warning or error annotation. A judge like that
is only worth something if it rejects traces and programs that are wrong. This page tests that, and
reruns all 60 blind passes on the chip's RTL.

Results, generated from CI records only: [blind-controls-results.md](blind-controls-results.md).

## What is checked

The 60 attempts are the blind passes counted in
[ROUND3-RESULTS.md](../stranger/ROUND3-RESULTS.md) ("Counts"), listed in
[stranger/blind60.txt](../stranger/blind60.txt): test 1 (9), test 2 (10), the sweep (22) and
round 3 (19).

`stranger/judge.py` is not changed. [stranger/controls.py](../stranger/controls.py) runs it
unchanged (`judge.py --export`) to get the judged pin trace and the expected texts, then judges
changed copies by the same rule with both judges: the stand-in (`sw/pemu/sigrok.py`) and
sigrok-cli 0.7.2 with libsigrokdecode built at the pinned commit. A copy is rejected if either
judge says FAIL. The unchanged trace is judged the same way first and must pass, so a rejection
comes from the change.

**Wire faults** (three per attempt, on the judged trace, near its middle edge, so with expected
texts on both sides):

| fault | one-wire protocols | several wires |
|---|---|---|
| flip | the wire inverted for one unit interval T (its shortest run) in the nearest run at least 3T long | the data wire (second-busiest) inverted across one rising and one falling edge of the busiest wire, where the data wire is otherwise steady |
| shift | one edge moved 0.6 T later | one data-wire edge moved past the next two busiest-wire edges |
| cut | the wire held at its idle (final) level from its middle edge to the end | the busiest wire (the clock, on clocked buses) held the same way |

The faults are placed by these rules alone; the decoder is never consulted to choose them.

**Firmware changes** (four per attempt): the attempt's `.pasm` files changed in one place, then
run through `judge.judge()` from `judge.py` itself, with the judge's own seed. Three changes move
one number in an instruction or `.define` by +1 or -1 (a delay, a bit count, a pin, a mask); one
swaps two adjacent instructions. All such changes are listed and drawn in an order fixed by the
protocol name (`random.Random("program-controls:<proto>")`); a change the assembler refuses, or
that assembles to the same program, is skipped and the next one is taken. A run that gives no
verdict within max(600 s, 6 times the clean run) counts as rejected and is counted separately.

Some changes do not change what the wire carries (for example a bit of an output field that no
decoder channel reads). The judge is right to accept those. Each accepted change is listed in the
results and classified below by reading the program.

**RTL**: each of the 60 attempts runs unchanged on the RTL in Verilator (`test/test_stranger_rtl.py`
via [stranger-rtl.yaml](../.github/workflows/stranger-rtl.yaml), `set=blind60`), every host access
over the SPI port, with the reference model clocked alongside and compared on every clock. The
verdict is the stand-in decoder's on the RTL's trace. The job first checks that `src/` and
`sw/pemu/model.py` equal the lock commit `05ab6850`.

## How to rerun

```
gh workflow run stranger-rtl.yaml --ref blind-controls -f set=controls   # controls, 20 shards
gh workflow run stranger-rtl.yaml --ref blind-controls -f set=blind60    # RTL, 60 jobs
python3 tools/blind_controls_page.py --controls-run <id> --rtl-run <id>  # the results page
python3 stranger/controls.py run --out OUT spi uart                      # a local run, stand-in only
```
