#!/bin/bash
# Round 7b (stranger/ROUND7B-BOARD.md; Round 7 rules): after the last group, the second judge.
#
#   sw/board/round7_judge.sh
#
# Rebuilds manifest.json from the verdict files, re-checks the judged witness
# folders here (hashes and the stand-in), commits stranger/round7b/board/ (every
# try, failures and harness faults included) on round7-board, pushes it, and
# starts .github/workflows/round7-judge.yaml (sigrok-cli 0.7.2) by creating
# the branch round7-judge-<UTC time>. Then it waits for that job, downloads
# its judge.txt and prints the table with both judges.
set -euo pipefail
cd "$(dirname "$0")/../.."
OUT=stranger/round7b/board
[ "$(git rev-parse --abbrev-ref HEAD)" = round7-board ] || { echo "not on round7-board"; exit 1; }
python3 sw/board/round7.py manifest
FOLDERS=$(python3 -c "import json,sys; m=json.load(open(sys.argv[1])); print(' '.join(sorted({sys.argv[2] + '/' + e['file'].split('/')[0] for e in m['entries']})))" "$OUT/manifest.json" "$OUT")
python3 tools/check_witness.py $FOLDERS | tail -3 || echo "(local re-check reported problems: see above; the GitHub job re-checks too)"
git add "$OUT"
git commit -q -m "Round 7b board run: every try, verdicts and manifest (stranger/round7b/board) [skip ci]"
git push -q origin round7-board
B="round7-judge-$(date -u +%Y%m%d-%H%M%S)"
git push -q origin "HEAD:refs/heads/$B"
echo "pushed $(git rev-parse --short HEAD); second judge started on branch $B"
RUN=""
for _ in $(seq 1 30); do
  sleep 10
  RUN=$(gh run list --workflow round7-judge.yaml --branch "$B" --limit 1 --json databaseId -q '.[0].databaseId' 2>/dev/null || true)
  [ -n "$RUN" ] && break
done
[ -n "$RUN" ] || { echo "no round7-judge run found for $B: see the Actions tab"; exit 1; }
echo "round7-judge run $RUN"
gh run watch "$RUN" --exit-status >/dev/null || echo "run $RUN did not succeed: see the Actions tab"
mkdir -p "build/round7-judge-$RUN"
gh run download "$RUN" -n round7-judge -D "build/round7-judge-$RUN"
python3 sw/board/round7.py report --judge "build/round7-judge-$RUN/judge.txt" --run "$RUN" \
  | tee "build/round7-judge-$RUN/table.md"
