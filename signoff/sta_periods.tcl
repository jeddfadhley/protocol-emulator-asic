# Static timing of the routed netlist + SPEF of gds run 48342849016 under
# signoff/chronium_signoff.sdc, for the clock periods in $PERIODS (ns), the
# same duty cycles and pad scenarios as signoff/sta.tcl, plus the hold slack
# from each input port. Used for the local 60 MHz run (PERIODS="15.15 16.667")
# recorded in signoff/sta-60mhz-local.txt; see docs/signoff-extra.md.
# Environment: CORNER, LIBS, NETLIST, SPEF, SDC, PERIODS (inputs as in sta.tcl).
set corner $::env(CORNER)
foreach lib $::env(LIBS) { read_liberty $lib }
read_verilog $::env(NETLIST)
link_design tt_um_jeddfadhley_protocol_emu
read_spef $::env(SPEF)
set outs {uo_out[*] uio_out[*] uio_oe[*]}
set ins  {ena rst_n ui_in[*] uio_in[*]}
proc ws {delay args} {
    set best ""
    foreach p [find_timing_paths {*}$args -path_delay $delay -group_path_count 1 -endpoint_path_count 1] {
        set s [get_property $p slack]
        if {$best eq "" || $s < $best} { set best $s }
    }
    if {$best eq ""} { return NA }
    return [format %.3f $best]
}
set scenarios {template 4.0 4.0 tt10 5.0 5.0}
foreach PERIOD $::env(PERIODS) {
  foreach DUTY {0.45 0.50 0.55} {
    foreach {io IN_DLY OUT_DLY} $scenarios {
      source $::env(SDC)
      set row [list $corner $PERIOD $DUTY $io $IN_DLY $OUT_DLY \
        [ws max] \
        [ws max -rise_from [get_clocks clk] -to [get_ports $outs]] \
        [ws max -fall_from [get_clocks clk] -to [get_ports $outs]] \
        [ws max -from [get_ports $ins] -to [all_registers -data_pins]] \
        [ws max -from [all_registers -clock_pins] -to [all_registers -data_pins]] \
        [ws min] [ws min -from [get_ports $ins]] [ws min -to [get_ports $outs]]]
      puts "ROW [join $row { }]"
    }
  }
}
# hold slack per input port (60 MHz, any duty: hold does not depend on period)
puts "HOLD per input port ($corner):"
foreach p [get_ports $ins] {
  puts "HOLDPORT [get_full_name $p] [ws min -from $p]"
}
