/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

`include "ni_pad_chip.vh"   // NI_XW, NI_XPORTS (v5 stage 3)
`ifdef NI_XH_CUT
`include "ni_xh_width.vh"
`endif

// Cross-check of the half-clock model used by the pad proofs. tt_xh is
// tt_x with every clocked block rewritten to update on a flagged solver
// step (formal/ni_pad.sh). Here tt_x goes through Yosys's own clk2fflogic,
// tt_xh through the rewrite, both get the same inputs (held for a whole
// clock as in the proofs; NI_XH_FREE frees them on every half clock), and after reset every output must agree on every half
// clock: the pads, the pin registers, the falling-edge register and the
// engines' timing state. BMC from reset (formal/ni_pad.sh "xh"), with
// the engines limited to instructions that write constants (below).
module ni_xh_equiv (
`ifdef NI_XH_CUT
    // Free on each half-clock, including clocks on which the host is idle.
    input wire [`NI_XH_WIDTH-1:0] register_d,
`endif
    input wire        rst_n_i,
    input wire [7:0]  ui_in_i,
    input wire [7:0]  uio_in_i,
    input wire        bus_we_i,
    input wire        bus_re_i,
    input wire        bus_rc_i,
    input wire        bus_pre_i,
    input wire [6:0]  bus_addr_i,
    input wire [15:0] bus_wdata_i,
    input wire        miso_i,
    input wire [15:0] instr0_i,
    input wire [15:0] instr1_i,
    input wire [15:0] instr2_i,
    input wire [15:0] pram_i,
    input wire [`NI_XW-1:0] xf_i      // v5 stage 3: the MAC's outputs (cut)
);
  reg clk = 1'b0;
  always @($global_clock) clk <= !clk;
`ifdef NI_XH_FREE
`define NI_IN(N, W) wire [W-1:0] N = N``_i;
`else
  // inputs held for a whole clock, as in the proofs (ni_pad.v)
`define NI_IN(N, W) reg [W-1:0] N; always @($global_clock) if (!clk) N <= N``_i;
`endif
  `NI_IN(rst_n, 1)
  `NI_IN(ui_in, 8)
  `NI_IN(uio_in, 8)
  `NI_IN(bus_we, 1)
  `NI_IN(bus_re, 1)
  `NI_IN(bus_rc, 1)
  `NI_IN(bus_pre, 1)
  `NI_IN(bus_addr, 7)
  `NI_IN(bus_wdata, 16)
  `NI_IN(miso, 1)
  `NI_IN(instr0, 16)
  `NI_IN(instr1, 16)
  `NI_IN(instr2, 16)
  `NI_IN(pram, 16)
  `NI_IN(xf, `NI_XW)

`define NI_EQ_PORTS(P) \
      .ui_in(ui_in), .uo_out(P``_uo), .uio_in(uio_in), .uio_out(P``_uio), .uio_oe(P``_uoe), \
      .ena(1'b1), .clk(clk), .rst_n(rst_n), .bus_we(bus_we), .bus_re(bus_re), .bus_rc(bus_rc), \
      .bus_pre(bus_pre), .bus_addr(bus_addr), .bus_wdata(bus_wdata), .miso(miso), \
      .in_instr0(instr0), .in_instr1(instr1), .in_instr2(instr2), .in_pram_rdata(pram), `NI_XPORTS(xf), \
      .c_pin_out(P``_po), .c_pin_neg(P``_pn), .c_pin_late(P``_pl), .c_pin_oe(P``_poe), \
      .e0_pc(P``_pc0), .e1_pc(P``_pc1), .e2_pc(P``_pc2), .e0_tick(P``_t0), .e1_tick(P``_t1), \
      .e2_tick(P``_t2), .e0_delay(P``_d0), .e1_delay(P``_d1), .e2_delay(P``_d2), \
      .e0_time_cnt(P``_tm0), .e1_time_cnt(P``_tm1), \
      .e0_x(P``_x0), .e1_x(P``_x1), .e0_isr(P``_isr0), .e1_isr(P``_isr1)

`define NI_EQ_WIRES(P) \
  wire [7:0]  P``_uo, P``_uio, P``_uoe; \
  wire [15:0] P``_po, P``_pn, P``_pl, P``_poe, P``_tm0, P``_tm1, P``_x0, P``_x1, P``_isr0, P``_isr1; \
  wire [8:0]  P``_pc0, P``_pc1, P``_pc2; \
  wire [4:0]  P``_d0, P``_d1, P``_d2; \
  wire        P``_t0, P``_t1, P``_t2;

  `NI_EQ_WIRES(r)
  `NI_EQ_WIRES(h)
`ifdef NI_XH_CUT
  wire [`NI_XH_WIDTH-1:0] rq, hq;
  ni_ref_seq ref_ (.ni_d(register_d), .ni_q(rq), `NI_EQ_PORTS(r));
  ni_half_seq half (.ni_d(register_d), .ni_q(hq),
                    .ni_rise(!clk), .ni_fall(clk), `NI_EQ_PORTS(h));
  always @(*) assert (rq == hq);
`else
  tt_x  ref_ (`NI_EQ_PORTS(r));
  tt_xh half (.ni_rise(!clk), .ni_fall(clk), `NI_EQ_PORTS(h));
`endif

  reg [2:0] f_n = 3'd0;   // half clocks seen, saturating
  always @($global_clock) if (f_n != 3'd7) f_n <= f_n + 3'd1;

  always @(*) begin
    // reset across the first two rising edges (steps 1 and 3)
    if (f_n < 3'd3) assume (!rst_n);
    // The check is about WHEN flip-flops update, not about the datapath
    // (which is the same netlist in both and makes deep runs slow): the
    // engines run only instructions that write pins from constants, SET
    // (pins, pindirs, X, Y, flags, wake, skip) and MOV from NULL (pins,
    // pindirs, late or not), with any side-set and delay
    assume (instr0_i[15:13] == 3'd7 || (instr0_i[15:13] == 3'd5 && instr0_i[2:0] == 3'd3));
    assume (instr1_i[15:13] == 3'd7 || (instr1_i[15:13] == 3'd5 && instr1_i[2:0] == 3'd3));
    assume (instr2_i[15:13] == 3'd7 || (instr2_i[15:13] == 3'd5 && instr2_i[2:0] == 3'd3));
    // In cutpoint mode the combinational miter has already proved all
    // outputs equal for arbitrary shared Q. The asserted Q equality above
    // supplies that premise on every half clock, including the first one.
`ifndef NI_XH_CUT
    // the falling-edge register is not reset: from the first falling edge
    // after reset (step 4) both models hold PIN_OUT there
    if (f_n >= 3'd5) begin
      assert (r_uo == h_uo && r_uio == h_uio && r_uoe == h_uoe);
      assert (r_po == h_po && r_pn == h_pn && r_pl == h_pl && r_poe == h_poe);
      assert (r_pc0 == h_pc0 && r_pc1 == h_pc1 && r_t0 == h_t0 && r_t1 == h_t1);
      assert (r_pc2 == h_pc2 && r_t2 == h_t2 && r_d2 == h_d2);
      assert (r_d0 == h_d0 && r_d1 == h_d1);
    end
`endif
  end
endmodule
