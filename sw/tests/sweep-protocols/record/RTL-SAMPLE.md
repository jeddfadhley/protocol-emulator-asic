# Coverage sweep: RTL sample

40 feasible variants, drawn by the sweep's own seed, were rerun on the RTL (Verilator) in lockstep with the reference model.

**Result: 40 of 40 PASS. The RTL equals the model on every compared clock in all 40.** 3,295,467 clocks in total.

- Run: [49452956239](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49452956239) (workflow `invented`, commit 95d0af2d, jobs `invented-sweep-rtl-0` to `-3`).
- One line per variant: [rtl-sample-verdicts.txt](rtl-sample-verdicts.txt), built from the run's `.rtl.json` artifacts.
- The job step ends in `|| true`, so the job colour proves nothing. The counts above come from the verdict files.
