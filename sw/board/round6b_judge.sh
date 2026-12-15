#!/bin/bash
# Round 6b (stranger/ROUND6B-PREREG.md): after the last group, the second judge.
#
#   sw/board/round6b_judge.sh
#
# round7_judge.sh with Round 6b's folder, branch and workflow. Rebuilds
# manifest.json from the verdict files, re-checks the judged witness folders
# here, commits stranger/round6b/board/ (every try, failures and harness
# faults included) on branch round6b, pushes it, and starts
# .github/workflows/round6b-judge.yaml (sigrok-cli 0.7.2) by creating the
# branch round6b-judge-<UTC time>. Then it waits for that job, downloads its
# judge.txt and prints the table with both judges.
set -euo pipefail
cd "$(dirname "$0")/../.."
OUT=stranger/round6b/board
[ "$(git rev-parse --abbrev-ref HEAD)" = round6b ] || { echo "not on round6b"; exit 1; }
python3 sw/board/round6b.py manifest
FOLDERS=$(python3 -c "import json,sys; m=json.load(open(sys.argv[1])); print(' '.join(sorted({sys.argv[2] + '/' + e['file'].split('/')[0] for e in m['entries']})))" "$OUT/manifest.json" "$OUT")
python3 tools/check_witness.py $FOLDERS | tail -3 || echo "(local re-check reported problems: see above; the GitHub job re-checks too)"
git add "$OUT"
git commit -q -m "Round 6b board run: every try, verdicts and manifest (stranger/round6b/board) [skip ci]"
git push -q origin round6b
B="round6b-judge-$(date -u +%Y%m%d-%H%M%S)"
git push -q origin "HEAD:refs/heads/$B"
echo "pushed $(git rev-parse --short HEAD); second judge started on branch $B"
RUN=""
for _ in $(seq 1 30); do
  sleep 10
  RUN=$(gh run list --workflow round6b-judge.yaml --branch "$B" --limit 1 --json databaseId -q '.[0].databaseId' 2>/dev/null || true)
  [ -n "$RUN" ] && break
done
[ -n "$RUN" ] || { echo "no round6b-judge run found for $B: see the Actions tab"; exit 1; }
echo "round6b-judge run $RUN"
gh run watch "$RUN" --exit-status >/dev/null || echo "run $RUN did not succeed: see the Actions tab"
mkdir -p "build/round6b-judge-$RUN"
gh run download "$RUN" -n round6b-judge -D "build/round6b-judge-$RUN"
python3 sw/board/round6b.py report --judge "build/round6b-judge-$RUN/judge.txt" --run "$RUN" \
  | tee "build/round6b-judge-$RUN/table.md"
