# Follow-up timing proofs: all eight UNKNOWN programs proved

The [counted run](ni-all-results.md) proved 9 of the 17 programs the timing tool qualifies and left 8 UNKNOWN. Those eight verdicts stand on that page.

This follow-up added helper invariants to the same harness, chosen after reading why induction failed. Every helper is an assertion, proved together with the claim; none is assumed. The method change, the earlier pilots and the rule for which run counts were declared first in [`formal/niall2/PRENOTE.md`](../formal/niall2/PRENOTE.md). One deviation is recorded in [`formal/niall2/DEVIATIONS.md`](../formal/niall2/DEVIATIONS.md): the first run stopped in a setup step before any prover ran.

**Counted run:** [49629359931](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49629359931), main `c6b5fd5f`, 15 December 2026. Tools: Yosys 0.71+245, Yices 2.8.0. The original counted run used Yosys 0.71+234 and the same Yices.

| Program | Verdict | Induction depth | Solver time | Cover | Helpers dropped |
|---|---|---|---|---|---|
| `pdm_mic` | PASS | 6 | 8.4 s | PASSED | none |
| `prbs_tx` | PASS | 6 | 16.9 s | PASSED | none |
| `reflex` | PASS | 6 | 12.6 s | PASSED | none |
| `spi_fast` | PASS | 6 | 14.5 s | PASSED | none |
| `spi_master` | PASS | 6 | 26.8 s | PASSED | none |
| `vga_sync` | PASS | 6 | 30.2 s | PASSED | none |
| `vga_pixels` | PASS | 6 | 104.2 s | PASSED | none |
| `vga_plasma` | PASS | 6 | 118.6 s | PASSED | none |

Depth is in half clocks. Each result is a JSON file in [`ni-all2-results/`](ni-all2-results/).

**Negative controls, same run:**

- `leak_tx`, where one data bit picks a branch, ended **FAIL** with a counterexample from reset, as it must ([`leak_tx.json`](ni-all2-results/leak_tx.json)).
- Five mutants each make one added helper false. Every one failed its own assertion in the base case or the induction step at depth 6, so the helpers are checked, not assumed.

**What this means.** Together with the counted run, all 17 programs the timing tool qualifies are now proved end to end: data cannot move a pin change to another clock tick. Nine were proved by the original method and eight by this declared follow-up.

**Limits.** Each PASS covers one program in one configuration on RTL pads, as before. The timing tool itself is still unproved; it is tested. This says nothing about the 31 pin-driving programs the tool does not qualify.
