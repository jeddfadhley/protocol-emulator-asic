#!/usr/bin/env bash
# Human stranger round: run one fresh Claude Code session in one sandbox,
# isolated exactly as stranger/run_round5.sh's run_one (same settings, same
# tools, no network, reads only inside the sandbox, own .tmp).
#
#   stranger/human/run_session.sh <sandbox> <logdir> <model>
#
# The sandbox must hold PROMPT.txt, .tmp/ and .harness/sitecustomize.py
# (human.py make reviewer builds one). Records in <logdir>: transcript.jsonl,
# stderr.txt, times.txt, settings.json, claude-version.txt,
# sandbox-denials.ndjson. Used for the host-help reviewer and for rehearsals.
set -euo pipefail
[ $# -eq 3 ] || { sed -n '2,12p' "$0"; exit 2; }
REPO=$(cd "$(dirname "$0")/../.." && pwd)
ME=$(python3 -c 'import os, sys; print(os.path.abspath(sys.argv[1]))' "$1")
LG=$(python3 -c 'import os, sys; print(os.path.abspath(sys.argv[1]))' "$2")
MODEL=$3
case "$ME/" in "$REPO"/*) echo "sandbox must be outside the repo" >&2; exit 2;; esac
case "$LG/" in "$ME"/*) echo "logdir must be outside the sandbox" >&2; exit 2;; esac
[ -f "$ME/PROMPT.txt" ] && [ -d "$ME/.tmp" ] && [ -f "$ME/.harness/sitecustomize.py" ] \
  || { echo "sandbox needs PROMPT.txt, .tmp/ and .harness/sitecustomize.py" >&2; exit 2; }
if git -C "$ME" rev-parse 2>/dev/null; then echo "sandbox is inside a git checkout" >&2; exit 2; fi
mkdir -p "$LG" "$ME/.access"
unset PEMU_SIGROK_DIR

python3 - "$REPO" "$ME" "$LG/settings.json" <<'PY'
import json, os, site, sys
repo, me, out = sys.argv[1:]
home = os.path.expanduser("~")
parent = os.path.dirname(repo)
deny = [home, "/Users", repo, parent, "/private/tmp", "/private/var/folders", "/Volumes"]
allow = [me, os.path.realpath(me), os.path.realpath(sys.base_prefix), sys.base_prefix,
         site.getusersitepackages(), os.path.join(home, ".claude", "shell-snapshots")]
for t in (repo, parent):
    if any(os.path.realpath(a).startswith(os.path.realpath(t) + os.sep) for a in allow):
        sys.exit(f"an allowed path is inside {t}; put the sandbox elsewhere")
mine = "//" + os.path.realpath(me).lstrip("/")
json.dump({"sandbox": {"enabled": True, "allowUnsandboxedCommands": False,
                       "autoAllowBashIfSandboxed": True,
                       "network": {"allowedDomains": []},
                       "filesystem": {"denyRead": deny, "allowRead": allow}},
           "permissions": {"allow": [f"{t}({mine}/**)" for t in
                                     ("Read", "Glob", "Grep", "Write", "Edit")]}},
          open(out, "w"), indent=1)
PY
claude --version > "$LG/claude-version.txt"
echo "model $MODEL" >> "$LG/claude-version.txt"

/usr/bin/log stream --style ndjson \
  --predicate 'sender == "Sandbox" AND eventMessage CONTAINS " deny"' \
  >> "$LG/sandbox-denials.ndjson" 2>/dev/null &
LOGPID=$!
trap 'kill $LOGPID 2>/dev/null || true' EXIT

BARE=()
[ -n "${ANTHROPIC_API_KEY:-}" ] && BARE=(--bare)
(
  cd "$ME"
  echo "start $(date -u +%FT%TZ)" > "$LG/times.txt"
  for v in $(compgen -e | grep -E '^(CLAUDE|AI_AGENT)'); do unset "$v"; done
  export GIT_CONFIG_GLOBAL=/dev/null
  export TMPDIR="$ME/.tmp" TMP="$ME/.tmp" TEMP="$ME/.tmp"
  export R3_ROOT="$ME" PYTHONPATH="$ME/.harness"
  set +e
  claude -p "$(cat PROMPT.txt)" ${BARE[@]+"${BARE[@]}"} --model "$MODEL" \
    --settings "$LG/settings.json" --strict-mcp-config --disable-slash-commands \
    --tools "Read,Write,Edit,Glob,Grep,Bash" \
    --allowedTools "Bash" \
    --disallowedTools "WebFetch WebSearch Agent Workflow RemoteTrigger CronCreate" \
    --output-format stream-json --verbose \
    > "$LG/transcript.jsonl" 2> "$LG/stderr.txt"
  echo "exit $? $(date -u +%FT%TZ)" >> "$LG/times.txt"
)
tail -1 "$LG/times.txt"
