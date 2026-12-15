// SPDX-License-Identifier: Apache-2.0
// Extend the stock 18-bit frame harness to the first normal link pulse.
// +assert_idle enables the original post-frame idle assertion at settled clocks.
`timescale 1ns/1ps
module eth_idle_tb;
  reg clk = 0;
  always #10 clk = !clk;
  eth_tx_spec f(.clk(clk), .data0(16'h0000), .data1(2'b00));
  integer step = 0;
  integer traps = 0;
  integer release_step = 0;
  integer pulse_step = 0;
  always @(posedge clk) begin
    step <= step + 1;
    if (f.rst_n && f.u_eng.trapped) traps <= traps + 1;
  end
  always @(negedge clk) begin
    if (f.idle_seen && release_step == 0) begin
      release_step = step;
      $display("step %0d: post-TP_IDL idle_seen set", step);
    end
    if (f.idle_seen && f.s_e == 1 && pulse_step == 0) begin
      pulse_step = step;
      $display("step %0d: timeouts=%0d fetch=%0d u=%0d idle_seen=%b early=%0d late=%0d OE=%b",
               step, traps, f.fetch_q, f.u, f.idle_seen, f.s_e, f.s_l, f.poe);
      if ($test$plusargs("assert_idle")) $fatal(1, "post-frame idle assertion failed");
    end
    if (pulse_step != 0 && f.s_e == 0) begin
      $display("step %0d: released again after %0d clocks", step, step-pulse_step);
      if (step-pulse_step != 5) $fatal(1, "unexpected normal link pulse width");
      $finish;
    end
    if (step > 1000000) $fatal(1, "link pulse was never reached");
  end
endmodule
