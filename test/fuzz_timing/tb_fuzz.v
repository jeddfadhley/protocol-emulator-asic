`default_nettype none
`timescale 1ns / 1ps

// Timing fuzz (docs/fuzz-timing.md): replays one case's per-clock input rows
// into the chip (RTL or gate-level netlist) and logs every change of the pads.
//
//   +stim=<file>  one hex row per clock: {rst_n, ui_in, uio_in} (17 bits)
//   +out=<file>   "<clock> <half> <pads 15 bits hex> <uio_oe hex>" whenever
//                 the pads or the enables change; half 0 is sampled 1 ns
//                 after the rising edge, half 1 1 ns after the falling edge
//
// Clock period 20 ns. Inputs change 1 ns after the falling edge, before the
// rising edge that samples them. uo_out[7] (MISO) is left out.
module tb_fuzz ();
  reg clk = 1'b0;
  reg rst_n = 1'b0;
  reg [7:0] ui_in = 8'h10;
  reg [7:0] uio_in = 8'h00;
  wire [7:0] uo_out, uio_out, uio_oe;

  tt_um_jeddfadhley_protocol_emu user_project (
      .ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in), .uio_out(uio_out),
      .uio_oe(uio_oe), .ena(1'b1), .clk(clk), .rst_n(rst_n));

`ifdef GL_TEST
`include "sram_zero.vh"
`endif

  reg [16:0] stim [0:(1 << 20) - 1];
  reg [8*512-1:0] stim_file, out_file;
  integer n, t, fd;
  wire [22:0] pads = {uio_oe, uo_out[6:0], uio_out};
  reg  [22:0] last;

  initial begin
    if (!$value$plusargs("stim=%s", stim_file)) $fatal(1, "+stim missing");
    if (!$value$plusargs("out=%s", out_file)) $fatal(1, "+out missing");
    if (!$value$plusargs("n=%d", n)) $fatal(1, "+n missing");
    $readmemh(stim_file, stim, 0, n - 1);
    fd = $fopen(out_file, "w");
    last = 23'h7fffff;
    for (t = 0; t < n; t = t + 1) begin
      {rst_n, ui_in, uio_in} = stim[t];
      #9 clk = 1'b1;
      #1 if (pads !== last) begin
        $fwrite(fd, "%0d 0 %h %h\n", t, pads[14:0], pads[22:15]);
        last = pads;
      end
      #9 clk = 1'b0;
      #1 if (pads !== last) begin
        $fwrite(fd, "%0d 1 %h %h\n", t, pads[14:0], pads[22:15]);
        last = pads;
      end
    end
    $fclose(fd);
    $finish;
  end
endmodule
