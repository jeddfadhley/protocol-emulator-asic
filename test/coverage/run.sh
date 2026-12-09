#!/usr/bin/env bash
# Full CI suites. The seeded startup checks need fresh simulator processes.
set -eu
cd "$(dirname "$0")/.."
export TMPDIR
TMPDIR=$(mktemp -d "${TMPDIR:-/tmp}/pemu-cover.XXXXXXXX")
echo "Coverage databases, logs and xUnit results go in $TMPDIR"
export COMPILE_ARGS='--coverage-line --coverage-toggle'
export COCOTB_RANDOM_SEED=1 VGA_FRAME='' PEMU_MEMINIT=zero
run() {
    local top=$1 name=$2 plusargs=$3
    shift 3
    make SIM=verilator TB="$top" COSIM_SEED0=1 COSIM_SEEDS=150 COSIM_CYCLES=3000 \
        SIM_BUILD="$TMPDIR/build-$top" COCOTB_RESULTS_FILE="$TMPDIR/$name.xml" \
        COCOTB_PLUSARGS="+verilator+coverage+file+$TMPDIR/$name.dat $plusargs" "$@" \
        > "$TMPDIR/$name.log" 2>&1 || { tail -50 "$TMPDIR/$name.log"; exit 1; }
    test -s "$TMPDIR/$name.dat"
    tail -6 "$TMPDIR/$name.log"
}
run core core ''
run chip chip ''
# These seeds reduce the instance-name hash to zero for u_imem0 and u_pram,
# respectively. The third leaves the last packet SRAM xorshift state all ones.
if [[ -f test_sram_powerup.py ]]; then
    for seed in -1782681270 2112928764 1153372850; do
        run core "sram-$seed" "+pemu_meminit=$seed" COCOTB_TEST_MODULES=test_sram_powerup COCOTB_TEST_FILTER=test_seeded_sram_powerup
    done
    run core sram-x +pemu_meminit_x COCOTB_TEST_MODULES=test_sram_powerup COCOTB_TEST_FILTER=test_unknown_sram_powerup
fi
python3 coverage/points.py "$TMPDIR"/*.dat
