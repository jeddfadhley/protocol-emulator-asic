# Receive round: results

Pre-registration: [RECEIVE-PREREG.md](RECEIVE-PREREG.md). This file records
what happened. **Status: in progress; no verdict exists yet.**

## Record

| when (UTC) | what | commit / reference |
|---|---|---|
| 2026-12-10 16:30 | harness pushed (not the pre-registration) | `9220b874` |
| 2026-12-10 16:32:31 | **pre-registration pushed**, 57 minutes before the draw's round | `71baeea0` |

## Deviations from the pre-registration

Every difference between RECEIVE-PREREG.md and what was done, as it happens.

| # | when (UTC) | what the pre-registration says | what happened | effect on the result |
|---|---|---|---|---|
| 1 | 2026-12-10 16:40, before the draw | "Nothing in this file changes" (the file did not change); the harness was frozen by the pre-registration push | one harness fix after the push, before the draw's randomness existed and before any session: `receive.py` now leaves the organiser's example (`example_uart_rx`) out of the two reviewers' sandboxes and the leak scan, so that the reviewers get the 8 drawn decoders only, as the pre-registration's roles table says | none on any verdict; without it the reviewers would also have been shown the example |

## Verdicts

None yet: the seed (drand quicknet 34731412, 2026-12-11 14:00:00 UTC) does
not exist.
