# Follow-up to the per-program timing proofs: pre-note (15 Dec 2026)

Status: committed 15 Dec 2026, before the follow-up run. Owner approved.

## What this changes, and why it is disclosed

The counted run ([`docs/ni-all-results.md`](../../docs/ni-all-results.md), run 48915501079) left eight programs UNKNOWN.
Those eight verdicts stand. Nothing in that page, in `docs/ni-all-results/` or in [`formal/niall/`](../niall/) is edited.

This follow-up changes the method after the UNKNOWN results were seen.
It adds helper invariants to the harness, chosen by reading the states on which the induction step failed.
Every added invariant is an assertion. None is assumed. A PASS proves each one together with the claim.
A reader should weigh the follow-up as a second attempt with a method fitted to the eight programs.

## Why induction failed in the counted run

The induction step starts from any state that satisfies the assertions, reachable or not.
The counted harness left these unreachable states open. `formal/niall2/cti.py` prints them for any program.

| State left free | What the solver did with it | Programs |
|---|---|---|
| `pop_armed`, the RX FIFO's read-snapshot flag, was not compared between the chips | One chip popped the RX FIFO on a host commit and the other did not, so `rx_count` and then every stall differed | `pdm_mic`, `prbs_tx`, `spi_fast`, `spi_master` |
| A `wake` or `page` was armed in a program that has neither instruction | An armed wake read a flag the harness does not compare. An armed page sent a jump outside the program | `reflex`, `vga_sync`, `vga_pixels`, `vga_plasma` |
| The cancel flag was set at a word that follows no `skip` | `mov y, crc` was cancelled, so Y kept per-chip data at a word where the helpers say it holds none | `vga_sync`, `vga_pixels`, `vga_plasma` |
| The host script was still running with the engine's PC and configuration arbitrary | The script's per-chip Y write landed while the PC sat at a word where Y must hold no data | `vga_sync`, `vga_pixels`, `vga_plasma` |

`vga_pixels` and `vga_plasma` run `vga_sync` on engine 0, so they inherit its rows.
For the first four programs `pop_armed` alone closes the induction step at k = 6.

## The added invariants

`formal/niall2/inv.py` generates them from the job, the host script and the timing tool's reachable PC set.
All eight programs get every group that applies. Names start `h_n2_`.

| Name | Says |
|---|---|
| `h_n2_e<E>_pop_armed` | The RX FIFO read-snapshot flag agrees in both chips. Only for a program that uses the RX FIFO |
| `h_n2_idle`, `h_n2_e<E>_idle_pc` | Before the script's last write no engine is enabled, and a program's PC is 0 |
| `h_n2_e<E>_cfg_<reg>` | Once the script has written CLKDIV, PROG, PINMAP, PINCFG, SHIFT, TIMEOUT or TRAP, the register holds that value in both chips |
| `h_n2_e<E>_no_page`, `_no_wake`, `_no_wait` | A program with no `page`, `wake` or `wait` instruction never arms one |
| `h_n2_e<E>_annul_pc` | The cancel flag is set only while the PC is at the word after a `skip` |
| `h_n2_e<E>_pc_reach` | The PC is one of the PCs in the timing tool's reachable set |

The last row uses the tool's PC set as a candidate only. The solver proves it on the RTL, or the helper is dropped and listed.

## What does not change

- The claim assertions `claim_*`, the two chips, the host model, the free inputs and every original helper are `formal/niall/gen.py`'s text. `gen2.py` only inserts lines.
- The rule is `formal/niall/RULES.md` as it stands: ladder, base case, induction step, dropping rule, claim-only search, cover, verdict words. `prove.py` runs `run.py`'s `Runner` unchanged.
- The RTL is `v5-final`'s. `build.py` runs `formal/ni_pad.sh`'s recipe and adds one output port per engine for `pop_armed`. A port adds no logic.
- A FAIL is published as it falls and the program is not rerun.

## Which run counts

The follow-up run is the first run of `.github/workflows/ni-all2.yaml`, started by hand on main, with `"counted": true` in `formal/niall2/run.json`, on a commit that contains this note.
It covers all eight programs with 300 minutes each, on the counted run's runner (`ubuntu-24.04`) and the same tool setup step, which installs the latest OSS CAD Suite. Tool versions may therefore be newer than the counted run's; each job logs them.
Each job checks its harness against `formal/niall2/harness.sha256`, written with this note.
Its results go in a new page beside `docs/ni-all-results.md`. The eight UNKNOWN rows there are not relabelled.

The run also has a negative control, `formal/niall2/control.py`.
It runs the same prover with every added invariant on `formal/leak/leak_tx.pasm`, where one data bit picks a branch.
The control must end FAIL. A control that passes voids the follow-up.

That FAIL comes from the claim-only search, which drops every helper, so it does not test the added invariants.
A second control, `formal/niall2/mutant.py`, does. It makes one added invariant false at a time, five in all.
Each false invariant must fail its own assertion in the base case or the induction step at k = 6.
A false invariant that passes both voids the follow-up.

## Pilots already run, not verdicts

The invariants were developed on a Mac on 15 Dec 2026 with Yosys 0.69 and Yices 2.7.0. The counted run used Yosys 0.71+234 and Yices 2.8.0.
With the harnesses hashed in `harness.sha256`, all eight pilots ended PASS at k = 6 with no helper dropped, the control ended FAIL and the five mutants were caught.
Each pilot took under 90 seconds. Induction-step CTIs before that were read to pick the invariants, as said above.
These pilots are disclosed so the counted follow-up is not mistaken for a first look.

## Limits

A PASS covers one program in one configuration on RTL pads, as in the counted run.
The follow-up says nothing about the 31 flagged programs.
