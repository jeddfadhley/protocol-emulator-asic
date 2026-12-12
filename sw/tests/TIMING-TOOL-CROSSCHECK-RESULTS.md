# Timing tool cross-check: results

Rule: `TIMING-TOOL-CROSSCHECK.md` (commit 44a9fd67, pushed 12 Dec 18:02 GMT,
before any run). Harness: `test_timing_tool_crosscheck.py`. Declared run on
commit 1aed1a90, Mac, `pytest -n 4`, 12 Dec 19:37 to 22:25 GMT; shards 9
and 26 finished one program at a time, 22:28 to 22:40 GMT (same commit).

## Result

**0 counterexamples.** Of 20,000 programs, the tool gave a verdict on
19,998. It did not flag 7,632 pin-writing programs. For none of these did
any of the 256 data values, in any of the 3 environments, move an edge,
change the write-opportunity record, or (with side-set) change the
instruction evaluated on a tick.

| | |
|---|---|
| Programs | 20,000 (seed 20261212) |
| No verdict within the cap (below) | 2 |
| Programs that write no pins (not run) | 4,077 |
| Pin-writing programs | 15,921 |
| Not flagged | 7,632 |
| Flagged | 8,289 (1,078 because the search hit its limit) |
| Model runs | 10,239,888 |
| **Counterexamples** | **0** (edge moved 0; opportunities differ 0; side-set PC 0) |
| Flagged, no dependence seen (how cautious the tool is) | 5,428 of 8,289 (65.5%) |
| Flagged, dependence seen | 2,861 (1,856 with an edge moved) |

How much the unflagged set tests: in the first 1,000 unflagged programs,
the data changed the output record at all (even only a value written) in
116 (11.6%). Most random unflagged programs never let data reach the pins,
so about 900 of the 7,632 exercise the claim in a non-trivial way.

Positive control (added after the rule): the harness sees the data move
something in 29 of Judge 3's 31 counterexamples in `timing_ce/`. The other
two are out of scope by design: r10_lc needs the line decoder, and r8_t1b
moves an RX push, not a pin.

## Deviations

1. **Two programs: no verdict within the cap.** Shards 9 and 26 crashed
   their xdist workers in the declared run, with no Python error. Run alone
   under a 30 min / 3 GB watchdog, the tool's `analyse()` passed 3 GB in 6 s
   (11609) and 12 s (12906). The harness is not the slow part: with the tool's
   verdict stubbed, its full enumeration (768 runs) takes 0.4 s for each.
   A stack sample puts both in phase 2 of `analyse()`, the per-anchor offset
   table (`_segment_offsets` -> `Offsets.add`). That phase runs before the
   two-copy data search, and `NODE_LIMIT`/`PAIR_LIMIT` do not bound it.
   This is a finding about the tool: it can fail to finish, within 3 GB, on
   a valid program. It does not then print `INCOMPLETE`. The rule's "search
   stopped at its limit = flagged" does not cover this, so these two are
   counted as neither flagged nor unflagged.

   - 11609: `in x, 2; pull block; out isr, 4; in time, 4; jmp !osre, 9;
     out y, 1; jmp x!=y, 8; jmp pin, 9; jmp pin, 7 [16]; jmp x--, 7;
     in null, 1 [23]; skip !flag 5`. No side-set; wrap 0..11. Autopull at 5,
     X = 0xFFFF, Y = 1, CRC = 7. Pins told: IN_BASE 1, OUT_BASE 4,
     OUT_COUNT 1, JMP_PIN 7, DIFF 1, line decoder off. It writes no pins.
   - 12906 (side-set 2): `jmp x!=y, 2 side 1; wait 1 flag 5 timeout side 2;
     jmp x--, 0 side 3 [7]; set flag, 6 side 1 [2]`. Wrap 0..3.
     PULL_THRESH 13, autopush at 4, CRC_IN, X = 2, Y left to the host,
     CRC = 1. Pins not told.

   Neither can change the 0. 11609 writes no pins, so it would not be run.
   For 12906 the full enumeration sees no data dependence of any kind, so
   even an "unflagged" verdict would not be a counterexample.
   Reproduce: `python3 -c "import sys; sys.path[:0]=['tests','.']; import test_timing_tool_crosscheck as X; from pemu.timing import analyse; c=X.gen_program(12906); analyse(c['prog'], c['tool_cfg'])"`
   in `sw/` (it uses memory without bound).
2. The first launch (commit ed77065d) was killed after 76 min with no
   shard done, because the record comparison was quadratic. Fixed in
   1aed1a90: runs are grouped by opportunity signature, with the same
   verdicts. That launch left no results.
3. The declared run took 2 h 48 min of wall time, over the 1.5 h guide. The
   Mac was shared, at load about 9, and the two runaway programs held their
   workers. Total harness CPU: 9,513 s.
4. Shards 9 and 26 were finished one program at a time, niced, each program
   in a child process under the same watchdog. That is the same code and
   the same programs as the declared run, but outside pytest. Their JSON
   was merged with the other 38 shards for the counts above.
