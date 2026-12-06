Live progress of layout runs (gds-quick, gds-sweep, gds-split).

Each running LibreLane job writes progress/<run_id>-<job>.json here every ~3 min
(tools/progress_heartbeat.py). Read them with tools/runs_status.py. This branch is
orphan (no shared history) and is never merged; files can be deleted at any time.
