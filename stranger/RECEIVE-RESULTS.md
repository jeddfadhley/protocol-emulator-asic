# Receive round: results

Pre-registration: [RECEIVE-PREREG.md](RECEIVE-PREREG.md). This file records
what happened. **Status: in progress; no verdict exists yet.**

## Record

| when (UTC) | what | commit / reference |
|---|---|---|
| 2026-12-10 16:30 | harness pushed (not the pre-registration) | `9220b874` |
| 2026-12-10 16:32:31 | **pre-registration pushed**, 57 minutes before the draw's round | `71baeea0` |
| 2026-12-10 17:30:22 | the draw (drand quicknet 34706812, four relays agree): microwire, usb_power_delivery, tlc5620, sae_j1850_vpw, st7735, ir_rc5, maple_bus, sda2506; the unattended driver started | `7ee8dae3` |
| 2026-12-10 17:31 | the example on the RTL (receive.yaml job `kit`, run 48596507922 on `4ae28f7d`) had been queued on GitHub since 16:44 and had not started; its result is to be added here | - |

## Deviations from the pre-registration

Every difference between RECEIVE-PREREG.md and what was done, as it happens.

| # | when (UTC) | what the pre-registration says | what happened | effect on the result |
|---|---|---|---|---|
| 1 | 2026-12-10 16:40, before the draw | "Nothing in this file changes" (the file did not change); the harness was frozen by the pre-registration push | one harness fix after the push, before the draw's randomness existed and before any session: `receive.py` now leaves the organiser's example (`example_uart_rx`) out of the two reviewers' sandboxes and the leak scan, so that the reviewers get the 8 drawn decoders only, as the pre-registration's roles table says | none on any verdict; without it the reviewers would also have been shown the example |
| 2 | 2026-12-10 16:50, before the draw | as 1 | a second harness fix before the draw and before any session: `Playback.attach` (rxcommon.py) now puts the signal's first value on the pins from clock 0. Before, a signal line that idles low showed one clock of high at clock 0 (the bench starts input lines high), which a decoder could read as a pulse. Test added (`test_playback_idle_low_lines_show_no_pulse_at_clock_0`) | none on any verdict; it removes a possible false "no valid test" for idle-low signals |

## Verdicts

None yet: the seed (drand quicknet 34731412, 2026-12-11 14:00:00 UTC) does
not exist.
