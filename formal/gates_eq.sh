#!/usr/bin/env bash
# Sequential equivalence of the chip against an IHP functional gate netlist.
set -euo pipefail
if [[ $# -gt 1 || ${1:-} == -h || ${1:-} == --help ]]; then
    echo "Usage: [LIBERTY=file | PDK_ROOT=dir] formal/gates_eq.sh [final/nl/chip.nl.v]"
    [[ $# -le 1 ]] && exit 0 || exit 2
fi
root=$(cd "$(dirname "$0")/.." && pwd)
lib_path=ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib
pdk_rev=e73adb4045731ddec21634146d536380057f6a26
top=tt_um_jeddfadhley_protocol_emu
out=${GATES_EQ_BUILD:-"$root/formal/build"}
mkdir -p "$out"
work=$(mktemp -d "$(cd "$out" && pwd)/gates-eq.XXXXXXXX")
echo "Evidence: $work"
mkdir -m 700 "$work/tmp"
export TMPDIR="$work/tmp"
# Resolve caller-relative filenames before entering the private working directory.
if [[ $# == 1 ]]; then
    [[ -s $1 ]] || { echo "Missing netlist: $1" >&2; exit 2; }
    ln -s "$(cd "$(dirname "$1")" && pwd)/$(basename "$1")" "$work/mapped.v"
fi
if [[ -n ${LIBERTY:-} || -n ${PDK_ROOT:-} ]]; then
    lib=${LIBERTY:-"${PDK_ROOT:-}/$lib_path"}
    [[ -s $lib ]] || { echo "Missing Liberty file: $lib" >&2; exit 2; }
    ln -s "$(cd "$(dirname "$lib")" && pwd)/$(basename "$lib")" "$work/cells.lib"
else
    curl -fLsS --retry 3 "https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/$pdk_rev/$lib_path" -o "$work/cells.lib"
fi
cd "$work"
ln -s "$root/src" src
ln -s "$root/formal/gates_eq_rtag.v" rtag.v
fingerprint() {
    python3 - "$1" <<'PY'
import hashlib, sys
with open(sys.argv[1], "rb") as f:
    print(hashlib.sha256(f.read()).hexdigest())
PY
}
# The pipeline records the transcript and propagates the proof's exit status.
{
start=$(python3 -c 'import time; print(time.monotonic_ns())')
finish() {
    local rc=$?
    python3 - "$start" "$rc" <<'PYTIME'
import sys, time
print(f"Exit {sys.argv[2]}, wall time {(time.monotonic_ns()-int(sys.argv[1]))/1e9:.3f} s")
PYTIME
}
trap finish EXIT
echo "RTL $(git -C "$root" rev-parse HEAD)"
yosys -V
echo "IHP $pdk_rev, $lib_path"
hash=$(fingerprint cells.lib)
echo "Liberty SHA256 $hash"
[[ $hash == 34163f3e7de9f854afac57332ba06f1739b78e7ac35660a8a5ddd39c570124ad ]] || { echo 'Unexpected Liberty contents'; exit 2; }
if [[ $# == 0 ]]; then
    cat > synth.ys <<EOF
read_verilog -DSYNTHESIS src/*.v
synth -top $top -flatten -noabc -booth -arith_tree
dfflibmap -liberty cells.lib
abc -liberty cells.lib
clean
write_verilog -noattr -noexpr mapped.v
EOF
    yosys -ql synth.log synth.ys
fi
echo "Netlist SHA256 $(fingerprint mapped.v)"
cat > gold.ys <<EOF
read_verilog -DSYNTHESIS src/*.v
hierarchy -check -top $top
proc
flatten -noscopeinfo
# Keep RTL state encoding. Lower arithmetic to bit logic for the SAT solver.
opt -nodffe -nosdff
opt
wreduce
booth
memory
opt -full
techmap
opt -full
dffunmap
opt -fast -nodffe -nosdff
EOF
cat > gate.ys <<EOF
read_liberty -ignore_miss_func cells.lib
read_verilog -lib src/RM_*.v
read_verilog mapped.v
hierarchy -check -top $top
cd $top
select -assert-any t:sg13cmos5l_*
select -assert-none c:* t:sg13cmos5l_* %d t:RM_IHPSG13_* %d
stat
cd ..
flatten -noscopeinfo
opt -full -nodffe -nosdff
EOF
for side in gold gate; do
    cat >> "$side.ys" <<EOF
select -assert-count 3 t:RM_IHPSG13_1P_512x16_c2_bm_bist
select -assert-count 1 t:RM_IHPSG13_1P_1024x16_c2_bm_bist
expose -evert t:RM_IHPSG13_*
opt_clean
check -assert
write_json $side.json
EOF
    yosys -e 'Resizing cell port' -ql "$side.log" "$side.ys"
done
python3 "$root/formal/gates_eq_state.py"
yosys -w 'Treating undriven bit miter.*in_|Treating a total of .* like .anyseq' -ql miter.log "$root/formal/gates_eq_miter.ys"
yosys-abc -c '&r step.aig; &cec -m -v -T 300' > proof.log
tail -n 6 proof.log
if grep -Eq '^Networks are equivalent([. ]|$)' proof.log; then
    echo PASS
    exit 0
elif grep -q '^Networks are NOT EQUIVALENT' proof.log; then
    yosys -ql witness.log -p 'read_aiger -module_name miter checks.aig; sat -set trigger 1 -show-outputs -show-inputs -dump_json witness.json'
    python3 "$root/formal/gates_eq_state.py" --witness
    exit 1
else
    echo "INCONCLUSIVE: see $work/proof.log"
    exit 2
fi
} 2>&1 | tee run.log
