# Dress rehearsal (off-record): wiegand

Not part of any result. `wiegand` is outside the pool (pool.txt excludes
it: "already done by PEMU"). Each try ran `stranger/run_xvendor.sh rehearsal`
in a scratch worktree on a local branch, never pushed, seeded "dry-run".
Local paths are replaced by `<lab>`, `~` and `<tmp>`.

| try | what happened | harness problem | fixed in |
|---|---|---|---|
| 1 | examiner, task review, seal, GPT programmer (ok, 4 min) | the hand-in reviewer wrote `review.md` at its sandbox root (also named `all`), not `stranger/all/`; the copy-back stopped the driver. It also lacked RECEIVE-PREREG.md, which this round cites | `ffbb6fa0`: the copy-back also takes the root file (and logs it); reviewers get both preregs |
| 2 | fault test: the harness was killed 90 s into the programmer session, then restarted | none in the fault path: the stale container was stopped, the **same Codex thread** was resumed with "Continue." (rerun 1 of 2), and it completed. Model PASS 9/9 (all 5 corners), RTL PASS 9/9, 6,000,441 clocks in lockstep. Found: the local RTL step's `make` exited 2 (cocotb's result checker split the spaced repository path; the test itself passed); the reviewer could not see the proxy log or the fault's reason | `71884dcd`: RTL output off the spaced path; proxy log saved as an audit file; times and reruns in the audit |
| 3 | clean run, every step, no harness error | none | - |

## Try 3 (the clean run), 2026-12-14 UTC

| step | result |
|---|---|
| examiner (Claude Opus 5.5) | 16:54 to 18:00 (66 min); SELFTEST OK (organiser rerun) |
| task-sheet review | 1 sheet, 0 invalid; seal written |
| programmer (`gpt-6.3-astra`, effort `high`, Codex 0.177.3 in Docker) | 18:07 to 18:16 (9 min), ended normally, 0 reruns; claimed "pass" |
| audit | 0 files changed or added outside its folder; 0 commands to review; 0 outside paths; proxy: only chatgpt.com and ab.chatgpt.com passed; 14 startup requests to `*.oaiusercontent.com` refused |
| hand-in review (Claude) | host help: none; received by firmware: yes; 0 breaches |
| model verdict ("dry-run" seed) | **PASS, 10/10 messages**, reads 31 of 376; every corner (fast, slow, fast_wide, slow_narrow) 10/10 |
| RTL (Verilator, host over SPI, local) | **PASS, 10/10**, same pins as the model on all 4,389,215 clocks, 33 reads compared; decoder on the RTL trace 10/10, 0 warnings; `make` exit 0 |
| checksums | `results/SHA256SUMS-*` after every step |

Files: `try3/hidden-test/`, `try3/handin/`, `try3/results/` (audits,
reviews, proxy log, verdicts, `rtl/`), `try3/driver.log`;
`try2-fault-test/` (the resume record); `try1/driver.log`.

## The new judging path on a published hand-in

`receive.py judge-other -rx <out> microwire` (the new code, receive round
settings) reproduced the published `results-receive/microwire.model.json`
field for field: PASS 12/12, reads 149/388, both corners. The RTL rerun
(`test/stranger_rtl.py --sim verilator microwire-rx`, local) gave the
published PASS: 1,400,001 clocks in lockstep, 294 reads compared, 220/220
decoder texts.
