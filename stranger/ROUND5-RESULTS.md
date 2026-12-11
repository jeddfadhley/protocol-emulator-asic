# Stranger round 5: results

Results are filled in when the round finishes (see ROUND5-PREREG.md). This file is started early only to log deviations as they happen.

## Deviations from the pre-registration

| When (UTC) | What | Effect on the result |
|---|---|---|
| 10 Dec 08:45 | All round 5 processes paused with SIGSTOP (pause-0845.sh; pids and resume command in /Users/jedd/stranger-r5-driver/pause.log) so the Mac was free for the owner's lab session. Scheduled to resume at 20:00 the same day (nohup job, logged to the same file). | Wall-clock only: SIGSTOP freezes the processes without changing their inputs, prompts or hidden tests. Any per-session wall-clock timeout that counts paused time must be reported with the affected sessions. |
