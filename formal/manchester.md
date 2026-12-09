# Manchester receive proof

Run `formal/manchester_spec.sh` from the project root. It uses Yosys,
yosys-smtbmc and Yices. Logs, counterexample VCDs on failure, and cover VCDs
are written in `formal/build/`.

## Contract and scope

`manchester_spec.v` implements ISA §2.6 as an ordered stream of zero, one
and missing-transition results. It independently tracks the host registers,
pin selection, polarity, edge history, phase, acquisition, window credit and
pending result. It compares deadlines on the unwrapped interval
`(base, base + BITINC]`. SE0 tests the raw pin pair on the delivery clock,
including pin 15 wrapping to pin 0. A violation or stuff error toggles RX_CLK
and holds the last data bit. Stuffed transitions can consume a sample
without toggling RX_CLK. A write-one-to-clear loses to an event on that
clock. The monitor also predicts the three sticky flags and LOCKED.

Changing INV can produce an edge on a constant pin. For SAMPLE 0x80–0xBF,
a late edge can supply the bit after the target crossing. An empty window
makes the violation due at close (clock 12 for a low input from enable,
INV off, BITINC 0x1000 and SAMPLE 0xA0, with the crossing on clock 10).
SAMPLE zero targets wrap. A wrap can have no result, a new arrival can
release an older result before wrap, and a collision at wrap can defer a
due result to the next running clock.

The ISA left open simultaneous deadlines, changing SAMPLE across a pending
miss, an early sample at startup, and what a paused receiver remembers.
The ordering and pause rules are now explicit in §2.6. In particular the
oldest result goes first and a younger result whose deadline already passed
is due on the next running clock. An accepted edge consumes the acquisition
exception even when an older violation uses the output slot on that clock.

`f_manchester.v` assumes an initial synchronous reset, at most one host
write per clock and Manchester whenever enabled. Resets may recur.
All 16 pins, every SAMPLE, RX_PIN, INV, STUFF, ONES, SE0, SYNC_FALL,
enable/disable and legal host write timings are symbolic. “Always low” means the selected pin after INV stays low
on every clock since reset, including disabled clocks.

## Results

* BMC checks each clock through step 127 from reset. BITINC is unrestricted,
  including live writes between any two of the 65,536 rates.
* Temporal induction proves the same outputs for arbitrary run length.
  A separate three-step reset base passed. SMTBMC succeeded at induction
  step 2 with `-i -t 3`. The
  harness asserts the relation between the monitor's result and exposed
  RTL flops as strengthening lemmas. There are no assumptions equating
  internal states or using DUT outputs to drive the monitor.
* Cover witnesses reach a SAMPLE rewrite with a pending miss at step 5,
  delivering older data on the same clock as recording a new miss at step 5,
  and at least three data deliveries in 96 consecutive clocks at 0x0800
  without host writes at step 100. A separate assertion proves that every
  RX_CLK toggle is an event if the selected, polarity-adjusted input has
  stayed low since reset, for arbitrary live SAMPLE and rate writes.

## Counterexamples on round 3 (eb8e0cf)

Decoder clocks below are one-based from the first enabled clock. A change
in RX_CLK is observed after the listed clock.

| Check | Stimulus | First disagreement and consequence |
|---|---|---|
| Symbolic BMC, step 4 | Reset. With pin 0 high, write LINECFG=0x50. Drive it low and write BITINC=0x6000. Drive it high on the following clock. SAMPLE stays zero. | Round 3 delivers zero from the edge seen at zero rate. The spec keeps the output still and saves the new high edge. LOCKED also differs. This distinguishes the documented pause choice. |
| Fixed review trace, BMC step 8 | BITINC=0x6000, SAMPLE=0xE0, pin 0 initially low, edges on decoder clocks 3 and 8. | Both emit a miss at 3. Round 3 leaves the already-due one pending at 4, delivers it at 6 and loses the miss from the window closing at 6. It delivers zero at 8. The specified prefix is miss@3, one@4, miss@6, zero@8, miss@11. |
| Live write review trace, BMC step 30 | BITINC=0x1000, pin 0 always low, SAMPLE=0x20, write 0xA0 at decoder clock 12. | Both emit a miss at 2. At 26 round 3 delivers data zero. The saved miss must still be a violation. The new receiver emits misses at 2, 26, 28 and 44. |
| Post-violation destuffing, BMC step 60 | BITINC=0x1000, SAMPLE=0x80, LINECFG=0x250 (STUFF=2). Pin starts high and toggles at 8, 16, 40, 48 and 56. | Both deliver zero at 8, a violation at 27 and zero at 40. Round 3 counts the zero preceding the violation in the new run and reports a stuff error at 56. The second post-violation zero must be delivered. |
| Output-only induction on round 3, depth 4 | Arbitrary induction start, with different DUT/monitor phases (0x8200/0xC100). | The LOCKED assertion fails. This is an induction witness, separate from the four reset-reachable counterexamples above. |

The five earlier A5 vectors already passed on round 3. The shared core-bus
suite retains the 0x20 early sample, fractional 0x80 and 0xFE streams,
the omitted clock-70 edge at 0x7F and the late clock-75 edge at 0xA0.
It also exercises both third-review waveforms, pause/resume and destuff
restart in RTL and Python. Both round-3 implementations pass five of these
nine checks and fail the same four. Both fixed implementations pass all nine.

The line and engine-review Python suites passed 50/50. The Icarus core run
passed all nine co-simulation tests (including 40 random seeds × 3,000
clocks) and all 13 then-present directed tests. The final directed suite
passed 15/15 including pause/resume and destuff restart. The chip-level
SPI `eth_rx_line` firmware scenario and the repository's `formal/run.sh`
also passed. Simulations ran serially with a private TMPDIR.

## Timing evidence

With the same Yosys `synth -top pe_line -noabc; ltp -noff` check, the
longest path drops from 29 primitive levels (round 3, ending at hold)
to 27 (ending at man_pending). The 17-bit unwrapped sum belongs to the
monitor. The RTL qualifies sample and event enables in parallel with its
existing threshold comparator. Routed setup and hold at 60–66 MHz require
a physical build of this revision.
