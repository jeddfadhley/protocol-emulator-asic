#!/usr/bin/env bash
# Receive round: pause or resume the unattended driver and every session it
# started (SIGSTOP / SIGCONT), as Round 5's pause script did. Each use is a
# line in ~/stranger-rx-driver/pause.log and goes in RECEIVE-RESULTS.md.
#   stranger/receive_pause.sh pause|resume|status
set -euo pipefail
LOG=$HOME/stranger-rx-driver/pause.log
pids() {
  local all="" p kids
  for p in $(pgrep -f 'receive_driver.sh|run_receive.sh|continue_receive.sh|stranger-rx[a-z]*-logs/' || true); do
    all="$all $p"; kids=$(pgrep -P "$p" || true); all="$all $kids"
    for k in $kids; do all="$all $(pgrep -P "$k" || true)"; done
  done
  echo $all | tr ' ' '\n' | sort -un | grep -v "^$$\$" || true
}
case "${1:-status}" in
  pause)  P=$(pids); for p in $P; do kill -STOP "$p" 2>/dev/null || true; done
          echo "$(date -u +%FT%TZ) PAUSED (SIGSTOP): $(echo $P)" | tee -a "$LOG" ;;
  resume) P=$(pids); for p in $P; do kill -CONT "$p" 2>/dev/null || true; done
          echo "$(date -u +%FT%TZ) RESUMED (SIGCONT): $(echo $P)" | tee -a "$LOG" ;;
  status) for p in $(pids); do ps -o pid=,stat=,etime=,command= -p "$p" | cut -c1-150; done ;;
  *) echo "pause|resume|status" >&2; exit 2 ;;
esac
