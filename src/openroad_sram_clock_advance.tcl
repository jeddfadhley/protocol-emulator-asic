# SPDX-License-Identifier: Apache-2.0
# PEMU v5-clock (7 Dec 2026): useful clock skew after CTS. Run by librelane_plugin_pemu_sram.py
# (Project.SramClockAdvance = this script, then detailed placement to legalize the new buffers).
#
# Ported from github.com/josusanmartin/wirelingo flow/sram_clock_advance.tcl (Apache-2.0,
# namespaces protoemu_sram_clk and protoemu_late_clk). Changes: the buffers are made with odb
# (as src/openroad_sram_buffers.tcl does) instead of OpenROAD's insert_buffer, so the step does
# not depend on that command's options in the OpenROAD build LibreLane 3.1.0.dev8 ships; the late
# registers are chosen by a regular expression on the Q net (v5's pin_out[n] / pin_oe[n]).
#
# 1. SRAM clock advance. CTS gives the four macros their own clock net and balances it to the
#    register tree with a chain of delay buffers (v5 sign-off run 47713031585, slow corner:
#    port 0.18 ns -> delaybuf_0..3 -> clkbuf_0_clk -> clkbuf_1_*: A_CLK at 1.29 ns, registers at
#    about 1.22 ns). Each macro's A_CLK is moved to a new buffer on the net right after the first
#    buffer from the port, so the SRAMs launch their reads earlier. Paths into the macro lose the
#    same amount of setup slack (worst register -> SRAM at slow: +8.3 ns in the sign-off run) and
#    gain hold slack; the SRAM -> same SRAM address loop starts and ends on the same clock and is
#    unchanged. CTS buffers left with no load are removed.
# 2. Late clock on chosen capture registers: registers whose Q net matches PEMU_LATE_CLOCK_REGEX
#    get PEMU_LATE_CLOCK_STAGES more buffers in front of their CLK pin (per CTS leaf net), so they
#    capture later. Hold into them shrinks by the same amount and is left to the post-CTS hold
#    repair; paths out of them (to the pads, to pin_neg on the falling edge, loopback) lose it.
#
# Neither changes the netlist's function: every flop and macro still sees one clock edge per
# cycle, only the arrival time of that edge at a few sinks moves by a fixed, data-independent
# amount. STA at all three corners checks setup and hold as before.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_current_odb
source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl
set_propagated_clock [all_clocks]

namespace eval pemu_clk {
    variable buffer_cell sg13cmos5l_buf_8
    variable n_new 0

    proc out_driver {net} {
        foreach it [$net getITerms] {
            if {[$it getIoType] eq "OUTPUT"} { return $it }
        }
        return ""
    }

    proc sink_count {net} {
        set n [llength [$net getBTerms]]
        foreach it [$net getITerms] {
            if {[$it getIoType] ne "OUTPUT"} { incr n }
        }
        return $n
    }

    proc is_buffer {inst} {
        return [regexp {^sg13cmos5l_buf_[0-9]+$} [[$inst getMaster] getName]]
    }

    # The net driven by the first buffer after the clock port, above this sink.
    proc root_net {iterm} {
        set net [$iterm getNet]
        set chain {}
        while {1} {
            set drv [out_driver $net]
            if {$drv eq ""} { break }
            set inst [$drv getInst]
            if {![is_buffer $inst]} {
                error "unexpected cell [$inst getName] in the clock path of [[$iterm getInst] getName]"
            }
            lappend chain $net
            set net [[$inst findITerm A] getNet]
        }
        if {[llength [$net getBTerms]] != 1} { error "clock path does not start at a port" }
        return [lindex $chain end]
    }

    # A new buffer: input on $from, output on a new net that takes over the iterms in $loads.
    proc add_buffer {prefix from loads x y ndr} {
        variable buffer_cell
        variable n_new
        set block [ord::get_db_block]
        set master [[ord::get_db] findMaster $buffer_cell]
        set name "${prefix}$n_new"
        set buf [odb::dbInst_create $block $master $name]
        set net [odb::dbNet_create $block "clknet_${name}"]
        $net setSigType CLOCK
        if {$ndr ne "NULL"} { $net setNonDefaultRule $ndr }
        foreach it $loads {
            $it disconnect
            $it connect $net
        }
        [$buf findITerm A] connect $from
        [$buf findITerm X] connect $net
        $buf setLocation [expr {round($x)}] [expr {round($y)}]
        $buf setPlacementStatus PLACED
        incr n_new
        return $buf
    }

    proc remove_dangling {net} {
        while {[sink_count $net] == 0} {
            set drv [out_driver $net]
            if {$drv eq ""} { break }
            set b [$drv getInst]
            set up [[$b findITerm A] getNet]
            puts "SRAM_CLOCK_ADVANCE removed [$b getName]"
            odb::dbInst_destroy $b
            odb::dbNet_destroy $net
            set net $up
        }
    }

