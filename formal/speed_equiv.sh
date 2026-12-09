#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Compare the chip pads at both clock edges. Keep the actual pin registers,
# A7 pad controls, PINMAP, PINCFG and the new mask flops in the miter.
# At every other original register, give the copies a common arbitrary Q
# and compare D and CLK.
# Their edge polarities must also match. Proving these comparisons for every
# Q proves equality when the register feedback connections are restored.
set -eu
cd "$(dirname "$0")/.."
build=formal/build/speed-equiv
mkdir -p "$build/gold"
top=tt_um_jeddfadhley_protocol_emu
files="project pe_core pe_engine pe_spi pe_fifo pe_dma pe_mac pe_line pe_sram
       RM_IHPSG13_1P_512x16_c2_bm_bist RM_IHPSG13_1P_1024x16_c2_bm_bist"
# v5-final intentionally changed the Manchester receiver after the speed
# restructure. Select the common shipping receiver to isolate that restructure.
for f in $files; do
    if [ "$f" = pe_line ] && [ "${SPEED_COMMON_LINE:-0}" = 1 ]; then
        cp "src/$f.v" "$build/gold/$f.v"
        continue
    fi
    git show "origin/v5-fixes:src/$f.v" > "$build/gold/$f.v"
done

cat > "$build/clock.v" <<VERILOG
module speed_clock_top(input [7:0] ui_in, uio_in, input ena, rst_n,
                       output [7:0] uo_out, uio_out, uio_oe, output reg clk = 0);
  always @(\$global_clock) clk <= !clk;
  $top chip(.clk(clk), .rst_n(rst_n), .ena(ena), .ui_in(ui_in), .uio_in(uio_in),
            .uo_out(uo_out), .uio_out(uio_out), .uio_oe(uio_oe));
endmodule
VERILOG

for copy in gold gate; do
    dir=src
    retained=21
    if [ "$copy" = gold ]; then
        dir=$build/gold
        retained=12
    fi
    sources=
    for f in $files; do sources="$sources $dir/$f.v"; done
    cat > "$build/$copy.ys" <<YOSYS
read_verilog $sources
read_verilog -formal $build/clock.v
hierarchy -check -top speed_clock_top
proc
flatten
memory_map
opt_clean
cd speed_clock_top
rename -wire -suffix .fall t:\$dff r:CLK_POLARITY=1'0 %i
rename -wire -suffix .rise t:\$dff r:CLK_POLARITY=1'1 %i
rename -wire -suffix .rise t:\$dff r:CLK_POLARITY=1 %i
select -assert-count 1 c:chip.u_core.pin_neg.fall
select -assert-count 1 c:chip.u_spi.sck_s.fall
select -assert-count 2 c:*.fall
select -assert-none t:\$dff c:*.fall c:*.rise %u %d
select -set pins c:chip.u_core.pin_neg.fall c:chip.u_core.pin_out.rise c:chip.u_core.pin_oe.rise c:chip.u_core.pin_late.rise c:chip.u_core.pad_if_low.rise c:chip.u_core.pad_if_high.rise
select -set retained @pins c:*.pinmap.rise c:*.pincfg.rise c:*.mov_mask.rise c:*.set_mask.rise c:*.side_mask.rise
select -assert-count $retained @retained
# The read words of the four SRAM macros may vary arbitrarily. Check every
# input of each macro so identical physical memories always see the same
# commands, including host writes, and may start with any shared contents.
select -assert-count 4 t:RM_*
expose -evert t:RM_* t:\$dff @retained %d
expose w:chip.u_core.pin_neg w:chip.u_core.pin_out w:chip.u_core.pin_oe w:chip.u_core.pin_late w:chip.u_core.pad_if_low w:chip.u_core.pad_if_high w:*.pinmap w:*.pincfg
cd ..
rename speed_clock_top $copy
opt_clean
write_rtlil $build/$copy.il
YOSYS
    yosys -ql "$build/$copy.log" -s "$build/$copy.ys"
done
# Apply reset across the first rising edge. Match the original state before
# that edge, including the unreset falling-edge register. Leave the new mask
# flops unconstrained. After reset, every primary input is free on each half
# clock. Induction uses none of these initial assumptions.
{
    echo initial
    echo 'assume (not [in_rst_n])'
    for reg in pin_neg pin_out pin_oe pin_late pad_if_low pad_if_high; do
        echo "assume [cmp_chip.u_core.$reg]"
    done
    for e in 0 1 2; do
        for reg in pinmap pincfg; do
            echo "assume [cmp_chip.u_core.u_e$e.$reg]"
        done
    done
} > "$build/reset.smtc"
cat > "$build/prove.ys" <<YOSYS
read_rtlil $build/gold.il
read_rtlil -overwrite $build/gate.il
miter -equiv -make_outcmp -make_assert -flatten gold gate chip_miter
prep -top chip_miter -flatten
opt -full
clk2fflogic
opt_clean
write_smt2 $build/chip.smt2
YOSYS
if [ "${SPEED_RELATION:-0}" = 1 ]; then
    # The original trigger stays in chip.smt2. The second model checks only
    # the invariant, independently of the chip-level output equality goal.
    echo "chformal -assert -remove; write_smt2 -wires $build/relation.smt2" >> "$build/prove.ys"
fi
yosys -ql "$build/prove.log" -s "$build/prove.ys"
if [ "${SPEED_RELATION:-0}" = 1 ]; then
    python3 formal/deep/speed_relation.py "$build"
    yosys-smtbmc -s yices -t 1 --smtc "$build/reset.smtc" --presat --noprogress "$build/chip.smt2"
    yosys-smtbmc -s yices -t 4 --smtc "$build/relation.base.smtc" --presat --noprogress "$build/relation.smt2"
    yosys-smtbmc -s yices -i -t 12 --smtc "$build/relation.ind.smtc" --presat --noprogress "$build/relation.smt2"
    # Discharge all original comparison outputs at an arbitrary state
    # satisfying the invariant. No initial-state constraints apply here.
    yosys-smtbmc -s yices --noinit -t 1 --smtc "$build/relation.outputs.smtc" --presat --noprogress "$build/chip.smt2"
    exit 0
fi
for mode in bmc induction; do
    flags=
    if [ "$mode" = induction ]; then flags=-i; fi
    echo "== top equivalence, $mode at depth ${DEPTH:-5} half clocks"
    yosys-smtbmc -s yices $flags --smtc "$build/reset.smtc" --presat --noprogress -t "${DEPTH:-5}" "$build/chip.smt2"
done
