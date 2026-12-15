`default_nettype none
`timescale 1ns / 1ps

/* This testbench just instantiates the module and makes some convenient wires
   that can be driven / tested by the cocotb test.py.
*/
module tb ();

  // Dump the signals to a FST file. You can view it with gtkwave or surfer.
  // NO_DUMP turns it off (sdf.mk: long timed gate-level runs).
`ifndef NO_DUMP
  initial begin
    $dumpfile("tb.fst");
    $dumpvars(0, tb);
    #1;
  end
`endif

  // Power runs (power.mk): the cocotb test sets dump_on at the start of the
  // measurement window; from then on every net and cell pin of the chip goes
  // to VCD_FILE, until the test ends (the window's end).
  reg dump_on = 0;
  initial begin
    @(posedge dump_on);
    $dumpfile(`VCD_FILE);
    $dumpvars(0, tb.user_project);
  end

  // Wire up the inputs and outputs:
  reg clk;
  reg rst_n;
  reg ena;
  reg [7:0] ui_in;
  reg [7:0] uio_in;
  wire [7:0] uo_out;
  wire [7:0] uio_out;
  wire [7:0] uio_oe;
  // External pull-up for observing the driven-high to released transition.
  tri1 uio0_pulled_up;
  bufif1 (uio0_pulled_up, uio_out[0], uio_oe[0]);

  // Design under test:
  tt_um_jeddfadhley_protocol_emu user_project (
      .ui_in  (ui_in),    // Dedicated inputs
      .uo_out (uo_out),   // Dedicated outputs
      .uio_in (uio_in),   // IOs: Input path
      .uio_out(uio_out),  // IOs: Output path
      .uio_oe (uio_oe),   // IOs: Enable path (active high: 0=input, 1=output)
      .ena    (ena),      // enable - goes high when design is selected
      .clk    (clk),      // clock
      .rst_n  (rst_n)     // not reset
  );

endmodule
