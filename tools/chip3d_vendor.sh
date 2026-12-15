#!/bin/sh
# Rebuild docs/site/vendor/three-chip.min.js from pinned releases (no CDN at run time; the site serves this file).
#   sh tools/chip3d_vendor.sh            (needs node and npm; writes the bundle, its licence and its hash)
set -eu
THREE=0.187.0
ESBUILD=0.28.2
ROOT=$(cd "$(dirname "$0")/.." && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
cp "$ROOT/tools/chip3d_three_entry.mjs" "$WORK/entry.mjs"
cd "$WORK"
npm init -y >/dev/null
npm install --save-exact --no-audit --no-fund "three@$THREE" "esbuild@$ESBUILD" >/dev/null
npx esbuild entry.mjs --bundle --minify --format=iife --global-name=THREE --target=es2019 --legal-comments=none --banner:js="/* three.js $THREE, MIT licence (three-LICENSE.txt). Bundle of tools/chip3d_three_entry.mjs. */" \
  --outfile="$ROOT/docs/site/vendor/three-chip.min.js"
cp node_modules/three/LICENSE "$ROOT/docs/site/vendor/three-LICENSE.txt"
cd "$ROOT/docs/site/vendor"
{ echo "three.js $THREE (MIT, three-LICENSE.txt), bundled by esbuild $ESBUILD from tools/chip3d_three_entry.mjs"; shasum -a 256 three-chip.min.js three-LICENSE.txt; } > SHA256SUMS
cat SHA256SUMS
