#!/usr/bin/env bash
# setup_kit.sh: build the volunteer's kits for the human stranger round.
#
#   ./setup_kit.sh --setup-only        [--out DIR] [--repo PATH]
#   ./setup_kit.sh <decoder>           [--out DIR] [--repo PATH] [--rehearsal]
#
# --setup-only  the setup kit, sent a day or more before the session: the
#               assembler and model, blink.pasm, selfcheck.py and README.md.
#               No manual, no task sheet, nothing about any protocol.
# <decoder>     the session kit for the protocol the beacon drew:
#               caliper, i2s, pjdl, st7735 or xy2-100
# --out DIR     where to put the kit folder, its zip and its record (default ./out)
# --repo PATH   a local clone of the public repository holding the pinned
#               commit (default: fetch that one commit from GitHub)
# --rehearsal   allow any decoder with a Round 5 task sheet, for a dry run;
#               the kit is marked REHEARSAL and is never the counted kit
#
# The session kit holds exactly what a Round 5 AI programmer got, from the
# same commit, byte for byte, plus three setup files with no protocol content:
#   TASK.md                         the drawn protocol's Round 5 task sheet
#   docs/isa.md, docs/programming.md                         the manual
#   sw/pemu/{__init__,asm,bench,host,hostapi,model}.py  assembler, model, bench
#   sw/pemu/periph.py               reduced to resolve() and bit(), as in Round 5
#   stranger/kit/{r5common,run_handin}.py                     the runner
#   stranger/<decoder>/             the empty work folder: the hand-in
#   README.md                       = VOLUNTEER-README.md          (added)
#   blink.pasm, selfcheck.py        setup check, toggles one pin   (added)
# It never holds a decoder, a hidden test, judge.py, sigrok, an example
# program, or any earlier attempt. The script checks the file list exactly,
# runs the setup check (and, for a session kit, the runner with a dummy
# hand-in) inside a throwaway copy, zips the kit and writes a record with
# every file's SHA-256.
#
# Needs macOS or Linux with git, python3 (3.10 or newer), zip and shasum.
set -euo pipefail

PIN=dfb53c2291ca455577b1f0b71e35ed12ce8212d3   # commit of every Round 5 programmer sandbox
URL=https://github.com/jeddfadhley/protocol-emulator-asic.git
SHORTLIST="caliper i2s pjdl st7735 xy2-100"
PEMU="__init__.py asm.py bench.py host.py hostapi.py model.py"
HERE=$(cd "$(dirname "$0")" && pwd)

die() { echo "setup_kit: $*" >&2; exit 1; }

DEC="" OUT="$PWD/out" REPO="" REHEARSAL=0 SETUP=0
while [ $# -gt 0 ]; do
  case "$1" in
    --out) OUT=$2; shift 2 ;;
    --repo) REPO=$2; shift 2 ;;
    --rehearsal) REHEARSAL=1; shift ;;
    --setup-only) SETUP=1; shift ;;
    -h|--help) sed -n '2,34p' "$0"; exit 0 ;;
    -*) die "unknown option $1" ;;
    *) [ -z "$DEC" ] || die "one decoder only"; DEC=$1; shift ;;
  esac
done
if [ $SETUP = 1 ]; then
  [ -z "$DEC" ] || die "--setup-only takes no decoder"
else
  [ -n "$DEC" ] || die "name the drawn decoder (one of: $SHORTLIST), or use --setup-only"
  case " $SHORTLIST " in
    *" $DEC "*) ;;
    *) [ $REHEARSAL = 1 ] || die "$DEC is not on the shortlist ($SHORTLIST); use --rehearsal for a dry run" ;;
  esac
fi
for t in git python3 zip shasum; do command -v $t >/dev/null || die "needs $t"; done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || die "needs python3 3.10 or newer"
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
for f in "$HERE/VOLUNTEER-README.md" "$HERE/kitfiles/blink.pasm" "$HERE/kitfiles/selfcheck.py"; do
  [ -f "$f" ] || die "missing $f (keep this script next to VOLUNTEER-README.md and kitfiles/)"
done

TMP=$(mktemp -d "${TMPDIR:-/tmp}/humankit.XXXXXX")
trap 'chmod -R u+w "$TMP" 2>/dev/null; rm -rf "$TMP"' EXIT

# 1. The pinned commit, from a local clone or from GitHub (public, read-only).
if [ -n "$REPO" ]; then
  SRC=$REPO
else
  SRC=$TMP/src
  git init -q "$SRC"
  git -C "$SRC" fetch -q --depth 1 "$URL" "$PIN" || die "could not fetch $PIN from $URL"
fi
git -C "$SRC" cat-file -e "$PIN^{commit}" 2>/dev/null \
  || die "commit $PIN not in $SRC (run 'git fetch origin stranger-round5' there)"
PATHS="sw/pemu/periph.py"
for f in $PEMU; do PATHS="$PATHS sw/pemu/$f"; done
if [ $SETUP = 0 ]; then
  git -C "$SRC" cat-file -e "$PIN:stranger/r5/$DEC/TASK.md" 2>/dev/null \
    || die "no Round 5 task sheet for $DEC at $PIN"
  PATHS="$PATHS docs/isa.md docs/programming.md stranger/round5/r5common.py"
  PATHS="$PATHS stranger/round5/run_handin.py stranger/r5/$DEC/TASK.md"
fi
X=$TMP/x; mkdir -p "$X"
# shellcheck disable=SC2086
git -C "$SRC" archive "$PIN" -- $PATHS | tar -x -C "$X"

