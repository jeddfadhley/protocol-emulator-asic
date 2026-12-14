#!/usr/bin/env bash
# Receive round: the one "Continue." allowed after an infrastructure error
# (RECEIVE-PREREG.md, "One hand-in"); Round 5's continue_round5.sh, unchanged
# but for the names. For each decoder whose session has no
# final result, or whose result is an error, resumes that same session in
# the same sandbox with the same settings and the single prompt "Continue.",
# once. Output: <run-dir>-logs/<decoder>/transcript-continue.jsonl and a line
# in times.txt. Decoders whose session ended normally are left alone.
#
#   stranger/continue_receive.sh <run-dir> <model> <decoder>...
set -euo pipefail
[ $# -ge 3 ] || { sed -n '2,10p' "$0"; exit 2; }
RUN=$(python3 -c 'import os,sys;print(os.path.abspath(sys.argv[1]))' "$1"); MODEL=$2; shift 2
LOGS="$RUN-logs"
sfx() { if [ "$1" -gt 1 ]; then echo "$1"; fi; }
for p in "$@"; do
  lg="$LOGS/$p"; me="$RUN/$p"
  # MAX_CONTINUES (cross-vendor round: 2; default 1, as before): continue k
  # writes transcript-continue.jsonl (k=1) or transcript-continue<k>.jsonl
  # and is judged on the latest transcript.
  k=1; last="$lg/transcript.jsonl"
  while [ -f "$lg/transcript-continue$(sfx $k).jsonl" ]; do
    last="$lg/transcript-continue$(sfx $k).jsonl"; k=$((k + 1))
  done
  [ $k -gt "${MAX_CONTINUES:-1}" ] && { echo "$p: already continued $((k - 1)) times"; continue; }
  out="$lg/transcript-continue$(sfx $k).jsonl"
  state=$(python3 - "$last" "$lg/transcript.jsonl" <<'PY'
import json, sys
sid, res = None, None
for l in open(sys.argv[2]):                  # the session id: the first transcript's
    try: e = json.loads(l)
    except ValueError: continue
    sid = e.get("session_id") or sid
for l in open(sys.argv[1]):                  # the outcome: the latest transcript's
    try: e = json.loads(l)
    except ValueError: continue
    sid = e.get("session_id") or sid
    if e.get("type") == "result": res = e
ok = res is not None and not res.get("is_error") and res.get("subtype") == "success"
print(("ok" if ok else "infra"), sid or "none")
PY
)
  read -r kind sid <<< "$state"
  # a session ended by SESSION_TIMEOUT (exit 142, SIGALRM) is not an
  # infrastructure error: its folder is its result
  if [ -n "${SESSION_TIMEOUT:-}" ] && tail -1 "$lg/times.txt" | grep -q '^exit 142 '; then
    echo "$p: ended by the session time limit (no continue)"; continue; fi
  if [ "$kind" = ok ] || [ "$sid" = none ]; then echo "$p: $kind (no continue)"; continue; fi
  echo "$p: infrastructure error; Continue. ($k of ${MAX_CONTINUES:-1}, session $sid)"
  (
    cd "$me"
    for v in $(compgen -e | grep -E '^(CLAUDE|AI_AGENT)'); do unset "$v"; done
    export GIT_CONFIG_GLOBAL=/dev/null TMPDIR="$me/.tmp" TMP="$me/.tmp" TEMP="$me/.tmp"
    export R3_ROOT="$me" PYTHONPATH="$me/.harness"
    echo "continue$(sfx $k) $(date -u +%FT%TZ)" >> "$lg/times.txt"
    set +e
    ${SESSION_TIMEOUT:+perl -e 'alarm shift; exec @ARGV' "$SESSION_TIMEOUT"} \
    claude -p "Continue." --resume "$sid" --model "$MODEL" \
      --settings "$lg/settings.json" --strict-mcp-config --disable-slash-commands \
      --tools "Read,Write,Edit,Glob,Grep,Bash" --allowedTools "Bash" \
      --disallowedTools "WebFetch WebSearch Agent Workflow RemoteTrigger CronCreate" \
      --output-format stream-json --verbose \
      > "$out" 2>> "$lg/stderr.txt"
    echo "exit $? $(date -u +%FT%TZ)" >> "$lg/times.txt"
  )
done
