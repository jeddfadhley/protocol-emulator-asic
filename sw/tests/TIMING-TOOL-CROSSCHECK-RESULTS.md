# Timing tool cross-check: results (interim)

Rule: `TIMING-TOOL-CROSSCHECK.md` (commit 44a9fd67, pushed 12 Dec 18:02 GMT,
before any run). Harness: `test_timing_tool_crosscheck.py`. Declared run on
commit 1aed1a90, Mac, `pytest -n 4`, 12 Dec 19:37 to 22:25 GMT.

## Deviations, stated

- First launch (commit ed77065d) killed after 76 min with no shard done: the
  record comparison was quadratic. Fixed in 1aed1a90 (runs grouped by
  opportunity signature; same verdicts). No results from that launch existed.
- Two of 40 shards (9 and 26, 1,000 programs) crashed their xdist worker
  (no Python error in the log; cause not yet known). They are being rerun
  one program at a time to find the cause. **Counts below cover 19,000 of
  the 20,000 declared programs.**
- Run took 2 h 48 min wall, over the 1.5 h guide (the Mac was shared, load ~9).
- Positive control (added after the rule): the harness sees the data move
  something in 29 of Judge 3's 31 counterexamples in `timing_ce/`; the
  other two are out of scope by design (r10_lc needs the line decoder,
  r8_t1b moves an RX push, not a pin).

## Counts (19,000 programs, seed 20261212)

| | |
|---|---|
| Programs that write no pins (not run) | 3,883 |
| Pin-writing programs | 15,117 |
| Not flagged | 7,241 |
| Flagged | 7,876 (1,026 because the search hit its limit) |
| Model runs | 9,719,479 |
| **Counterexamples (unflagged, any kind)** | **0** (kind 1 edge moved: 0; kind 2 opportunities differ: 0; kind 3 side-set PC: 0) |
| Flagged, no dependence seen (conservativeness) | 5,156 of 7,876 (65.5%) |
| Flagged, dependence seen | 2,720 (1,765 with an edge moved) |

How much the unflagged sample tests: in a sample of the first 1,000
unflagged programs, the data changed the output record at all (any value
written) in 116 (11.6%). Most unflagged random programs never let data
reach the pins, so the sample with real data reach is roughly 800 to 850
programs, not 7,241.