    # toward: where the buffer goes, as a fraction of the way from the tap's driver to A_CLK.
    proc advance_srams {toward} {
        set block [ord::get_db_block]
        set count 0
        foreach inst [$block getInsts] {
            if {![string match RM_IHPSG13_* [[$inst getMaster] getName]]} { continue }
            set clk [$inst findITerm A_CLK]
            set old [$clk getNet]
            if {$old eq "NULL"} { error "[$inst getName]/A_CLK is unconnected after CTS" }
            set tap [root_net $clk]
            if {$tap eq $old} { continue }
            set ndr [$old getNonDefaultRule]
            lassign [[[out_driver $tap] getInst] getLocation] px py
            lassign [$clk getAvgXY] found qx qy
            set bx [expr {$px + $toward * ($qx - $px)}]
            set by [expr {$py + $toward * ($qy - $py)}]
            set buf [add_buffer clkbuf_sram_adv_ $tap [list $clk] $bx $by $ndr]
            puts "SRAM_CLOCK_ADVANCE [$inst getName]: [$old getName] -> [$buf getName] on [$tap getName]"
            incr count
            remove_dangling $old
        }
        puts "SRAM_CLOCK_ADVANCE_COMPLETE $count macros"
        if {$count == 0} { error "no SRAM clock advanced" }
    }

    proc late_registers {regex stages} {
        set block [ord::get_db_block]
        set groups [dict create]
        set count 0
        foreach inst [$block getInsts] {
            set q [$inst findITerm Q]
            set ck [$inst findITerm CLK]
            if {$q eq "NULL" || $ck eq "NULL"} { continue }
            set qn [$q getNet]
            set cn [$ck getNet]
            if {$qn eq "NULL" || $cn eq "NULL"} { continue }
            if {![regexp $regex [$qn getName]]} { continue }
            dict lappend groups [$cn getName] $ck
            incr count
        }
        foreach netname [dict keys $groups] {
            set loads [dict get $groups $netname]
            set net [$block findNet $netname]
            set ndr [$net getNonDefaultRule]
            set cx 0.0; set cy 0.0
            foreach it $loads {
                lassign [[$it getInst] getLocation] x y
                set cx [expr {$cx + $x}]; set cy [expr {$cy + $y}]
            }
            set cx [expr {$cx / [llength $loads]}]
            set cy [expr {$cy / [llength $loads]}]
            set from $net
            for {set s 0} {$s < $stages} {incr s} {
                set buf [add_buffer clkbuf_late_ $from $loads $cx $cy $ndr]
                set from [[$buf findITerm X] getNet]
                # the next buffer goes after this one: it takes over the same loads
            }
            puts "LATE_CLOCK $netname: [llength $loads] registers behind $stages buffers"
        }
        puts "LATE_CLOCK_COMPLETE $count registers on [dict size $groups] leaf nets"
        if {$count == 0} { error "PEMU_LATE_CLOCK_REGEX matched no register" }
    }
}

foreach inst [[ord::get_db_block] getInsts] {
    foreach pin {CLK A_CLK} {
        set it [$inst findITerm $pin]
        if {$it ne "NULL" && [$it getNet] eq "NULL"} { error "clock pin [$inst getName]/$pin is unconnected after CTS" }
    }
}

set toward 0.0
if {[info exists ::env(PEMU_SRAM_ADVANCE_TOWARD)]} { set toward $::env(PEMU_SRAM_ADVANCE_TOWARD) }
if {![info exists ::env(PEMU_SRAM_ADVANCE)] || $::env(PEMU_SRAM_ADVANCE)} {
    pemu_clk::advance_srams $toward
}
if {[info exists ::env(PEMU_LATE_CLOCK_REGEX)] && $::env(PEMU_LATE_CLOCK_REGEX) ne ""
    && $::env(PEMU_LATE_CLOCK_STAGES) > 0} {
    pemu_clk::late_registers $::env(PEMU_LATE_CLOCK_REGEX) $::env(PEMU_LATE_CLOCK_STAGES)
}

# power pins of the new cells, by the global-connect rules the PDN step stored
if { [catch { [ord::get_db_block] globalConnect } err] } { puts "\[WARNING\] globalConnect: $err" }

estimate_parasitics -placement
# report only: the clock arrival at each macro and the advance it gives
if { [catch {
    foreach inst [[ord::get_db_block] getInsts] {
        if {[string match RM_IHPSG13_* [[$inst getMaster] getName]]} {
            set p [get_pins "[$inst getName]/A_CLK"]
            puts "\[INFO\] [$inst getName]/A_CLK arrival (placement estimate): [get_property $p arrival_max_rise] ns"
        }
    }
} err] } { puts "\[WARNING\] clock report: $err" }
write_views
