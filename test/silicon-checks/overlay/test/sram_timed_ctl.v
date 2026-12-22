`timescale 1ns / 1ps
// Control bench for test/sram_timed.py: the shell of u_imem0 must
//  1. read back what was written, with the SDF's clock-to-DOUT delay (not 0),
//  2. stay quiet for legal timing,
//  3. report a HOLD violation when A_ADDR changes 0.1 ns after the clock edge,
//  4. report a SETUP violation when A_WEN rises 0.05 ns before a clock edge (A_DIN's
//     setup limits are negative, so A_DIN cannot fail setup),
//  5. report a WIDTH violation for a too-short clock high pulse.
// Run: iverilog -g2012 -o ctl sram_timed_ctl.v <gen>/sram_timed.v ../macro/.../RM_IHPSG13_1P_core_behavioral_bm_bist.v
module sram_timed_ctl;
  reg clk = 0, men = 0, wen = 0, ren = 0;
  reg [8:0] addr = 0; reg [15:0] din = 0, bm = 16'hffff;
  wire [15:0] dout;
  RMT_0_u_core_u_imem0_g512_sram dut (
    .A_CLK(clk), .A_MEN(men), .A_WEN(wen), .A_REN(ren), .A_ADDR(addr), .A_DIN(din), .A_DLY(1'b1), .A_BM(bm),
    .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0), .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0), .A_BIST_REN(1'b0),
    .A_BIST_ADDR(9'b0), .A_BIST_DIN(16'b0), .A_BIST_BM(16'b0), .A_DOUT(dout));
  realtime tedge, tq = 0; integer fails = 0, v0;
  always @(dout) tq = $realtime;
  task edge_(input realtime high); begin #1 clk = 1; tedge = $realtime; #(high) clk = 0; end endtask
  initial begin
    #5 men = 1; wen = 1; addr = 9'd5; din = 16'hA5C3;
    #5 edge_(10);                       // legal write
    #5 wen = 0; ren = 1;
    #5 edge_(10);                       // legal read
    if (dout !== 16'hA5C3) begin $display("CTL FAIL: read %h", dout); fails = fails + 1; end
    $display("CTL read-back %h, DOUT changed %.3f ns after the clock edge", dout, tq - tedge);
    if (tq - tedge < 0.5) begin $display("CTL FAIL: no clock-to-DOUT delay"); fails = fails + 1; end
    v0 = dut.nviol;
    if (v0 != 0) begin $display("CTL FAIL: %0d violations on legal timing", v0); fails = fails + 1; end
    #5 clk = 1; #0.1 addr = 9'd6; #10 clk = 0;            // hold on A_ADDR
    if (dut.nviol != v0 + 2) begin $display("CTL FAIL: hold not reported on A_ADDR[0], A_ADDR[1]"); fails = fails + 1; end
    v0 = dut.nviol;
    #5 ren = 0; #9.95 wen = 1; #0.05 clk = 1; #10 clk = 0;  // setup on A_WEN
    if (dut.nviol <= v0) begin $display("CTL FAIL: setup not reported"); fails = fails + 1; end
    v0 = dut.nviol;
    #5 wen = 0; ren = 0; #5 clk = 1; #0.05 clk = 0;        // 50 ps high pulse
    #1 if (dut.nviol != v0 + 1) begin $display("CTL FAIL: width not reported"); fails = fails + 1; end
    if (fails == 0) $display("CTL PASS"); else $display("CTL FAIL (%0d)", fails);
    $finish;
  end
endmodule
