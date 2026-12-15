#!/usr/bin/env bash
# Receive round: the draw (RECEIVE-PREREG.md, "The draw"), then the driver.
#   nohup caffeinate -is stranger/receive_draw.sh >> ~/stranger-rx-driver/draw.log 2>&1 &
# Waits for drand quicknet round 34706812 (2026-12-10 17:30:00 UTC), fetches
# it from relays that must agree (fetch_receive_beacon.py --draw), draws 8 of
# pool.txt with draw.py, commits draw-receive.txt, receive.txt and the
# beacon, pushes, and starts receive_driver.sh.
set -euo pipefail
TRAILER=$(printf "\n\nCo-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01GLEURzYmoczv9m2cjHkL7x")
W=$(cd "$(dirname "$0")/.." && pwd); cd "$W"
D=$HOME/stranger-rx-driver; mkdir -p "$D"
log() { echo "$(date -u +%FT%TZ) $*"; }
[ "$(git rev-parse --abbrev-ref HEAD)" = stranger-receive ] || { log "not on stranger-receive"; exit 1; }
if [ ! -f stranger/receive.txt ]; then
  while [ "$(date -u +%s)" -lt $((1796923800 + 15)) ]; do sleep 5; done
  python3 stranger/fetch_receive_beacon.py --draw stranger/results-receive
  RND=$(head -1 stranger/beacon-receive-draw.txt)
  python3 stranger/draw.py --round 34706812 --pool stranger/pool.txt --count 8 "$RND" > stranger/draw-receive.txt
  cat stranger/draw-receive.txt
  { echo "# The receive round's 8 decoders (RECEIVE-PREREG.md), in draw order: draw-receive.txt"
    sed -n 's/^ *[0-9][0-9]*\. //p' stranger/draw-receive.txt; } > stranger/receive.txt
  [ "$(grep -vc '^#' stranger/receive.txt)" -eq 8 ] || { log "draw did not give 8 names"; exit 1; }
  git add stranger/receive_draw.sh stranger/draw-receive.txt stranger/receive.txt stranger/beacon-receive-draw.txt stranger/results-receive
  git commit -q -m "Receive round: the draw (drand quicknet 34706812, 2026-12-10 17:30:00 UTC): $(grep -v '^#' stranger/receive.txt | tr '\n' ' ')[skip ci]$TRAILER"
  git push -q origin stranger-receive
  log "draw pushed: $(git rev-parse HEAD)"
fi
log "starting the driver"
exec stranger/receive_driver.sh >> "$D/driver.log" 2>&1
