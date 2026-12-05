#!/usr/bin/env bash
# Start one fresh Claude Code agent per drawn protocol, all in parallel, each
# in its own sandbox (stranger/sandbox.py), and wait for them all.
#
#   stranger/run_agents.sh <run-dir> <model> <protocol>...
#
# <run-dir> must be outside the repository and not inside any git checkout
# (e.g. ~/stranger-run); each agent gets <run-dir>/<protocol>/ and leaves
# there transcript.jsonl (the whole session, stream-json), stderr.txt and
# times.txt. See stranger/RUNBOOK.md.
#
# The agent sees no MCP servers, no web tools and no subagents; a sandbox
# path is new to Claude Code, so it has no auto-memory, and no CLAUDE.md is
# above it. With ANTHROPIC_API_KEY set, --bare also skips plugins, hooks and
# CLAUDE.md discovery and confines file tools to the sandbox.
set -euo pipefail
[ $# -ge 3 ] || { sed -n '2,15p' "$0"; exit 2; }
RUN=$1; MODEL=$2; shift 2
REPO=$(cd "$(dirname "$0")/.." && pwd)
export PEMU_SIGROK_DIR="$REPO/build/libsigrokdecode"
RUN=$(python3 -c 'import os, sys; print(os.path.abspath(sys.argv[1]))' "$RUN")
case "$RUN/" in "$REPO"/*) echo "run dir must be outside the repo" >&2; exit 2;; esac
mkdir -p "$RUN"
if git -C "$RUN" rev-parse 2>/dev/null; then echo "run dir is inside a git checkout" >&2; exit 2; fi

BARE=()
[ -n "${ANTHROPIC_API_KEY:-}" ] && BARE=(--bare)

for p in "$@"; do
  python3 "$REPO/stranger/sandbox.py" make "$p" "$RUN/$p"
done
claude --version > "$RUN/claude-version.txt"
echo "model $MODEL" >> "$RUN/claude-version.txt"

pids=()
for p in "$@"; do
  (
    cd "$RUN/$p"
    echo "start $(date -u +%FT%TZ)" > times.txt
    set +e
    claude -p "$(cat PROMPT.txt)" ${BARE[@]+"${BARE[@]}"} --model "$MODEL" \
      --strict-mcp-config \
      --allowedTools "Read Write Edit Glob Grep Bash" \
      --disallowedTools "WebFetch WebSearch Agent Workflow RemoteTrigger CronCreate" \
      --output-format stream-json --verbose \
      > transcript.jsonl 2> stderr.txt
    echo "exit $? $(date -u +%FT%TZ)" >> times.txt
  ) &
  pids+=($!)
  echo "started $p (pid $!)"
done
for pid in "${pids[@]}"; do wait "$pid" || true; done
for p in "$@"; do echo "$p: $(tail -1 "$RUN/$p/times.txt")"; done
