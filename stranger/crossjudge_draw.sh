#!/usr/bin/env bash
# Cross-vendor-judged round: the draw (CROSSJUDGE-PREREG.md, "The draw").
#   nohup caffeinate -is stranger/crossjudge_draw.sh >> ~/xj-run/draw.log 2>&1 &
# Waits for the drand quicknet round of the first 12:00:00 UTC on or after
# 21 Dec 2026 that is at least 60 minutes after the pre-registration's push
# (fetch_crossjudge_beacon.py draw: two relays must agree), draws 12 of
# round5.txt with draw.py, commits draw-crossjudge.txt, crossjudge.txt and
# the beacon, and pushes. It does not start the driver.
set -euo pipefail
TRAILER=$(printf "\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01GLEURzLVNkysrWptbPVVd3")
W=$(cd "$(dirname "$0")/.." && pwd); cd "$W"
log() { echo "$(date -u +%FT%TZ) $*"; }
[ "$(git rev-parse --abbrev-ref HEAD)" = stranger-crossjudge ] || { log "not on stranger-crossjudge"; exit 1; }
[ -f stranger/crossjudge.txt ] && { log "crossjudge.txt exists: the draw is done"; exit 0; }
git fetch -q origin stranger-crossjudge
# the push time: when origin first had the pre-registration (git push records no time,
# so the local log of the push, ~/xj-run/prereg-push.txt, is used if present)
PUSHED=$(cat "${XJ_RUN:-$HOME/xj-run}/prereg-push.txt" 2>/dev/null || \
         git log -1 --format=%ct origin/stranger-crossjudge -- stranger/CROSSJUDGE-PREREG.md)
[ -n "$PUSHED" ] || { log "the pre-registration is not on origin/stranger-crossjudge"; exit 1; }
read -r RND WHEN <<< "$(python3 stranger/fetch_crossjudge_beacon.py when draw "$PUSHED")"
log "pre-registration pushed $(date -u -r "$PUSHED" +%FT%TZ); draw round $RND at $WHEN"
python3 stranger/fetch_crossjudge_beacon.py draw "$PUSHED"
python3 stranger/draw.py --round "$RND" --pool stranger/round5.txt --count 12 \
  "$(head -1 stranger/beacon-crossjudge-draw.txt)" > stranger/draw-crossjudge.txt
cat stranger/draw-crossjudge.txt
{ echo "# The crossjudge round's 12 decoders (CROSSJUDGE-PREREG.md), in draw order = run order: draw-crossjudge.txt"
  sed -n 's/^ *[0-9][0-9]*\. //p' stranger/draw-crossjudge.txt; } > stranger/crossjudge.txt
[ "$(grep -vc '^#' stranger/crossjudge.txt)" -eq 12 ] || { log "the draw did not give 12 names"; exit 1; }
git add stranger/draw-crossjudge.txt stranger/crossjudge.txt stranger/beacon-crossjudge-draw.txt stranger/results-crossjudge
git commit -q -m "Crossjudge: the draw (drand quicknet $RND, $WHEN): $(grep -v '^#' stranger/crossjudge.txt | tr '\n' ' ')[skip ci]$TRAILER"
git push -q origin stranger-crossjudge
log "draw pushed: $(git rev-parse HEAD)"
