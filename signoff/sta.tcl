# Static timing of the EXISTING routed netlist + SPEF of gds run 48342849016
# under signoff/chronium_signoff.sdc, at one PVT corner, for a set of clock
# periods, duty cycles and pad-delay scenarios. Read-only: nothing is written
# back to the design. Run by .github/workflows/signoff-extra.yaml in the
# LibreLane 3.1.0rc1 container (the OpenSTA/OpenROAD the layout used).
#
# Environment: CORNER (slow|typ|fast), LIBS (liberty files, space separated),
#              NETLIST, SPEF, SDC, OUT (prefix for the result files)

set corner $::env(CORNER)
foreach lib $::env(LIBS) { read_liberty $lib }
read_verilog $::env(NETLIST)
link_design tt_um_jeddfadhley_protocol_emu
read_spef $::env(SPEF)

set outs {uo_out[*] uio_out[*] uio_oe[*]}
set ins  {ena rst_n ui_in[*] uio_in[*]}

# Worst slack over all path groups for one query ("NA" if no path).
proc ws {delay args} {
    set best ""
    foreach p [find_timing_paths {*}$args -path_delay $delay -group_path_count 1 -endpoint_path_count 1] {
        set s [get_property $p slack]
        if {$best eq "" || $s < $best} { set best $s }
    }
    if {$best eq ""} { return NA }
    return [format %.3f $best]
}

set tsv [open "$::env(OUT).tsv" w]
puts $tsv "corner\tperiod\tduty\tio\tin_dly\tout_dly\tsetup_all\tpad_out_rise\tpad_out_fall\tin_to_reg\treg_to_reg\thold_all\thold_in\thold_out"

set scenarios {template 4.0 4.0 tt10 5.0 5.0}
foreach PERIOD {15.15 16.667 20.0} {
  foreach DUTY {0.45 0.50 0.55} {
    foreach {io IN_DLY OUT_DLY} $scenarios {
      source $::env(SDC)
      set row [list $corner $PERIOD $DUTY $io $IN_DLY $OUT_DLY \
        [ws max] \
        [ws max -rise_from [get_clocks clk] -to [get_ports $outs]] \
        [ws max -fall_from [get_clocks clk] -to [get_ports $outs]] \
        [ws max -from [get_ports $ins] -to [all_registers -data_pins]] \
        [ws max -from [all_registers -clock_pins] -to [all_registers -data_pins]] \
        [ws min] \
        [ws min -from [get_ports $ins]] \
        [ws min -to [get_ports $outs]]]
      puts $tsv [join $row "\t"]
      puts "ROW [join $row { }]"
    }
  }
}
close $tsv

# Clock-to-pad delay per output pin (template I/O, 66 MHz, 50% duty):
# arrival at the tile pin minus the launching clock edge at the clk pin,
# for paths launched on the rising and on the falling edge.
set PERIOD 15.15; set DUTY 0.50; set IN_DLY 4.0; set OUT_DLY 4.0
source $::env(SDC)
set pins [open "$::env(OUT)_pins.tsv" w]
puts $pins "corner\tpin\tclk_to_pad_rise_launch\tclk_to_pad_fall_launch\tslack_rise\tslack_fall"
foreach port [get_ports $outs] {
  set name [get_full_name $port]
  set r [list $corner $name]
  set sl {}
  foreach {edge t0} [list rise 0.0 fall [expr {$PERIOD * $DUTY}]] {
    set ps [find_timing_paths -${edge}_from [get_clocks clk] -to $port -path_delay max]
    if {[llength $ps] == 0} { lappend r NA; lappend sl NA; continue }
    set p [lindex $ps 0]
    set arr NA
    catch { set arr [format %.3f [expr {[get_property [lindex [get_property $p points] end] arrival] - $t0}]] }
    lappend r $arr
    lappend sl [format %.3f [get_property $p slack]]
  }
  puts $pins [join [concat $r $sl] "\t"]
}
close $pins

# Human-readable evidence: the worst falling-edge pad path at 66 MHz with
# the 55% high clock and the TT 5 ns output delay, and the worst hold path.
set PERIOD 15.15; set DUTY 0.55; set IN_DLY 5.0; set OUT_DLY 5.0
source $::env(SDC)
puts "\n=== worst falling-edge-launched pad path: 66 MHz, 55% high, 5 ns out ($corner)"
report_checks -fall_from [get_clocks clk] -to [get_ports $outs] -path_delay max -format full_clock_expanded -digits 3
puts "\n=== worst rising-edge-launched pad path: 66 MHz, 55% high, 5 ns out ($corner)"
report_checks -rise_from [get_clocks clk] -to [get_ports $outs] -path_delay max -format full_clock_expanded -digits 3
set PERIOD 16.667
source $::env(SDC)
puts "\n=== worst falling-edge-launched pad path: 60 MHz, 55% high, 5 ns out ($corner)"
report_checks -fall_from [get_clocks clk] -to [get_ports $outs] -path_delay max -format full_clock_expanded -digits 3
puts "\n=== worst input hold path: input min delay 0 ($corner)"
report_checks -from [get_ports $ins] -path_delay min -format full_clock_expanded -digits 3
puts "\n=== worst hold path overall ($corner)"
report_checks -path_delay min -digits 3