# 2. The kit folder.
if [ $SETUP = 1 ]; then NAME=chronium-setup-check; else NAME=chronium-kit-$DEC; fi
[ $REHEARSAL = 1 ] && NAME=$NAME-REHEARSAL
KIT=$OUT/$NAME
if [ -e "$KIT" ]; then chmod -R u+w "$KIT"; rm -rf "$KIT"; fi
rm -f "$OUT/$NAME.zip"
mkdir -p "$KIT/sw/pemu"
for f in $PEMU; do cp "$X/sw/pemu/$f" "$KIT/sw/pemu/"; done
# periph.py reduced exactly as round5.py's periph_reduced() does it
python3 - "$X/sw/pemu/periph.py" "$KIT/sw/pemu/periph.py" <<'PY'
import ast, sys
src = open(sys.argv[1]).read()
tree = ast.parse(src)
keep = [ast.get_source_segment(src, n) for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name in ("resolve", "bit")]
assert len(keep) == 2, "periph.py no longer has resolve() and bit()"
open(sys.argv[2], "w").write(
    '"""Pin resolution (sw/pemu/periph.py, reduced for Round 5: only resolve()\n'
    'and bit(); the device models are left out)."""\n\n\n' + "\n\n\n".join(keep) + "\n")
PY
cp "$HERE/VOLUNTEER-README.md" "$KIT/README.md"
cp "$HERE/kitfiles/blink.pasm" "$HERE/kitfiles/selfcheck.py" "$KIT/"
if [ $SETUP = 0 ]; then
  mkdir -p "$KIT/docs" "$KIT/stranger/kit" "$KIT/stranger/$DEC"
  cp "$X/stranger/r5/$DEC/TASK.md" "$KIT/TASK.md"
  cp "$X/docs/isa.md" "$X/docs/programming.md" "$KIT/docs/"
  cp "$X/stranger/round5/r5common.py" "$X/stranger/round5/run_handin.py" "$KIT/stranger/kit/"
fi
[ $REHEARSAL = 1 ] && printf '\n> REHEARSAL KIT. Not for the counted session.\n' >> "$KIT/README.md"

# 3. Exactly the allowed files, nothing else.
EXPECT=$(
  { echo README.md; echo blink.pasm; echo selfcheck.py; echo sw/pemu/periph.py
    for f in $PEMU; do echo "sw/pemu/$f"; done
    if [ $SETUP = 0 ]; then
      echo TASK.md; echo docs/isa.md; echo docs/programming.md
      echo stranger/kit/r5common.py; echo stranger/kit/run_handin.py
    fi; } | sort)
GOT=$(cd "$KIT" && find . -type f | sed 's|^\./||' | sort)
if [ "$EXPECT" != "$GOT" ]; then
  diff <(echo "$EXPECT") <(echo "$GOT") >&2 || true
  die "kit file list differs from the allowed list"
fi
if [ $SETUP = 0 ] && [ -n "$(ls -A "$KIT/stranger/$DEC")" ]; then die "work folder not empty"; fi

# 4. Checks in a throwaway copy: the setup check; for a session kit also the
#    runner, with a dummy hand-in that loads blink.pasm and sends nothing.
T=$TMP/check; cp -R "$KIT" "$T"
( cd "$T" && PYTHONDONTWRITEBYTECODE=1 python3 -I selfcheck.py ) | tee "$TMP/selfcheck.txt"
grep -q '^SELFCHECK OK$' "$TMP/selfcheck.txt" || die "selfcheck failed"
echo "(no runner in the setup kit)" > "$TMP/runner.txt"
if [ $SETUP = 0 ]; then
  cat > "$T/stranger/$DEC/handin.py" <<'PY'
import os
from pemu import assemble_file, EngineConfig
HERE = os.path.dirname(os.path.abspath(__file__))
async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "..", "..", "blink.pasm"))
    await bench.setup(0, prog, 0, EngineConfig(clkdiv=0, set_base=8, set_count=1))
    await bench.start(1)
async def send(bench, msg):
    await bench.run(100)
PY
  echo '[{"msg": 0, "bits": 8}, {"msg": 1, "bits": 8}]' > "$T/msgs.json"
  ( cd "$T" && PYTHONDONTWRITEBYTECODE=1 python3 -I stranger/kit/run_handin.py "$DEC" msgs.json --trace "$T/t.txt" ) \
    | tee "$TMP/runner.txt"
  grep -q '^host rule: OK$' "$TMP/runner.txt" || die "runner check failed"
  [ "$(wc -l < "$T/t.txt")" -gt 10 ] || die "runner trace has too few pin changes"
fi

# 5. Read-only reference files, the zip, and a record for the organiser.
find "$KIT" -type f -exec chmod a-w {} +
( cd "$OUT" && zip -qr "$NAME.zip" "$NAME" )
REC=$OUT/$NAME.record.txt
{
  echo "kit: $NAME"
  echo "decoder: ${DEC:-none (setup kit)}"
  echo "pinned commit: $PIN"
  echo "built: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "python used for the check: $(python3 --version 2>&1)"
  echo "selfcheck: $(tail -1 "$TMP/selfcheck.txt")"
  echo "runner: $(tail -1 "$TMP/runner.txt")"
  echo "zip sha256: $(shasum -a 256 "$OUT/$NAME.zip" | cut -d' ' -f1)"
  echo "files (sha256):"
  ( cd "$KIT" && find . -type f | sed 's|^\./||' | sort | while read -r f; do
      echo "  $(shasum -a 256 "$f" | cut -d' ' -f1)  $f"; done )
} > "$REC"
echo
echo "KIT OK: $OUT/$NAME.zip"
echo "record: $REC"
