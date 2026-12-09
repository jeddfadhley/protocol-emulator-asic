// SPDX-License-Identifier: Apache-2.0
// clk2fflogic on the original edge-triggered registers vs the two rewrite
// rules. Independent, arbitrary D on EACH half clock includes any feedback
// logic. The original xh miter initializes both netlists to zero.
`default_nettype none
module xh_cell(input wire d_rise, d_fall);
  reg clk = 0;
  reg r = 0, f = 0, hr = 0, hf = 0;
  always @($global_clock) clk <= !clk;
  always @(posedge clk) r <= d_rise;
  always @(negedge clk) f <= d_fall;
  always @($global_clock) if (!clk) hr <= d_rise;
  always @($global_clock) if (clk) hf <= d_fall;
  always @(*) begin
    assert (r == hr);
    assert (f == hf);
  end
endmodule
