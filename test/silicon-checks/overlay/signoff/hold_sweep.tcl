# Hold-margin sweep of the EXISTING routed netlist of gds run 48342849016 (lock
# 05ab685), silicon checks of 21 Dec 2026. Read-only: nothing is written back.
# One OpenSTA session per (PVT corner, RC scale); the SPEF given is already
# scaled by signoff/spef_scale.py. Constraints: signoff/chronium_signoff.sdc at
# 50 MHz, 50 % duty, template 4 ns pads, then for each on-chip-variation derate
# D the SDC's +-5 % is replaced by early 1-D / late 1+D on cells and wires.
#
# Hold slack classes (min-delay checks):
#   internal  start at a flip-flop or SRAM clock pin, end at a flip-flop or SRAM
#             input (the paths that kill a chip at every clock speed)
#   to_sram   the internal paths that end at an SRAM input pin
#   inputs    start at an input port, min input delay 0 (host changes a pin at
#             the clock edge; known negative, see docs/signoff-extra.md)
#   outputs   end at an output port, min output delay 0
# Extra hold uncertainty u lowers every hold slack by exactly u, so the count of
# internal endpoints with slack < u is reported for several u (the break point
# for uncertainty is the worst internal slack itself).
#
# Environment: CORNER, RC (label), LIBS, NETLIST, SPEF, SDC, OUT

set corner $::env(CORNER)
set rc $::env(RC)
foreach lib $::env(LIBS) { read_liberty $lib }
read_verilog $::env(NETLIST)
link_design tt_um_jeddfadhley_protocol_emu
read_spef $::env(SPEF)

set PERIOD 20.0; set DUTY 0.50; set IN_DLY 4.0; set OUT_DLY 4.0
source $::env(SDC)

set srams [get_cells -hierarchical *sram]
puts "SRAM instances: [llength $srams]"
set sram_clk {}
set sram_in {}
foreach c $srams {
  foreach p [get_pins -of_objects $c] {
    set n [get_full_name $p]
    regsub {.*/} $n {} n
    regsub {\[.*} $n {} n
    if {[get_property $p direction] eq "input"} {
      if {$n eq "A_CLK"} { lappend sram_clk $p } elseif {![string match A_BIST* $n] && $n ne "A_DLY"} { lappend sram_in $p }
    }
  }
}
set reg_ck [all_registers -edge_triggered -clock_pins]
set reg_d  [all_registers -edge_triggered -data_pins]
set int_from [concat $reg_ck $sram_clk]
set int_to   [concat $reg_d $sram_in]
puts "start points: [llength $reg_ck] flip-flop clock pins + [llength $sram_clk] SRAM clock pins; end points: [llength $reg_d] flip-flop data pins + [llength $sram_in] SRAM inputs"

set us {0.0 0.05 0.10 0.15 0.20 0.30 0.50}
# endpoint min slacks of a class: one path per endpoint, all endpoints with slack < max(us)
proc slacks {args} {
  set r {}
  foreach p [find_timing_paths {*}$args -path_delay min -group_path_count 1000000 -endpoint_path_count 1 -slack_max 0.5] {
    lappend r [get_property $p slack]
  }
  return $r
}
proc worst {args} {
  set ps [find_timing_paths {*}$args -path_delay min -group_path_count 1 -endpoint_path_count 1]
  if {[llength $ps] == 0} { return NA }
  set w ""
  foreach p $ps { set s [get_property $p slack]; if {$w eq "" || $s < $w} { set w $s } }
  return [format %.3f $w]
}
proc below {sl u} { set n 0; foreach s $sl { if {$s < $u} { incr n } }; return $n }

set tsv [open "$::env(OUT).tsv" w]
puts $tsv "corner\trc\tderate\tinternal\tto_sram\tinputs\toutputs\tsetup_reg\tneg_internal_u0\tneg_u0.05\tneg_u0.10\tneg_u0.15\tneg_u0.20\tneg_u0.30\tneg_u0.50\tworst_internal_path"
foreach D {0.05 0.10 0.15 0.20 0.30} {
  set_timing_derate -early [expr {1.0 - $D}]
  set_timing_derate -late  [expr {1.0 + $D}]
  set sl [slacks -from $int_from -to $int_to]
  set wi [worst -from $int_from -to $int_to]
  set ws [worst -from $int_from -to $sram_in]
  set win [worst -from [get_ports {ena rst_n ui_in[*] uio_in[*]}]]
  set wo [worst -to [get_ports {uo_out[*] uio_out[*] uio_oe[*]}]]
  set su NA
  set sp [find_timing_paths -from $int_from -to $int_to -path_delay max -group_path_count 1 -endpoint_path_count 1]
  if {[llength $sp]} { set su [format %.3f [get_property [lindex $sp 0] slack]] }
  set path NA
  set wp [find_timing_paths -from $int_from -to $int_to -path_delay min -group_path_count 1 -endpoint_path_count 1]
  if {[llength $wp]} {
    set p [lindex $wp 0]
    set path "[get_full_name [get_property $p startpoint]] -> [get_full_name [get_property $p endpoint]]"
  }
  set row [list $corner $rc $D $wi $ws $win $wo $su]
  foreach u $us { lappend row [below $sl $u] }
  lappend row $path
  puts $tsv [join $row "\t"]
  puts "ROW [join $row { }]"
  if {$D == 0.05} {
    puts "\n=== worst internal hold path ($corner, RC $rc, derate +-$D)"
    report_checks -from $int_from -to $int_to -path_delay min -format full_clock_expanded -digits 3
    puts "\n=== worst hold path into an SRAM pin ($corner, RC $rc, derate +-$D)"
    report_checks -from $int_from -to $sram_in -path_delay min -format full_clock_expanded -digits 3
  }
}
close $tsv
