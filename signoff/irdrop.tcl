# Static IR drop of the EXISTING routed layout (final ODB of gds run
# 48342849016) with OpenROAD PSM (analyze_power_grid). Read-only: the
# database is not written back.
#
# What differs from the flow's own IrDropReport step (which put ideal sources
# on every node of the Metal4 straps, at the liberty's 1.20 V, with default
# activity):
#   - supply 1.08 V (slow corner liberty, 125 C);
#   - sources only at the TOP END of each Metal4 power/ground strap (a small
#     pad there), so current must run down the strap; this is a worst-case
#     guess at how the Tiny Tapeout grid feeds the tile, not its real layout;
#   - activity from a gate-level VCD of a running workload (if VCD is set),
#     otherwise OpenSTA's default (vectorless) activity, stated in the output.
# For comparison the same is run with sources on every strap node (FULL,
# the flow's model).
#
# Environment: LIBS, ODB, SPEF, PERIOD, VDD (1.08), VCD (optional), SCOPE,
#              OUT (directory)

foreach lib $::env(LIBS) { read_liberty $lib }
read_db $::env(ODB)
read_spef $::env(SPEF)
create_clock -name clk -period $::env(PERIOD) [get_ports clk]
set_propagated_clock [get_clocks clk]

set mode vectorless
if {[info exists ::env(VCD)] && $::env(VCD) ne ""} {
    read_vcd -scope $::env(SCOPE) $::env(VCD)
    set mode "vcd:[file tail $::env(VCD)]"
}
puts "ACTIVITY $mode"
catch { report_activity_annotation }
report_power -digits 6

set vdd $::env(VDD)
set_pdnsim_net_voltage -net VPWR -voltage $vdd
set_pdnsim_net_voltage -net VGND -voltage 0

# Voltage-source files: one small source at the top end of each strap pin.
set block [ord::get_db_block]
set dbu [$block getDbUnitsPerMicron]
foreach net {VPWR VGND} v [list $vdd 0] {
    set f [open "$::env(OUT)/vsrc_top_$net.loc" w]
    set n 0
    foreach bt [$block getBTerms] {
        if {[$bt getName] ne $net} { continue }
        foreach bp [$bt getBPins] {
            foreach box [$bp getBoxes] {
                set xc [expr {([$box xMin] + [$box xMax]) / 2.0 / $dbu}]
                set yt [expr {[$box yMax] / double($dbu) - 2.0}]
                puts $f [format "%.3f,%.3f,4,%s" $xc $yt $v]
                incr n
            }
        }
    }
    close $f
    puts "VSRC $net: $n sources at strap tops"
}

foreach net {VPWR VGND} {
    puts "\n=== $net, sources at strap tops, $vdd V, $mode"
    analyze_power_grid -net $net -vsrc "$::env(OUT)/vsrc_top_$net.loc" \
        -voltage_file "$::env(OUT)/top_$net.csv" -error_file "$::env(OUT)/top_$net.err"
}
foreach net {VPWR VGND} {
    puts "\n=== $net, sources on every strap node (FULL, the flow's model), $vdd V, $mode"
    analyze_power_grid -net $net -source_type FULL -voltage_file "$::env(OUT)/full_$net.csv"
}
