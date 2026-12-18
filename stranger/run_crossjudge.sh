#!/usr/bin/env bash
# Cross-vendor-judged round (CROSSJUDGE-PREREG.md): the one entry point.
#
#   stranger/run_crossjudge.sh preflight [--no-api]   # GO / NO-GO (with the smoke test: 1 trivial GPT session)
#   stranger/run_crossjudge.sh smoke                  # the smoke test alone (1 trivial GPT session)
#   stranger/run_crossjudge.sh build-image            # chronium-crossjudge-codex:0.177.3 (no model call)
#   stranger/run_crossjudge.sh container-selftest [<decoder>...]   # Round 5's tests in the image; no codex
#   stranger/run_crossjudge.sh calibrate              # the control gate on Round 5's 68 tests; no model
#   stranger/run_crossjudge.sh kitreview              # 1 GPT session, read-only -> stranger/crossjudge/kit-review.md
#   stranger/run_crossjudge.sh all | X1 ... X5        # the run (crossjudge_driver.py), resumes from its markers
#   stranger/run_crossjudge.sh rehearsal              # r5pwb, off record, in its own worktree, never pushed
#   stranger/run_crossjudge.sh dryrun <decoder>...    # stub examiner/reviewers/programmers; no model call
#
# XJ_RUN (default ~/xj-run) is the run root: GO, PAUSE, driver.log, markers/,
# the sandboxes and logs. Nothing that starts a session runs without $XJ_RUN/GO.
# Pause: touch $XJ_RUN/PAUSE (running sessions finish; none is killed). Resume: rm it.
set -euo pipefail
W=$(cd "$(dirname "$0")/.." && pwd)
export XJ_RUN=${XJ_RUN:-$HOME/xj-run}
mkdir -p "$XJ_RUN"
cmd=${1:-}; [ -n "$cmd" ] || { sed -n '2,18p' "$0"; exit 2; }; shift
need_go() { [ -f "$XJ_RUN/GO" ] || { echo "no $XJ_RUN/GO: step 0 (the owner's usage check) first" >&2; exit 3; }; }
case "$cmd" in
  preflight) exec python3 "$W/stranger/crossjudge.py" preflight "$@" ;;
  smoke) need_go; exec python3 "$W/stranger/crossjudge.py" smoke ;;
  build-image)
    (cd "$W/sw" && python3 -c "from pemu import sigrok; sigrok.decoders_dir()")    # the pinned IRMP source
    exec docker build -t chronium-crossjudge-codex:0.177.3 -f "$W/stranger/xvendor/Dockerfile.crossjudge" \
      --build-context irmpsrc="$W/build/libsigrokdecode/irmp" "$W/stranger/xvendor" ;;
  container-selftest) exec python3 "$W/stranger/crossjudge.py" container-selftest "$@" ;;
  calibrate) exec python3 "$W/stranger/crossjudge/control.py" --calibrate --jobs 2 "$@" ;;
  kitreview) need_go; exec python3 "$W/stranger/crossjudge.py" review kitreview ;;
  all|X1|X2|X3|X4|X5) exec python3 "$W/stranger/crossjudge_driver.py" "$cmd" ;;
  rehearsal|dryrun)
    need_go
    # its own worktree and run root, so nothing reaches stranger/xj/ of this branch
    RW=${XJ_REHEARSAL_WT:-$HOME/xj-$cmd-wt}
    RR=${XJ_REHEARSAL_RUN:-$HOME/xj-$cmd-run}
    if [ ! -d "$RW" ]; then
      git -C "$W" worktree add -q -b "xj-$cmd-$(date -u +%Y%m%d%H%M)" "$RW" HEAD
    fi
    mkdir -p "$RR"; cp "$XJ_RUN/GO" "$RR/GO"
    if [ "$cmd" = rehearsal ]; then
      export XJ_REHEARSAL=1
    else
      [ $# -gt 0 ] || { echo "dryrun: name the decoders (Round 5 hand-ins must exist)" >&2; exit 2; }
      if [ ! -f "$RW/stranger/crossjudge.txt" ]; then
        { echo "# dry run only (never pushed)"; printf '%s\n' "$@"; } > "$RW/stranger/crossjudge.txt"
        git -C "$RW" add stranger/crossjudge.txt && git -C "$RW" commit -q -m "dry run list [skip ci]"
      fi
      export XJ_CODEX_STUB="$RW/stranger/crossjudge/stub_codex.py" XJ_PROGRAMMER_STUB=1
      if [ ! -f "$RW/stranger/CROSSJUDGE-PREREG.md" ]; then      # the reviewers' sandboxes need the file
        echo "# CROSSJUDGE-PREREG.md placeholder: dry run only, never pushed" > "$RW/stranger/CROSSJUDGE-PREREG.md"
        git -C "$RW" add stranger/CROSSJUDGE-PREREG.md && git -C "$RW" commit -q -m "dry run placeholder [skip ci]"
      fi
    fi
    export XJ_RUN="$RR" XJ_NOPUSH=1
    exec python3 "$RW/stranger/crossjudge_driver.py" all ;;
  *) sed -n '2,18p' "$0"; exit 2 ;;
esac
