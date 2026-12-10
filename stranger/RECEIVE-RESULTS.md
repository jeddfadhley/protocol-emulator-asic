# Receive round: results

Pre-registration: [RECEIVE-PREREG.md](RECEIVE-PREREG.md). This file records
what happened. **Status: every hand-in and review is committed; waiting for the seed; no verdict exists yet.**

## Record

| when (UTC) | what | commit / reference |
|---|---|---|
| 2026-12-10 16:30 | harness pushed (not the pre-registration) | `9220b874` |
| 2026-12-10 16:32:31 | **pre-registration pushed**, 57 minutes before the draw's round | `71baeea0` |
| 2026-12-10 17:30:22 | the draw (drand quicknet 34706812, four relays agree): microwire, usb_power_delivery, tlc5620, sae_j1850_vpw, st7735, ir_rc5, maple_bus, sda2506; the unattended driver started | `7ee8dae3` |
| 2026-12-10 17:33 to 17:49 | examiner phase: 8 sessions, all ended normally (no `Continue.`); organiser selftest: 8 SELFTEST OK of 8 | `8ab5bc63` |
| 2026-12-10 18:00 to 18:02 | task-sheet reviewer session: 8 sheets, 0 invalid; **seal pushed** | `299e4ac8` |
| 2026-12-10 18:02 | programmer phase started (after the seal was on origin) | driver.log |
| 2026-12-10 18:25 | the example on the RTL (receive.yaml job `kit`, run 48596507922 on `4ae28f7d`, queued on GitHub from 16:44): kit tests 30 passed; the example hand-in over SPI on Verilator: **PASS**, 12/12 messages, 72 host reads (limit 304), cocotb test PASS (lockstep with the model and the decoder's verdict on the RTL trace). The job itself ended red for the reason in deviation 3 | run 48596507922 |
| 2026-12-10 18:58:00 to 19:11:53 | everything paused by the owner (deviation 4) | `~/stranger-rx-driver/pause.log` |
| 2026-12-10 18:02 to 19:57 | programmer phase: 8 sessions, all ended normally (no `Continue.`; st7735 ended 19:16:24 and ir_rc5 19:57:42, both including the pause); all 8 hand-ins claim "pass" (st7735 with a stated limit); hand-ins pushed | `0b16d534` |
| 2026-12-10 19:57 to 20:01 | hand-in reviewer session: 8 decoders, 0 host help, 0 breaches; pushed 17 h 58 min before the seed | `4073eaa4` |

## Deviations from the pre-registration

Every difference between RECEIVE-PREREG.md and what was done, as it happens.

| # | when (UTC) | what the pre-registration says | what happened | effect on the result |
|---|---|---|---|---|
| 1 | 2026-12-10 16:40, before the draw | "Nothing in this file changes" (the file did not change); the harness was frozen by the pre-registration push | one harness fix after the push, before the draw's randomness existed and before any session: `receive.py` now leaves the organiser's example (`example_uart_rx`) out of the two reviewers' sandboxes and the leak scan, so that the reviewers get the 8 drawn decoders only, as the pre-registration's roles table says | none on any verdict; without it the reviewers would also have been shown the example |
| 2 | 2026-12-10 16:50, before the draw | as 1 | a second harness fix before the draw and before any session: `Playback.attach` (rxcommon.py) now puts the signal's first value on the pins from clock 0. Before, a signal line that idles low showed one clock of high at clock 0 (the bench starts input lines high), which a decoder could read as a pulse. Test added (`test_playback_idle_low_lines_show_no_pulse_at_clock_0`) | none on any verdict; it removes a possible false "no valid test" for idle-low signals |
| 3 | 2026-12-10 19:15, after the seal, before any hand-in was copied back and before the seed | the harness was frozen by the pre-registration push | a fix to the CI workflow only (`.github/workflows/receive.yaml`): the per-hand-in counts file (`<decoder>.rx.json`) was written into the folder whose `*.json` files `test/stranger_rtl.py --table` reads, so the table step raised (KeyError) after the RTL test itself had passed, and the `kit` job ended red. The counts now go to `out/rx/`. No file that any session gets, and nothing in the kit or the judge, changed | none on any verdict; without it the RTL jobs' summary tables would have failed |
| 4 | 2026-12-10 18:58:00 to 19:11:53 | sessions run unattended; "pause and resume with receive_pause.sh (each use is published)" | the owner paused everything on the Mac for 13 min 53 s. The driver and its sessions were stopped with `stranger/receive_pause.sh pause` (SIGSTOP) and continued with `resume` (SIGCONT); four simulator processes the script's process search missed (pids 55478, 55490, 57160, 57429: `run_receive.py` runs started by the ir_rc5 programmer) were stopped five seconds later and continued by hand at the same moment as the rest. Two programmer sessions were running and were frozen for that time: **st7735** and **ir_rc5** (both started 18:33:52). maple_bus and sda2506 had already ended (18:44:25, 18:47:49), as had the first four. No session was restarted, given input, or changed; the exact lines are in `~/stranger-rx-driver/pause.log` | the two sessions' wall times include the pause. If either ends without a successful final result, the one `Continue.` of the pre-registration applies and is published as for any infrastructure error |

## Verdicts

None yet: the seed (drand quicknet 34731412, 2026-12-11 14:00:00 UTC) does
not exist.
