#!/usr/bin/env bash
# Receive round, unattended (RECEIVE-PREREG.md, "Schedule"); Round 5's
# round5_examiners.sh and round5_programmers.sh in one file.
#   nohup caffeinate -is stranger/receive_driver.sh >> ~/stranger-rx-driver/driver.log 2>&1 &
# Needs the draw committed (stranger/receive.txt). Phases, each skipped if its
# marker in ~/stranger-rx-driver/ exists (so the driver can be restarted):
#   1 examiners   8 sessions, one Continue. for infrastructure errors, audit,
#                 copy back, organiser selftest, leak scan, commit
#   2 seal        task-sheet reviewer session, SHA256SUMS, commit, push
#   3 programmers only decoders with a task sheet; starts only when the seal
#                 commit is on origin/stranger-receive; sessions, Continue.,
#                 audit, copy back with shims, commit, push
#   4 reviewer    the hand-in reviewer session, commit, push (before the seed)
#   5 judge       waits for the seed (--late if phase 4 ended after the first
#                 seed round's time), model verdicts and corners, commit and
#                 push WITHOUT [skip ci]: receive.yaml then runs the RTL
#                 reruns and the real sigrok-cli on GitHub
# Stops on any harness error. Pause and resume: stranger/receive_pause.sh.
set -euo pipefail
TRAILER=$(printf "\n\nCo-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01GLEURzYmoczv9m2cjHkL7x")
W=$(cd "$(dirname "$0")/.." && pwd); cd "$W"
D=$HOME/stranger-rx-driver; mkdir -p "$D"
MODEL=claude-opus-5-5
SEED_TIME=1796997600                  # 2026-12-11T14:00:00Z, drand quicknet 34731412
NAMES=$(grep -v '^#' stranger/receive.txt | grep .)
log() { echo "$(date -u +%FT%TZ) $*"; }
[ "$(git rev-parse --abbrev-ref HEAD)" = stranger-receive ] || { log "not on stranger-receive"; exit 1; }
[ "$(echo "$NAMES" | wc -l)" -eq 8 ] || { log "receive.txt must hold the 8 drawn decoders"; exit 1; }
clean() { [ -z "$(git status --porcelain -- stranger sw docs)" ] || { log "uncommitted changes"; exit 1; }; }
mkdir -p stranger/results-receive

if [ ! -f "$D/EXAMINED" ]; then
  clean
  log "phase 1: examiners ($(echo $NAMES))"
  stranger/run_receive.sh examiner "$HOME/stranger-rxe" "$MODEL" $NAMES
  stranger/continue_receive.sh "$HOME/stranger-rxe" "$MODEL" $NAMES
  cp "$HOME/stranger-rxe-logs/claude-version.txt" stranger/results-receive/claude-version-examiner.txt
  for p in $NAMES; do
    python3 stranger/receive.py check examiner "$p" "$HOME/stranger-rxe/$p" "$HOME/stranger-rxe-logs/$p" >> stranger/results-receive/audit-examiner.txt 2>&1 || true
    python3 stranger/receive.py back examiner "$p" "$HOME/stranger-rxe/$p" || true
    rm -rf "stranger/rx/$p/__pycache__"
    if [ -f "stranger/rx/$p/hidden.py" ]; then python3 stranger/receive.py selftest "$p" || true; fi
  done
  log "selftests: $(grep -l 'SELFTEST OK' stranger/rx/*/selftest.txt | grep -vc example_uart_rx) OK of 8"
  python3 stranger/receive.py leakscan > /dev/null
  git add stranger/rx stranger/results-receive
  git commit -q -m "Receive round: the 8 examiner sessions (hidden tests, task sheets, notes, selftests, audit, leak scan), before the task-sheet review [skip ci]$TRAILER"
  date -u +%FT%TZ > "$D/EXAMINED"
fi

if [ ! -f "$D/SEALED" ]; then
  clean
  log "phase 2: task-sheet review and seal"
  stranger/run_receive.sh taskreview "$HOME/stranger-rxt" "$MODEL" all
  stranger/continue_receive.sh "$HOME/stranger-rxt" "$MODEL" all
  python3 stranger/receive.py check taskreview all "$HOME/stranger-rxt/all" "$HOME/stranger-rxt-logs/all" > stranger/results-receive/audit-taskreview.txt 2>&1 || true
  python3 stranger/receive.py back taskreview all "$HOME/stranger-rxt/all"
  python3 stranger/receive.py seal
  git add stranger/rx stranger/results-receive
  git commit -q -m "Receive round SEAL: task-sheet review and SHA-256 of every hidden test, task sheet, note and selftest (stranger/rx/SHA256SUMS), pushed before any programmer session [skip ci]$TRAILER"
  git push -q origin stranger-receive
  log "SEAL pushed: $(git rev-parse HEAD)"
  { date -u +%FT%TZ; git rev-parse HEAD; } > "$D/SEALED"
