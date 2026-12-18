#!/usr/bin/env bash
# Round 5: the one "Continue." allowed after an infrastructure error
# (ROUND5-PREREG.md, "One hand-in"). For each decoder whose session has no
# final result, or whose result is an error, resumes that same session in
# the same sandbox with the same settings and the single prompt "Continue.",
# once. Output: <run-dir>-logs/<decoder>/transcript-continue.jsonl and a line
# in times.txt. Decoders whose session ended normally are left alone.
#
#   stranger/continue_round5.sh <run-dir> <model> <decoder>...
#
# MAX_CONTINUES=<n> (crossjudge: 2) allows up to n, each after the one before
# also ended in an error: transcript-continue.jsonl, transcript-continue2.jsonl ...
# A session the harness stopped at its limit (times.txt "timeout") is never
# continued. Unset: one, exactly as in Round 5.
set -euo pipefail
[ $# -ge 3 ] || { sed -n '2,10p' "$0"; exit 2; }
RUN=$(python3 -c 'import os,sys;print(os.path.abspath(sys.argv[1]))' "$1"); MODEL=$2; shift 2
LOGS="$RUN-logs"
MAXC=${MAX_CONTINUES:-1}
for p in "$@"; do
 lg="$LOGS/$p"; me="$RUN/$p"
 for k in $(seq 1 "$MAXC"); do
  out="$lg/transcript-continue.jsonl"; prev="$lg/transcript.jsonl"
  if [ "$k" -gt 1 ]; then out="$lg/transcript-continue$k.jsonl"; prev="$lg/transcript-continue.jsonl"; fi
  if [ "$k" -gt 2 ]; then prev="$lg/transcript-continue$((k - 1)).jsonl"; fi
  if [ "$MAXC" -eq 1 ] && [ -f "$out" ]; then echo "$p: already continued once"; break; fi
  if [ -f "$out" ]; then echo "$p: continue $k already done"; continue; fi
  if grep -q ' timeout$' "$lg/times.txt" 2>/dev/null; then echo "$p: stopped at its time limit (no continue)"; break; fi
  state=$(python3 - "$prev" <<'PY'
import json, sys
sid, res = None, None
for l in open(sys.argv[1]):
    try: e = json.loads(l)
    except ValueError: continue
    sid = e.get("session_id") or sid
    if e.get("type") == "result": res = e
ok = res is not None and not res.get("is_error") and res.get("subtype") == "success"
print(("ok" if ok else "infra"), sid or "none")
PY
)
  read -r kind sid <<< "$state"
  if [ "$kind" = ok ] || [ "$sid" = none ]; then echo "$p: $kind (no continue)"; break; fi
  echo "$p: infrastructure error; Continue. ($k of $MAXC, session $sid)"
  (
    cd "$me"
    for v in $(compgen -e | grep -E '^(CLAUDE|AI_AGENT)'); do unset "$v"; done
    export GIT_CONFIG_GLOBAL=/dev/null TMPDIR="$me/.tmp" TMP="$me/.tmp" TEMP="$me/.tmp"
    export R3_ROOT="$me" PYTHONPATH="$me/.harness"
    echo "continue $(date -u +%FT%TZ)" >> "$lg/times.txt"
    set +e
    claude -p "Continue." --resume "$sid" --model "$MODEL" \
      --settings "$lg/settings.json" --strict-mcp-config --disable-slash-commands \
      --tools "Read,Write,Edit,Glob,Grep,Bash" --allowedTools "Bash" \
      --disallowedTools "WebFetch WebSearch Agent Workflow RemoteTrigger CronCreate" \
      --output-format stream-json --verbose \
      > "$out" 2>> "$lg/stderr.txt"
    echo "exit $? $(date -u +%FT%TZ)" >> "$lg/times.txt"
  )
 done
done
