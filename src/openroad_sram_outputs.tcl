# SPDX-License-Identifier: Apache-2.0
# A buf_2 just outside the macro edge at every SRAM data output (A_DOUT), so the macro drives
# one buffer input over a few microns and stays under its 0.064 pF max_capacitance (routed
# layouts had up to 0.109 pF). Run by librelane_plugin_sram_buffers.py after
# Project.BufferSramInputs; the macro-side nets are named sram_output_<n> and src/config.json
# marks them don't-touch (RSZ_DONT_TOUCH_RX). The later timing repair may still size the buffer.
# Adapted from github.com/MarcosAsh/protocol-emulator openroad_sram_outputs.tcl (Apache-2.0).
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
        if { ![regexp {^A_DOUT(\[|$)} $name] } {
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
        set buffer [odb::dbInst_create $::block $master "sram_output_buf_$buffered"]
        set wire [odb::dbNet_create $::block "sram_output_$buffered"]
        $iterm disconnect
        $iterm connect $wire
        [$buffer findITerm $port(INPUT)] connect $wire
        [$buffer findITerm $port(OUTPUT)] connect $net
        $buffer setLocation $x $y
        $buffer setPlacementStatus PLACED
        incr buffered
    }
}
puts "\[INFO\] Buffered $buffered of $total SRAM data outputs."
if { $buffered == 0 } {
    puts "\[ERROR\] Found no SRAM output to buffer."
    exit 1
}

# power pins of the new cells, by the global-connect rules the PDN step stored
if { [catch { $::block globalConnect } err] } { puts "\[WARNING\] globalConnect: $err" }

source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
source $::env(SCRIPTS_DIR)/openroad/common/grt.tcl

write_views
