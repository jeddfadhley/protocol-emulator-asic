#!/usr/bin/env bash
# Cross-vendor receive round (XVENDOR-PREREG.md), unattended, in order.
#
#   stranger/run_xvendor.sh preflight          # GO / NO-GO, nothing else
#   stranger/run_xvendor.sh rehearsal          # off-record dress rehearsal (wiegand), in a
#                                              # scratch worktree on a local branch; never pushed
#   stranger/run_xvendor.sh A | B | all        # the round (all = A then B), on stranger-xvendor
#
# Steps, each skipped if its marker in $D exists (so a restart resumes where
# it stopped; a finished session is never redone, no output is overwritten):
#   A1 programmers (GPT in Docker)  A2 hand-in review   A3 seed + model judging
#   B1 examiners   B2 task-sheet review + seal   B3 programmers   B4 hand-in review
#   B5 seed + model judging
# `all` runs A1 A2 B1 B2 B3 B4 A3 B5: phase A's seed (at least an hour after
# its review push) is then long published when B ends. Every push of A3/B5
# starts the RTL reruns and both sigrok-cli builds on GitHub (receive.yaml).
# Before each step: the Docker daemon answers and at least 15 GB are free.
# After each step: SHA-256 of its outputs (results-xvendor-<phase>/SHA256SUMS-<step>).
# Runs under caffeinate -dimsu (re-executes itself if needed). Logs: $D/driver.log.
# Stops on any harness error; run it again to resume.
set -euo pipefail
[ $# -eq 1 ] || { sed -n '2,22p' "$0"; exit 2; }
WHAT=$1
W=$(cd "$(dirname "$0")/.." && pwd); cd "$W"
if [ "$WHAT" != preflight ] && [ -z "${XV_CAFFEINATED:-}" ]; then
  export XV_CAFFEINATED=1
  exec caffeinate -dimsu "$0" "$@"
fi
TRAILER=$(printf "\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01GLEURzYmoczv9m2cjHkL7x")
MODEL=claude-opus-5-5                   # examiners and reviewers (Claude, as the receive round)
export MAX_CONTINUES=2                  # harness faults: at most 2 resumes of the same session
EXAM_TIMEOUT=7200; REVIEW_TIMEOUT=3600  # seconds; the programmer's is in xvendor.py (3 h)
if [ "$WHAT" = rehearsal ]; then
  D=$HOME/stranger-xv-rehearsal; BRANCH=xvendor-rehearsal; PUSH=""
else
  D=$HOME/stranger-xv-driver; BRANCH=stranger-xvendor; PUSH=1
fi
mkdir -p "$D"
exec > >(tee -a "$D/driver.log") 2>&1
log() { echo "$(date -u +%FT%TZ) $*"; }
die() { log "STOP: $*"; exit 1; }

if [ "$WHAT" = preflight ]; then python3 stranger/xvendor.py preflight; exit $?; fi
[ "$(git rev-parse --abbrev-ref HEAD)" = "$BRANCH" ] || die "not on $BRANCH"

clean() { [ -z "$(git status --porcelain -- stranger sw docs src)" ] || die "uncommitted changes"; }
room() {
  python3 - <<'PY' || die "Docker or disk not ready"
import shutil, sys, os
sys.path.insert(0, "stranger")
import xvendor as X
free = shutil.disk_usage(os.path.expanduser("~")).free / 1e9
ok = X.wait_docker(20) and free >= X.MIN_FREE_GB
print(f"room: docker {'up' if X.docker_ok() else 'DOWN'}, {free:.0f} GB free")
if ok:
    X.net("up")
sys.exit(0 if ok else 1)
PY
}
done_() { [ -f "$D/$1" ]; }
mark() { date -u +%s > "$D/$1"; git rev-parse HEAD >> "$D/$1"; }
commit() { git add -A stranger; git commit -q -m "$1$TRAILER"; }
push() { if [ -n "$PUSH" ]; then git push -q origin "$BRANCH"; log "pushed $(git rev-parse HEAD)"; fi; }
sums() {  # sums <phase> <step> <path>...
  local out="stranger/results-xvendor-$1/SHA256SUMS-$2"; shift 2
  [ -f "$out" ] || python3 stranger/xvendor.py checksum "$out" "$@"
}
names() { python3 stranger/xvendor.py names "$1"; }
todo() {  # names whose sandbox does not exist yet under run dir $1
  local run=$1; shift; for p in "$@"; do [ -e "$run/$p" ] || echo "$p"; done
}

claude_sessions() {  # claude_sessions <phase> <role> <run-dir> <timeout> <decoder>...
  local ph=$1 role=$2 run=$3 to=$4; shift 4
  local new; new=$(todo "$run" "$@")
  if [ -n "$new" ]; then
    RX_ROUND=xvendor-$ph SESSION_TIMEOUT=$to stranger/run_receive.sh "$role" "$run" "$MODEL" $new
  fi
  RX_ROUND=xvendor-$ph SESSION_TIMEOUT=$to stranger/continue_receive.sh "$run" "$MODEL" "$@"
  cp "$run-logs/claude-version.txt" "stranger/results-xvendor-$ph/claude-version-$role.txt" 2>/dev/null || true
}

audit_claude() {  # audit_claude <phase> <role> <run-dir> <decoder>
  local f="stranger/results-xvendor-$1/audit-$2-$4.txt"
  [ -f "$f" ] || RX_ROUND=xvendor-$1 python3 stranger/receive.py check "$2" "$4" "$3/$4" "$3-logs/$4" > "$f" 2>&1 || true
}

programmers() {  # programmers <phase>
  local ph=$1 run=$HOME/stranger-xvp-$1 P=""
  for p in $(names "$ph"); do
    if [ -f "stranger/rx/$p/TASK.md" ]; then P="$P $p"; else log "$p: no task sheet (no valid test); no programmer"; fi
  done
  [ -n "$P" ] || return 0
  [ -f "stranger/results-xvendor-$ph/audit-proxy-programmer.txt" ] || python3 stranger/xvendor.py net down  # a fresh proxy log per phase
  room
  log "programmers ($ph):$P"
  RX_ROUND=xvendor-$ph python3 stranger/xvendor.py programmer "$ph" "$run" $P
  python3 stranger/xvendor.py net log "stranger/results-xvendor-$ph/audit-proxy-programmer.txt"  # the reviewer reads audit-*.txt
  for p in $P; do
    [ -f "stranger/results-xvendor-$ph/audit-programmer-$p.txt" ] || \
      python3 stranger/xvendor.py check "$ph" "$p" "$run" > "stranger/results-xvendor-$ph/audit-programmer-$p.txt" 2>&1 || true
    cp "$run-logs/$p/DONE" "stranger/results-xvendor-$ph/session-programmer-$p.txt"
    if [ ! -e "stranger/$p-xv" ]; then RX_ROUND=xvendor-$ph python3 stranger/receive.py back programmer "$p" "$run/$p" || true; fi
    rm -rf "stranger/$p-xv/__pycache__"
  done
  docker image inspect --format '{{.Id}} {{.RepoTags}}' chronium-xvendor-codex:0.177.3 > "stranger/results-xvendor-$ph/image.txt"
  sums "$ph" programmers $(for p in $P; do [ -d "stranger/$p-xv" ] && echo "stranger/$p-xv"; done) \
    $(ls stranger/results-xvendor-$ph/audit-programmer-*.txt)
}

review() {  # review <phase>
  local ph=$1 run=$HOME/stranger-xvr-$1
  room
  claude_sessions "$ph" reviewer "$run" "$REVIEW_TIMEOUT" all
  audit_claude "$ph" reviewer "$run" all
  [ -f "stranger/results-xvendor-$ph/review.md" ] || RX_ROUND=xvendor-$ph python3 stranger/receive.py back reviewer all "$run/all"
  sums "$ph" review "stranger/results-xvendor-$ph/review.md" "stranger/results-xvendor-$ph/audit-reviewer-all.txt"
}

judge() {  # judge <phase>
  local ph=$1 P="" pushed
  for p in $(names "$ph"); do [ -f "stranger/$p-xv/handin.py" ] && P="$P $p"; done
  pushed=$(head -1 "$D/${2}")
  if [ "$ph" != rehearsal ]; then
    log "phase $ph: seed $(python3 stranger/fetch_xvendor_beacon.py round "$pushed")"
    python3 stranger/fetch_xvendor_beacon.py fetch "$ph" "$pushed" || die "no seed"
  fi
  local r="stranger/results-xvendor-$ph"
  [ -f "$r/model-verdicts.txt" ] || RX_ROUND=xvendor-$ph python3 stranger/receive.py judge $P > "$r/model-verdicts.txt" 2>&1 || true
  cat "$r/model-verdicts.txt"
  if [ "$ph" = a ] && [ ! -f "$r/claude-same-signal.txt" ]; then   # reported, not a verdict
    RX_ROUND=xvendor-a python3 stranger/receive.py judge-other -rx "$r/claude-same-signal" $P > "$r/claude-same-signal.txt" 2>&1 || true
  fi
  if [ "$ph" = rehearsal ] && [ ! -f "$r/rtl/table.md" ]; then     # on GitHub for A and B
    local o="$D/rtl-out"               # cocotb's makefiles break on the space in this repo's path
    mkdir -p "$o" "$r/rtl"
    RX_OUT=$o/rx python3 test/stranger_rtl.py --sim verilator --out "$o" $(for p in $P; do echo "$p-xv"; done) || true
    python3 test/stranger_rtl.py --table "$o" > "$o/table.md" || true
    cp -R "$o"/. "$r/rtl/"
    cat "$r/rtl/table.md"
  fi
  sums "$ph" judge "$r"
}

phaseA() {
  if ! done_ A1; then
    clean
    python3 stranger/xvendor.py verify-seal a || die "phase A task sheets differ from the seal"
    mkdir -p stranger/results-xvendor-a
    programmers a
    commit "Cross-vendor round, phase A: the GPT programmers' hand-ins (stranger/<decoder>-xv/, with shims) and audit, before the seed [skip ci]"
    push; mark A1
  fi
  if ! done_ A2; then
    clean; log "A2: hand-in review"
    review a
    commit "Cross-vendor round, phase A: the hand-in review, before the seed [skip ci]"
    push; mark A2
  fi
}
phaseA_judge() {
  if ! done_ A3; then
    clean; log "A3: seed and model judging"
    judge a A2
    git add -A stranger stranger/beacon-xvendor-a.txt
    git commit -q -m "Cross-vendor round, phase A: the seed (beacon-xvendor-a.txt) and the model verdicts; this push starts the RTL reruns and sigrok-cli (receive.yaml)$TRAILER"
    push; mark A3
  fi
}
phaseB() {  # phaseB <phase> (b, or rehearsal)
  local ph=$1 S=${1:0:1}; S=$(echo "$S" | tr a-z A-Z); [ "$ph" = rehearsal ] && S=R
  local NAMES; NAMES=$(names "$ph")
  mkdir -p "stranger/results-xvendor-$ph"
  if ! done_ ${S}1; then
    clean; room; log "${S}1: examiners ($(echo $NAMES | wc -w))"
    claude_sessions "$ph" examiner "$HOME/stranger-xve-$ph" "$EXAM_TIMEOUT" $NAMES
    for p in $NAMES; do
      audit_claude "$ph" examiner "$HOME/stranger-xve-$ph" "$p"
      [ -e "stranger/rx/$p" ] || RX_ROUND=xvendor-$ph python3 stranger/receive.py back examiner "$p" "$HOME/stranger-xve-$ph/$p" || true
      rm -rf "stranger/rx/$p/__pycache__"
      if [ -f "stranger/rx/$p/hidden.py" ] && [ ! -f "stranger/rx/$p/selftest.txt" ]; then
        RX_ROUND=xvendor-$ph python3 stranger/receive.py selftest "$p" || true; fi
    done
    log "selftests OK: $(for p in $NAMES; do tail -1 "stranger/rx/$p/selftest.txt" 2>/dev/null; done | grep -c 'SELFTEST OK' || true) of $(echo $NAMES | wc -w)"
    RX_ROUND=xvendor-$ph python3 stranger/receive.py leakscan > /dev/null
    sums "$ph" examiners $(for p in $NAMES; do [ -d "stranger/rx/$p" ] && echo "stranger/rx/$p"; done)
    commit "Cross-vendor round, phase $ph: the examiner sessions (hidden tests, task sheets, notes, selftests, audit, leak scan) [skip ci]"
    mark ${S}1
  fi
  if ! done_ ${S}2; then
    clean; room; log "${S}2: task-sheet review and seal"
    claude_sessions "$ph" taskreview "$HOME/stranger-xvt-$ph" "$REVIEW_TIMEOUT" all
    audit_claude "$ph" taskreview "$HOME/stranger-xvt-$ph" all
    [ -f "stranger/rx/review-tasks-xvendor-$ph.md" ] || RX_ROUND=xvendor-$ph python3 stranger/receive.py back taskreview all "$HOME/stranger-xvt-$ph/all"
    [ -f "stranger/rx/SHA256SUMS-xvendor-$ph" ] || RX_ROUND=xvendor-$ph python3 stranger/receive.py seal
    commit "Cross-vendor round, phase $ph SEAL: task-sheet review and SHA-256 of every hidden test, task sheet, note and selftest (stranger/rx/SHA256SUMS-xvendor-$ph), before any programmer [skip ci]"
    push; mark ${S}2
  fi
  if ! done_ ${S}3; then
    clean
    if [ -n "$PUSH" ]; then
      git fetch -q origin "$BRANCH"
      git merge-base --is-ancestor "$(tail -1 "$D/${S}2")" "origin/$BRANCH" || die "the seal is not on origin"
    fi
    python3 stranger/xvendor.py verify-seal "$ph" || die "task sheets differ from the seal"
    programmers "$ph"
    commit "Cross-vendor round, phase $ph: the GPT programmers' hand-ins and audit, before the seed [skip ci]"
    push; mark ${S}3
  fi
  if ! done_ ${S}4; then
    clean; log "${S}4: hand-in review"
    review "$ph"
    commit "Cross-vendor round, phase $ph: the hand-in review, before the seed [skip ci]"
    push; mark ${S}4
  fi
}
phaseB_judge() {  # phaseB_judge <phase>
  local ph=$1 S=B; [ "$ph" = rehearsal ] && S=R
  if ! done_ ${S}5; then
    clean; log "${S}5: seed and model judging"
    judge "$ph" ${S}4
    git add -A stranger
    git commit -q -m "Cross-vendor round, phase $ph: the seed and the model verdicts; this push starts the RTL reruns and sigrok-cli (receive.yaml)$TRAILER"
    push; mark ${S}5
  fi
}

case "$WHAT" in
  A) phaseA; phaseA_judge ;;
  B) phaseB b; phaseB_judge b ;;
  all) phaseA; phaseB b; phaseA_judge; phaseB_judge b ;;
  rehearsal) phaseB rehearsal; phaseB_judge rehearsal ;;
  *) die "unknown: $WHAT" ;;
esac
log "done: $WHAT"
