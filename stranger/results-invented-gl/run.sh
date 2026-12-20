#!/bin/bash
# Starts or resumes the counted run (finished runs are never rerun). Needs the seal commit checked out in $W;
# after a reboot: git clone -b inv-gatelevel https://github.com/jeddfadhley/pemu-builds.git, then set W to that clone.
W=${W:-/private/tmp/claude-504/s/351803574267/scratchpad/wt-gl}
O="/Users/jedd/IdeaProjects/tiny tapeout/private/inv-gatelevel-results"
L=$(dirname "$W")/invgl-results; ln -sfn "$O" "$L"
cd "$W" || exit 1
echo "driver pid $$ started $(date -u +%FT%TZ)"
exec caffeinate -is nice -n 10 python3 -u test/wire_gl.py --in "$L/in" --prereg stranger/INVENTED-GATELEVEL-PREREG.md \
  --out "$L" --build "$(dirname "$W")/invgl-build" --min-free-gb 8 -j 3 --all
