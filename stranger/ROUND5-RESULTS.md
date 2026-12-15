# Stranger round 5: results

Status, 14 Dec 2026, 21:40 UTC: **judging in progress.** Judge 1 (with 3)
and the hand-in review are done; judges 2 and 4 are queued on GitHub. Every
deviation from the pre-registration is in
[ROUND5-DEVIATIONS.md](ROUND5-DEVIATIONS.md) (sections 1 to 5); the table
below keeps the first entry.

## Record

| step | when (UTC) | commit / run | result |
|---|---|---|---|
| hand-ins and programmer audit pushed | 11 Dec 01:07:21 | `4fa8316d` | 68 hand-ins, all sessions exit 0 |
| deviations (judging starts late) pushed | 14 Dec 19:14:08 | `8a8d4380` | ROUND5-DEVIATIONS.md section 4 |
| hand-in reviewer session | 14 Dec 19:14:14-19:20:39 | `9ede1760` | [review.md](results-round5/review.md): 68 decoders, 1 host help (avr_pdi), 0 breaches |
| seed stored | 14 Dec 19:21:15 | `cb8371cc` | drand quicknet 34729012, `cd78b987...b9ec15`, four relays agree |
| judge 1 (model, stand-in) + 3 (limits, host words) | 14 Dec 19:22-20:40 | `1e2ef45b`, [judge1/](results-round5/judge1/) | **68 of 68 PASS** |
| judge 2 (sigrok-cli: Ubuntu package with pinned decoders; 0.7.2 built at the pinned commit) | queued | sigrok.yaml run [49464691117](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49464691117) | pending |
| judge 4 (RTL, Verilator, lock `05ab6850`) | queued | stranger-rtl.yaml set=round5 run [49386267443](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49386267443) | pending |
| controls (blind-controls) | not run | - | not done (ROUND5-DEVIATIONS.md section 4) |

So far: avr_pdi is "pass with host help" at best (the reviewer: its
handin.py looks up the PDI instruction opcode on the host). No breach. z80,
predicted "does not fit", passes judge 1: its examiner's task sheet asks for
the 14 signals the chip can drive. The other 67 can still pass.

## Deviations from the pre-registration

| When (UTC) | What | Effect on the result |
|---|---|---|
| 10 Dec 08:45 | All round 5 processes paused with SIGSTOP (pause-0845.sh; pids and resume command in /Users/jedd/stranger-r5-driver/pause.log) so the Mac was free for the owner's lab session. Scheduled to resume at 20:00 the same day (nohup job, logged to the same file). | Wall-clock only: SIGSTOP freezes the processes without changing their inputs, prompts or hidden tests. Any per-session wall-clock timeout that counts paused time must be reported with the affected sessions. |
