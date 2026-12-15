#!/usr/bin/env bash
# Round 5 programmer phase, unattended (ROUND5-PREREG.md, "Schedule").
#   nohup stranger/round5_programmers.sh > ~/stranger-r5-driver/programmers.log 2>&1 &
# Starts only when ALL hold: the time is past START (default Thu 10 Dec 2026
# 21:05 UTC); the seal commit (~/stranger-r5-driver/SEALED) is on
# origin/stranger-round5; and the go file ~/stranger-r5-driver/GO exists
# (created after the owner's free usage reset). Gives up at DEADLINE
# (default Fri 11 Dec 08:00 UTC) if any is missing. Then runs the 68
# programmer sessions 4 at a time, one Continue. for infrastructure errors,
# audits, copies back (with shims), commits and pushes [skip ci].
set -euo pipefail
TRAILER=$(printf "\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01GLEUS3fPzrJXVMFqNuL6LS")
W=$(cd "$(dirname "$0")/.." && pwd); cd "$W"
START=${START:-1796936700}            # 2026-12-10T21:05:00Z
DEADLINE=${DEADLINE:-1796976000}      # 2026-12-11T08:00:00Z
D=$HOME/stranger-r5-driver
RUN=$HOME/stranger-r5p; MODEL=claude-opus-5-5
log() { echo "$(date -u +%FT%TZ) $*"; }
ready() {
  [ "$(date -u +%s)" -ge "$START" ] && [ -f "$D/GO" ] && [ -f "$D/SEALED" ] || return 1
  git fetch -q origin stranger-round5 && git merge-base --is-ancestor "$(tail -1 "$D/SEALED")" origin/stranger-round5
}
until ready; do
  [ "$(date -u +%s)" -lt "$DEADLINE" ] || { log "not ready by the deadline (time, GO, SEALED); no programmer started"; exit 1; }
  sleep 30
done
[ -z "$(git status --porcelain -- stranger sw docs)" ] || { log "uncommitted changes"; exit 1; }
NAMES=""
for p in $(grep -v '^#' stranger/round5.txt | grep .); do
  if [ -f "stranger/r5/$p/TASK.md" ]; then NAMES="$NAMES $p"; else log "$p: no task sheet (no valid test); no programmer"; fi
done
log "programmer phase starts ($(echo $NAMES | wc -w) decoders) at seal $(tail -1 "$D/SEALED")"
stranger/run_round5.sh programmer "$RUN" "$MODEL" $NAMES
stranger/continue_round5.sh "$RUN" "$MODEL" $NAMES
cp "$RUN-logs/claude-version.txt" stranger/results-round5/claude-version-programmer.txt
for p in $NAMES; do
  python3 stranger/round5.py check programmer "$p" "$RUN/$p" "$RUN-logs/$p" >> stranger/results-round5/audit-programmer.txt 2>&1 || true
  python3 stranger/round5.py back programmer "$p" "$RUN/$p" || true
  rm -rf "stranger/$p-r5/__pycache__"
done
git add stranger
git commit -q -m "Stranger round 5: the programmer hand-ins (stranger/<decoder>-r5/, with shims) and audit, before the seed [skip ci]$TRAILER"
git push -q origin stranger-round5
log "hand-ins pushed: $(git rev-parse HEAD)"
