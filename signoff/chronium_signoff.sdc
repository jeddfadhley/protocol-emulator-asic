# Sign-off-only constraints for the routed Chronium tile (analysis, not layout).
#
# The layout (gds run 48342849016, lock 05ab685) was built with the Tiny
# Tapeout template constraints (LibreLane base.sdc, resolved.sdc of that run):
# 4 ns input and output delay on every pad (min and max), 6 fF load,
# sg13cmos5l_buf_4 driving cell, 0.25 ns clock uncertainty, 0.15 ns clock
# transition, 5% derate and an ideal 50% duty cycle. This file re-times the
# SAME netlist and SPEF with assumptions closer to the board. It does not feed
# the layout flow and changes no cell or wire.
#
# Set these Tcl variables before sourcing (signoff/sta.tcl does):
#   PERIOD   clock period, ns (15.15 = 66 MHz, 20 = 50 MHz)
#   DUTY     fraction of the period the clock is high (0.45, 0.50, 0.55)
#   IN_DLY   max delay from the clock edge at the tile's clk pin to the
#            tile's ui_in/uio_in/rst_n/ena pins (ns)
#   OUT_DLY  time the tile's uo_out/uio_out/uio_oe pins must be stable before
#            the next clock edge at the tile's clk pin (ns)
#
# Sources for the numbers:
# - Tiny Tapeout, Jane Street competition page (read 10 Dec 2026): "about
#   10 ns round trip through the pads and mux ... not measured numbers".
#   Split evenly: 5 ns in, 5 ns out (scenario "tt10" in sta.tcl). The
#   template's 4 ns each way is scenario "template".
# - Duty cycle: the RP2350 on the demo board makes the clock and it passes
#   through the pad and the TT clock mux; nothing bounds its duty cycle at
#   the tile, so 45/55 and 55/45 are checked as well as 50/50.
# - Everything else is as the template, so only the stated items differ.
#
# Half-cycle paths. Pad outputs can launch from falling-edge flip-flops
# (the pin_neg registers), so such a path has only the low phase of the
# clock, (1 - DUTY) * PERIOD, less OUT_DLY. sta.tcl reports these paths on
# their own (find_timing_paths -fall_from clk -to outputs).

set clk_port [get_ports clk]
create_clock -name clk -period $PERIOD -waveform [list 0 [expr {$PERIOD * $DUTY}]] $clk_port
set_propagated_clock [get_clocks clk]
set_clock_uncertainty 0.25 [get_clocks clk]
set_clock_transition 0.15 [get_clocks clk]

set in_ports {}
foreach p [get_ports {ena rst_n ui_in[*] uio_in[*]}] { lappend in_ports $p }
set out_ports [get_ports {uo_out[*] uio_out[*] uio_oe[*]}]

set_input_delay  -max $IN_DLY  -clock clk $in_ports
# Hold: the host may change an input right at the clock edge.
set_input_delay  -min 0        -clock clk $in_ports
set_output_delay -max $OUT_DLY -clock clk $out_ports
set_output_delay -min 0        -clock clk $out_ports

set_load -pin_load 0.006 $out_ports
set_driving_cell -lib_cell sg13cmos5l_buf_4 -pin X -input_transition_rise 0 -input_transition_fall 0 \
    [concat [list $clk_port] $in_ports]
set_timing_derate -early 0.95
set_timing_derate -late 1.05
