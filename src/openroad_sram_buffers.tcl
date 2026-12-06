# SPDX-License-Identifier: Apache-2.0
# PEMU v5-speed: a buffer just outside the macro edge on every SRAM signal pin: sg13cmos5l_buf_4
# driving each input (A_ADDR, A_DIN, A_WEN, A_REN), sg13cmos5l_buf_8 driven by each output (A_DOUT).
# Tied pins (A_MEN, A_DLY, A_BM, A_BIST_*) are constants and left alone. Run by
# librelane_plugin_pemu_sram.py after detailed placement, so the later repairs see them.
# Adapted from github.com/MarcosAsh/protocol-emulator openroad_sram_inputs.tcl and
# openroad_sram_outputs.tcl (Apache-2.0), via branch v5-slow.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
source $::env(SCRIPTS_DIR)/openroad/common/resizer.tcl

read_current_odb
set_propagated_clock [all_clocks]
source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl

proc ports_of {master} {
    set p [dict create]
    foreach mterm [$master getMTerms] {
        if { [$mterm getSigType] == "SIGNAL" } {
            dict set p [$mterm getIoType] [$mterm getName]
        }
    }
    return $p
}
set in_master  [[ord::get_db] findMaster sg13cmos5l_buf_4]
set out_master [[ord::get_db] findMaster sg13cmos5l_buf_8]
set in_ports  [ports_of $in_master]
set out_ports [ports_of $out_master]

set gap [expr { 2 * [$::block getDbUnitsPerMicron] }]
set n_in 0
set n_out 0
set total 0
foreach inst [$::block getInsts] {
    if { ![string match RM_IHPSG13_* [[$inst getMaster] getName]] } {
        continue
    }
    set macro [$inst getBBox]
    foreach iterm [$inst getITerms] {
        set name [[$iterm getMTerm] getName]
        set is_in  [regexp {^A_(ADDR|DIN|WEN|REN)(\[|$)} $name]
        set is_out [regexp {^A_DOUT(\[|$)} $name]
        if { !$is_in && !$is_out } {
            continue
        }
        incr total
        set net [$iterm getNet]
        if { $net == "NULL" } {
            continue
        }
        # a constant pin (tied by synthesis) needs no buffer
        if { [$net getSigType] == "POWER" || [$net getSigType] == "GROUND" } {
            continue
        }
        lassign [$iterm getAvgXY] found x y
        if { $y - [$macro yMin] < [$macro yMax] - $y } {
            set y [expr { [$macro yMin] - 2 * $gap }]
        } else {
            set y [expr { [$macro yMax] + $gap }]
        }
        if { $is_in } {
            set buffer [odb::dbInst_create $::block $in_master "sram_in_buf_$n_in"]
            set wire [odb::dbNet_create $::block "sram_in_$n_in"]
            $iterm disconnect
            $iterm connect $wire
            [$buffer findITerm [dict get $in_ports INPUT]] connect $net
            [$buffer findITerm [dict get $in_ports OUTPUT]] connect $wire
            incr n_in
        } else {
            set buffer [odb::dbInst_create $::block $out_master "sram_out_buf_$n_out"]
            set wire [odb::dbNet_create $::block "sram_out_$n_out"]
            $iterm disconnect
            $iterm connect $wire
            [$buffer findITerm [dict get $out_ports INPUT]] connect $wire
            [$buffer findITerm [dict get $out_ports OUTPUT]] connect $net
            incr n_out
        }
        $buffer setLocation $x $y
        $buffer setPlacementStatus PLACED
    }
}
puts "\[INFO\] SRAM pin buffers: $n_in inputs, $n_out outputs, of $total signal pins."
if { $n_in == 0 || $n_out == 0 } {
    puts "\[ERROR\] Found no SRAM pin to buffer."
    exit 1
}

# power pins of the new cells, by the global-connect rules the PDN step stored
if { [catch { $::block globalConnect } err] } { puts "\[WARNING\] globalConnect: $err" }

source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl

estimate_parasitics -placement
# report only: never fail the step on the report
if { [catch {
    set worst 0
    foreach inst [$::block getInsts] {
        if { [string match RM_IHPSG13_* [[$inst getMaster] getName]] } {
            foreach pin [get_pins -of_objects [get_cells [$inst getName]]] {
                if { [get_property $pin direction] == "input" } {
                    set s [get_property $pin slew_max]
                    if { $s > $worst } { set worst $s }
                }
            }
        }
    }
    puts "\[INFO\] Worst SRAM input slew on placement estimates after buffering: $worst ns."
} err] } { puts "\[WARNING\] slew report: $err" }

write_views
