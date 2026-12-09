#!/usr/bin/env bash
# Round 5 examiner phase, unattended (ROUND5-PREREG.md, "Schedule").
#   nohup stranger/round5_examiners.sh > ~/stranger-r5-driver/examiners.log 2>&1 &
# Waits until START (default Thu 10 Dec 2026 10:00 UTC), runs the 68 examiner
# sessions 4 at a time, one Continue. for infrastructure errors, then audit,
# copy back, selftest, leak scan, the task-sheet reviewer session, seal,
# commit and push [skip ci]. Stops (no seal) on any harness error.
set -euo pipefail
TRAILER=$(printf "\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01GLEUS3fPzrJXVMFqNuL6LS")
W=$(cd "$(dirname "$0")/.." && pwd); cd "$W"
START=${START:-1796896800}            # 2026-12-10T10:00:00Z
RUN=$HOME/stranger-r5e; MODEL=claude-opus-5-5
NAMES=$(grep -v '^#' stranger/round5.txt | grep .)
log() { echo "$(date -u +%FT%TZ) $*"; }
[ "$(git rev-parse --abbrev-ref HEAD)" = stranger-round5 ] || { log "not on stranger-round5"; exit 1; }
[ -z "$(git status --porcelain -- stranger sw docs)" ] || { log "uncommitted changes"; exit 1; }
while [ "$(date -u +%s)" -lt "$START" ]; do sleep 30; done
log "examiner phase starts"
stranger/run_round5.sh examiner "$RUN" "$MODEL" $NAMES
stranger/continue_round5.sh "$RUN" "$MODEL" $NAMES
mkdir -p stranger/results-round5
cp "$RUN-logs/claude-version.txt" stranger/results-round5/claude-version-examiner.txt
for p in $NAMES; do
  python3 stranger/round5.py check examiner "$p" "$RUN/$p" "$RUN-logs/$p" >> stranger/results-round5/audit-examiner.txt 2>&1 || true
  python3 stranger/round5.py back examiner "$p" "$RUN/$p" || true
  rm -rf "stranger/r5/$p/__pycache__"
  if [ -f "stranger/r5/$p/hidden.py" ]; then python3 stranger/round5.py selftest "$p" || true; fi
done
log "selftests: $(grep -l 'SELFTEST OK' stranger/r5/*/selftest.txt | wc -l) OK of $(echo "$NAMES" | wc -l)"
python3 stranger/round5.py leakscan > /dev/null
git add stranger/r5 stranger/results-round5
git commit -q -m "Stranger round 5: the 68 examiner sessions (hidden tests, task sheets, notes, selftests, audit, leak scan), before the task-sheet review [skip ci]$TRAILER" || true
# the task-sheet reviewer session (reads every TASK.md, decoder and the leak scan)
stranger/run_round5.sh taskreview "$HOME/stranger-r5t" "$MODEL" all
stranger/continue_round5.sh "$HOME/stranger-r5t" "$MODEL" all
python3 stranger/round5.py check taskreview all "$HOME/stranger-r5t/all" "$HOME/stranger-r5t-logs/all" > stranger/results-round5/audit-taskreview.txt 2>&1 || true
python3 stranger/round5.py back taskreview all "$HOME/stranger-r5t/all"
python3 stranger/round5.py seal
git add stranger/r5 stranger/results-round5
git commit -q -m "Stranger round 5 SEAL: task-sheet review and SHA-256 of every hidden test, task sheet, note and selftest (stranger/r5/SHA256SUMS), pushed before any programmer session: the pre-registration [skip ci]$TRAILER"
git push -q origin stranger-round5
log "SEAL pushed: $(git rev-parse HEAD)"
date -u +%FT%TZ > "$HOME/stranger-r5-driver/SEALED"
git rev-parse HEAD >> "$HOME/stranger-r5-driver/SEALED"
