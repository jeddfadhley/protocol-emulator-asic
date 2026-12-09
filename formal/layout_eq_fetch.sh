#!/usr/bin/env bash
# Inputs for formal/layout_eq.py: the GDS and sign-off netlists of gds run
# $GDS_RUN, the PDK standard-cell and SRAM layouts at $PDK_REV, KLayout.
set -euo pipefail
[[ $GDS_RUN =~ ^[0-9]+$ ]] || { echo "GDS_RUN must be a run id"; exit 2; }
mkdir -p le
gh run view "$GDS_RUN" -R "$GITHUB_REPOSITORY" --json workflowName,headBranch,headSha,conclusion
gh run download "$GDS_RUN" -R "$GITHUB_REPOSITORY" -n tt_submission -D le/gds
gh run download "$GDS_RUN" -R "$GITHUB_REPOSITORY" -n GDS_logs -D le/logs
cat le/gds/tt_submission/commit_id.json
gds_sha=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["commit"])' le/gds/tt_submission/commit_id.json)
git cat-file -e "$gds_sha^{commit}" || git fetch -q origin "$gds_sha"
# gates_eq.sh reads this checkout's src/*.v, which must equal the layout's RTL.
git diff --quiet "$gds_sha" HEAD -- 'src/*.v' || { git diff --stat "$gds_sha" HEAD -- 'src/*.v'; echo "src/*.v differs from $gds_sha"; exit 2; }
echo "src/*.v identical to layout commit $gds_sha"
final=le/logs/runs/wokwi/final
nl=le/gds/tt_submission/tt_um_jeddfadhley_protocol_emu.v
pnl=$final/pnl/tt_um_jeddfadhley_protocol_emu.pnl.v
cmp "$nl" "$final/nl/tt_um_jeddfadhley_protocol_emu.nl.v"
cmp le/gds/tt_submission/tt_um_jeddfadhley_protocol_emu.gds "$final/gds/tt_um_jeddfadhley_protocol_emu.gds"
sha256sum le/gds/tt_submission/tt_um_jeddfadhley_protocol_emu.gds "$nl" "$pnl"
yosys -q -p "read_verilog $pnl; write_json le/pnl.json"
yosys -q -p "read_verilog $nl; write_json le/nl.json"
raw=https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/$PDK_REV
mkdir -p le/pdk
libs=""
for f in ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/gds/sg13cmos5l_stdcell.gds \
         ihp-sg13g2/libs.ref/sg13g2_sram/gds/RM_IHPSG13_1P_512x16_c2_bm_bist.gds \
         ihp-sg13g2/libs.ref/sg13g2_sram/gds/RM_IHPSG13_1P_1024x16_c2_bm_bist.gds; do
    curl -fLsS --retry 3 "$raw/$f" -o "le/pdk/$(basename "$f")"
    libs="$libs --lib le/pdk/$(basename "$f")"
done
sha256sum le/pdk/*.gds
for m in macro/*/RM_*.gds; do
    cmp -s "$m" "le/pdk/$(basename "$m")" && echo "$m equals the PDK copy" || echo "$m differs from the PDK copy (identity is by shapes, not bytes)"
done
echo "$libs" > le/libs.txt
python3 -m venv le/py
le/py/bin/pip -q install "klayout==$KLAYOUT_VERSION"
le/py/bin/python -c 'import klayout.db as db; print("KLayout", db.__version__)'
