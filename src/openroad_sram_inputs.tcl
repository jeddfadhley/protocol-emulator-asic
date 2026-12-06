# SPDX-License-Identifier: Apache-2.0
# A buf_2 just outside the macro edge at every SRAM signal input (A_ADDR, A_DIN, A_WEN, A_REN),
# so the macro side of each net is a few microns long and its slew stays under the macro's
# max_transition (0.476 ns typ, 0.595 ns slow). Tied pins (A_MEN, A_DLY, A_BM, A_BIST_*) are
# constants and left alone. Run by librelane_plugin_sram_buffers.py after
# OpenROAD.RepairDesignPostGRT; the new macro-side nets are named sram_input_<n> and src/config.json
# marks them don't-touch (RSZ_DONT_TOUCH_RX), so the later timing repair keeps the buffers.
# Adapted from github.com/MarcosAsh/protocol-emulator openroad_sram_inputs.tcl (Apache-2.0).
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
source $::env(SCRIPTS_DIR)/openroad/common/resizer.tcl

read_current_odb
set_propagated_clock [all_clocks]
source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl

set master [[ord::get_db] findMaster sg13cmos5l_buf_2]
foreach mterm [$master getMTerms] {
    if { [$mterm getSigType] == "SIGNAL" } {
        set port([$mterm getIoType]) [$mterm getName]
    }
}
set gap [expr { 2 * [$::block getDbUnitsPerMicron] }]
set total 0
set buffered 0
foreach inst [$::block getInsts] {
    if { ![string match RM_IHPSG13_* [[$inst getMaster] getName]] } {
        continue
    }
    set macro [$inst getBBox]
    foreach iterm [$inst getITerms] {
        set name [[$iterm getMTerm] getName]
        if { ![regexp {^A_(ADDR|DIN|WEN|REN)(\[|$)} $name] } {
            continue
        }
        incr total
        set net [$iterm getNet]
        if { $net == "NULL" } {
            continue
        }
        lassign [$iterm getAvgXY] found x y
        if { $y - [$macro yMin] < [$macro yMax] - $y } {
            set y [expr { [$macro yMin] - 2 * $gap }]
        } else {
            set y [expr { [$macro yMax] + $gap }]
        }
        set buffer [odb::dbInst_create $::block $master "sram_input_buf_$buffered"]
        set wire [odb::dbNet_create $::block "sram_input_$buffered"]
        $iterm disconnect
        $iterm connect $wire
        [$buffer findITerm $port(INPUT)] connect $net
        [$buffer findITerm $port(OUTPUT)] connect $wire
        $buffer setLocation $x $y
        $buffer setPlacementStatus PLACED
        incr buffered
    }
}
puts "\[INFO\] Buffered $buffered of $total SRAM signal inputs."
if { $buffered == 0 } {
    puts "\[ERROR\] Found no SRAM input to buffer."
    exit 1
}

# power pins of the new cells, by the global-connect rules the PDN step stored
if { [catch { $::block globalConnect } err] } { puts "\[WARNING\] globalConnect: $err" }

source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
source $::env(SCRIPTS_DIR)/openroad/common/grt.tcl
estimate_parasitics -global_routing
set worst 0
foreach inst [$::block getInsts] {
    if { [string match RM_IHPSG13_* [[$inst getMaster] getName]] } {
        foreach pin [get_pins [$inst getName]/A_*] {
            if { [get_property $pin direction] == "input" } {
                set s [get_property $pin slew_max]
                if { $s > $worst } { set worst $s }
            }
        }
    }
}
puts "\[INFO\] Worst SRAM input slew on the global routes after buffering: $worst ns."

write_views