fi

PNAMES=""
for p in $NAMES; do
  if [ -f "stranger/rx/$p/TASK.md" ]; then PNAMES="$PNAMES $p"; else log "$p: no task sheet (no valid test); no programmer"; fi
done

if [ ! -f "$D/HANDED" ]; then
  clean
  git fetch -q origin stranger-receive
  git merge-base --is-ancestor "$(tail -1 "$D/SEALED")" origin/stranger-receive || { log "the seal is not on origin"; exit 1; }
  log "phase 3: programmers ($(echo $PNAMES | wc -w) decoders) at seal $(tail -1 "$D/SEALED")"
  stranger/run_receive.sh programmer "$HOME/stranger-rxp" "$MODEL" $PNAMES
  stranger/continue_receive.sh "$HOME/stranger-rxp" "$MODEL" $PNAMES
  cp "$HOME/stranger-rxp-logs/claude-version.txt" stranger/results-receive/claude-version-programmer.txt
  for p in $PNAMES; do
    python3 stranger/receive.py check programmer "$p" "$HOME/stranger-rxp/$p" "$HOME/stranger-rxp-logs/$p" >> stranger/results-receive/audit-programmer.txt 2>&1 || true
    python3 stranger/receive.py back programmer "$p" "$HOME/stranger-rxp/$p" || true
    rm -rf "stranger/$p-rx/__pycache__"
  done
  git add stranger
  git commit -q -m "Receive round: the programmer hand-ins (stranger/<decoder>-rx/, with shims) and audit, before the seed [skip ci]$TRAILER"
  git push -q origin stranger-receive
  log "hand-ins pushed: $(git rev-parse HEAD)"
  date -u +%FT%TZ > "$D/HANDED"
fi

if [ ! -f "$D/REVIEWED" ]; then
  clean
  log "phase 4: hand-in reviewer"
  stranger/run_receive.sh reviewer "$HOME/stranger-rxr" "$MODEL" all
  stranger/continue_receive.sh "$HOME/stranger-rxr" "$MODEL" all
  python3 stranger/receive.py check reviewer all "$HOME/stranger-rxr/all" "$HOME/stranger-rxr-logs/all" > stranger/results-receive/audit-reviewer.txt 2>&1 || true
  python3 stranger/receive.py back reviewer all "$HOME/stranger-rxr/all"
  git add stranger/results-receive
  git commit -q -m "Receive round: the hand-in review (host help, audit), before the seed [skip ci]$TRAILER"
  git push -q origin stranger-receive
  log "review pushed: $(git rev-parse HEAD)"
  date -u +%s > "$D/REVIEWED"
fi

if [ ! -f "$D/JUDGED" ]; then
  LATE=""
  [ "$(cat "$D/REVIEWED")" -lt "$SEED_TIME" ] || LATE="--late"
  log "phase 5: waiting for the seed ${LATE:-(first round)}"
  if [ -z "$LATE" ]; then while [ "$(date -u +%s)" -lt $((SEED_TIME + 30)) ]; do sleep 60; done
  else while [ "$(date -u +%s)" -lt 1797076830 ]; do sleep 60; done; fi
  python3 stranger/fetch_receive_beacon.py $LATE stranger/results-receive
  python3 stranger/receive.py judge $PNAMES > stranger/results-receive/model-verdicts.txt 2>&1 || true
  cat stranger/results-receive/model-verdicts.txt
  git add stranger/beacon-receive.txt stranger/results-receive
  git commit -q -m "Receive round: the seed (stranger/beacon-receive.txt) and the model verdicts; this push starts the RTL reruns and the real sigrok-cli (receive.yaml)$TRAILER"
  git push -q origin stranger-receive
  log "judged on the model and pushed: $(git rev-parse HEAD); RTL and sigrok-cli run on GitHub (receive.yaml)"
  date -u +%FT%TZ > "$D/JUDGED"
fi
log "driver done"
