/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

`include "ni_pad_chip.vh"

// Timing non-interference at the pads. The design under proof is the whole
// chip top level (tt_um_jeddfadhley_protocol_emu: all three engines (v5
// stage 4), the pin registers and their priority tree, the late
// (falling-edge) path, the DIFF mirror, flags, DMA, host register file
// including BANK, CTRL2, IMEM_SEL and the instruction-memory freeze), taken
// from src/ unchanged by formal/ni_pad.sh. Three things are cut and become
// free inputs:
//   - the SPI deserializer's bus outputs (the host's register traffic);
//   - the instruction memories' read data (v5: the SRAM macros' outputs;
//     the program: any word at any clock, so it covers every program, even
//     one rewritten while running);
//   - the packet RAM's read data (data, so free per copy);
//   - v5 stage 3: the shared MAC's outputs (free per copy: busy, results,
//     owner, its packet-RAM requests). An mput/mget is a control decision
//     (it waits while the MAC is busy): its readiness is in dec for theorem
//     P, and theorem C's programs use no mput/mget.
// Ported from main (the v4 proof) for v5 stage 4.
// uo_out[7] is the SPI MISO line, which carries the host's register reads:
// it is data by design and is not a timing pin, so it is not claimed.
//
// Modes (formal/ni_pad.sh runs each):
//
// NI_HALF steps in half clocks; ni_pad.sh also defines NI_XH so the chip is
// tt_xh (ni_pad_chip.vh), or leaves it out to use Yosys's clk2fflogic.
//
// NI_FOOT (one chip, one solver step per clock, arbitrary initial state
//   and inputs): after the first edge, what each engine writes lies
//   inside its footprint (ni_pad_lib.v), early writes inside the early
//   part and late writes inside the late part. A lemma: the theorems below
//   do not depend on it, it says the footprint is not loose.
//
// default, theorem P (two chips, any program), and NI_CT, theorem C (two
//   chips, constant-time programs); see the assumptions below. With
//   NI_HALF both clock edges are modelled (clk2fflogic: one solver step
//   per half clock, so the falling-edge register of the late path is the
//   real RTL) and THE CLAIM is on the pads themselves: in each half clock,
//   every continuously driven pad (uo_out[6:0], enabled uio_out[7:0]) and every output enable
//   (uio_oe[7:0]) of EITHER chip changes only on a pin in Opp, and Opp is
//   the same for both chips. Opp for the half clock after a rising edge is
//   the early footprint of the instructions evaluated in the clock before,
//   plus every pin on a host pin write or reset; after a falling edge, the
//   late footprint of the clock before. Without NI_HALF (one step per
//   clock; used by the sanity checks for speed) only Opp and the timing
//   state are compared.
module ni_pad (
    input wire        clk_in,
    input wire        rst_n_i,
    // host bus: one access pattern, data per copy
    input wire        bus_we_i,
    input wire        bus_re_i,
    input wire        bus_rc_i,
    input wire        bus_pre_i,
    input wire [6:0]  bus_addr_i,
    input wire [15:0] wdata_a_i,
    input wire [15:0] wdata_b_i,
    // one program
    input wire [15:0] instr0_i,
    input wire [15:0] instr1_i,
    input wire [15:0] instr2_i,
    // free per copy
    input wire [7:0]  ui_a_i,
    input wire [7:0]  ui_b_i,
    input wire [7:0]  uio_a_i,
    input wire [7:0]  uio_b_i,
    input wire [15:0] pram_a_i,
    input wire [15:0] pram_b_i,
    input wire        miso_a_i,
    input wire        miso_b_i,
    // v5 stage 3: the MAC's outputs, free per copy (ni_pad_chip.vh)
    input wire [`NI_XW-1:0] xf_a_i,
    input wire [`NI_XW-1:0] xf_b_i
);

`ifdef NI_HALF
  // Both edges: the solver steps in half clocks. Step 0 is the low half
  // before the first rising edge; the rising edges come before the odd
  // steps. Every input is held for a whole clock (from just after a rising
  // edge to just after the next), as the RTL's own inputs are: the bus
  // comes from rising-edge flip-flops in pe_spi, the instruction from a
  // memory addressed by a rising-edge register. Input pins only reach the
  // synchronizer's rising-edge flip-flops, so holding them loses nothing.
  reg clk = 1'b0;
  always @($global_clock) clk <= !clk;
`define NI_IN(N, W) reg [W-1:0] N; always @($global_clock) if (!clk) N <= N``_i;
`else
  wire clk = clk_in;
`define NI_IN(N, W) wire [W-1:0] N = N``_i;
`endif
  `NI_IN(rst_n, 1)
  `NI_IN(bus_we, 1)
  `NI_IN(bus_re, 1)
  `NI_IN(bus_rc, 1)
  `NI_IN(bus_pre, 1)
  `NI_IN(bus_addr, 7)
  `NI_IN(wdata_a, 16)
  `NI_IN(wdata_b, 16)
  `NI_IN(instr0, 16)
  `NI_IN(instr1, 16)
  `NI_IN(instr2, 16)
  `NI_IN(ui_a, 8)
  `NI_IN(ui_b, 8)
  `NI_IN(uio_a, 8)
  `NI_IN(uio_b, 8)
  `NI_IN(pram_a, 16)
  `NI_IN(pram_b, 16)
  `NI_IN(miso_a, 1)
  `NI_IN(miso_b, 1)

  `NI_IN(xf_a, `NI_XW)
  `NI_IN(xf_b, `NI_XW)

  `NI_CHIP(a, wdata_a, ui_a, uio_a, pram_a, miso_a, instr0, instr1, instr2, xf_a)

`ifdef NI_FOOT
  // ------------------------------------------------------------------
  // Every rising edge loads the cached MOV, SET and side-set masks for
  // the new PINMAP/PINCFG. Check from that first edge even without reset.
  reg foot_clocked = 1'b0;
  always @(posedge clk) foot_clocked <= 1'b1;
  `define NI_FOOT_E(E) \
      assert ((a_e``E``_out_mask & ~a_e``E``_late_val & ~a_fe``E) == 16'h0); \
      assert ((a_e``E``_out_mask & a_e``E``_late_val & ~a_fl``E) == 16'h0); \
      assert ((a_e``E``_oe_mask & ~a_fo``E) == 16'h0);
  always @(*) if (foot_clocked) begin
    `NI_FOOT_E(0)
    `NI_FOOT_E(1)
    `NI_FOOT_E(2)
  end
`else
  // ------------------------------------------------------------------
  // Two chips
  `NI_CHIP(b, wdata_b, ui_b, uio_b, pram_b, miso_b, instr0, instr1, instr2, xf_b)

  reg f_past = 1'b0;
  `NI_POSEDGE f_past <= 1'b1;

  // ps<E>: the instruction evaluated last was a SKIP (theorem C's program
  // class only; syntactic, the same in both chips)
  reg ps0, ps1, ps2;
  `NI_POSEDGE begin
    if (!rst_n || a_restart[0]) ps0 <= 1'b0;
    else if (a_ev0) ps0 <= a_skip0;
    if (!rst_n || a_restart[1]) ps1 <= 1'b0;
    else if (a_ev1) ps1 <= a_skip1;
    if (!rst_n || a_restart[2]) ps2 <= 1'b0;
    else if (a_ev2) ps2 <= a_skip2;
  end

  // the configuration: CTRL and each engine's CLKDIV..TRAP (offsets 0-6);
  // v5: also CTRL2 (engine 2's enable and pulses), BANK (which engine a
  // block write reaches) and IMEM_SEL (which engines a program write
  // freezes for a clock)
  wire cfg_w = bus_we && (bus_addr == 7'h60 || bus_addr == 7'h79 || bus_addr == 7'h78 ||
                          bus_addr == 7'h70 ||
                          ((bus_addr[6:4] == 3'b100 || bus_addr[6:4] == 3'b101) &&
                           bus_addr[3:0] <= 4'h6));

  // ---------------------------------------------------------------- ASSUME
  always @(*) begin
    // (A1) the run starts in reset
    if (!f_past) assume (!rst_n);
    // (A2) the same configuration; with the shared bus_* inputs and
    // instr0/instr1 above, also the same host access pattern and program
    if (cfg_w) assume (wdata_a == wdata_b);
`ifdef NI_FOCUS
    // ni_pad_sanity.sh only: narrow the counterexample search to engine 0
    // and host writes (a counterexample found here is still one)
    assume (!bus_re && !bus_rc && !bus_pre);
    if (bus_we && bus_addr == 7'h60) assume (!wdata_a[1] && !wdata_a[5] && !wdata_a[7]);
    if (bus_we && bus_addr == 7'h79) assume (!wdata_a[0] && !wdata_a[6]);
`endif
`ifdef NI_FOCUS2
    // ni_pad_sanity.sh only (v5 stage 4): the same, on engine 2 alone
    // (engines 0 and 1 never run), for the mutations that need engine 2
    assume (!bus_re && !bus_rc && !bus_pre);
    if (bus_we && bus_addr == 7'h60) assume (wdata_a[1:0] == 2'b00 && wdata_a[7:6] == 2'b00);
`endif
`ifdef NI_CT
    // (C1) the program class, checked on every instruction evaluated
    if (a_ev0) begin
      assume (!a_cj0 && !a_pcw0);
      if (a_ctl0) assume (!ps0);
      if (a_shop0) assume (!ps0);
      if (instr0[15:13] == 3'd7 && instr0[7:5] == 3'd5) assume (a_envw0);
      if (instr0[15:13] == 3'd4) assume (!instr0[4]);   // v5: no mput/mget (they wait on the MAC)
    end
    if (a_ev1) begin
      assume (!a_cj1 && !a_pcw1);
      if (a_ctl1) assume (!ps1);
      if (a_shop1) assume (!ps1);
      if (instr1[15:13] == 3'd7 && instr1[7:5] == 3'd5) assume (a_envw1);
      if (instr1[15:13] == 3'd4) assume (!instr1[4]);   // v5: no mput/mget (they wait on the MAC)
    end
    if (a_ev2) begin
      assume (!a_cj2 && !a_pcw2);
      if (a_ctl2) assume (!ps2);
      if (a_shop2) assume (!ps2);
      if (instr2[15:13] == 3'd7 && instr2[7:5] == 3'd5) assume (a_envw2);
      if (instr2[15:13] == 3'd4) assume (!instr2[4]);   // v5: no mput/mget (they wait on the MAC)
    end
    // (C2) the environment agrees where the program reads it for a decision
    assume (a_env0 == b_env0);
    assume (a_env1 == b_env1);
    assume (a_env2 == b_env2);
`else
    // (P1) every value a control decision reads agrees
    assume (a_dec0 == b_dec0);
    assume (a_dec1 == b_dec1);
    assume (a_dec2 == b_dec2);
`endif
  end

  // ---------------------------------------------------------------- ASSERT
  // The timing state, asserted (the induction needs it, and it is the
  // claim at the engine level): never assumed.
  // The saved any-edge selector always has its unused polarity bit clear.
  `define NI_SAME(E) \
      assert (a_e``E``_clkdiv == b_e``E``_clkdiv && a_e``E``_prog == b_e``E``_prog); \
      assert (a_e``E``_pinmap == b_e``E``_pinmap && a_e``E``_pincfg == b_e``E``_pincfg); \
      assert (a_e``E``_shiftcfg == b_e``E``_shiftcfg && a_e``E``_timeout == b_e``E``_timeout); \
      assert (a_e``E``_trap == b_e``E``_trap); \
      assert (a_e``E``_pc == b_e``E``_pc && a_e``E``_delay == b_e``E``_delay); \
      assert (a_e``E``_page == b_e``E``_page); \
      assert (a_e``E``_tick == b_e``E``_tick && a_e``E``_divcnt == b_e``E``_divcnt); \
      assert (a_e``E``_div_hit == b_e``E``_div_hit && a_e``E``_time_cnt == b_e``E``_time_cnt); \
      assert (a_e``E``_to_cnt == b_e``E``_to_cnt && a_e``E``_stalled == b_e``E``_stalled); \
      assert (a_e``E``_wake == b_e``E``_wake); \
      assert (a_e``E``_armed == b_e``E``_armed && a_e``E``_edge_lvl == b_e``E``_edge_lvl); \
      assert (a_e``E``_edge_sel == b_e``E``_edge_sel); \
      assert (!(a_e``E``_edge_sel[3] && a_e``E``_edge_sel[4])); \
      assert (!(b_e``E``_edge_sel[3] && b_e``E``_edge_sel[4])); \
      assert (a_e``E``_done == b_e``E``_done && a_e``E``_trapped == b_e``E``_trapped); \
      assert (a_e``E``_jump == b_e``E``_jump); \
      if (a_e``E``_jump) assert (a_e``E``_jump_addr == b_e``E``_jump_addr); \
      assert (a_e``E``_annul == a_cn``E && b_e``E``_annul == b_cn``E);

  always @(*) begin
    if (f_past && rst_n) begin
      assert (a_ctrl == b_ctrl && a_restart == b_restart && a_step == b_step);
      assert (a_ctrl2 == b_ctrl2 && a_bank == b_bank && a_imem_sel == b_imem_sel);
      assert (a_freeze == b_freeze);
      assert (a_fetch0 == b_fetch0 && a_fetch1 == b_fetch1 && a_fetch2 == b_fetch2);
      `NI_SAME(0)
      `NI_SAME(1)
      `NI_SAME(2)
      // instructions are evaluated on the same clocks, so the pads have the
      // same opportunities to change, early and late
      assert (a_ev0 == b_ev0 && a_ev1 == b_ev1 && a_ev2 == b_ev2);
      assert (a_opp_pos == b_opp_pos);
      assert (a_opp_neg == b_opp_neg);
      assert (a_opp_oe == b_opp_oe);
`ifdef NI_CT
      assert (a_e0_isr_cnt == b_e0_isr_cnt && a_e0_osr_cnt == b_e0_osr_cnt);
      assert (a_e1_isr_cnt == b_e1_isr_cnt && a_e1_osr_cnt == b_e1_osr_cnt);
      assert (a_e2_isr_cnt == b_e2_isr_cnt && a_e2_osr_cnt == b_e2_osr_cnt);
      // only a SKIP can leave an instruction cancelled
      if (a_cn0 || b_cn0) assert (ps0);
      if (a_cn1 || b_cn1) assert (ps1);
      if (a_cn2 || b_cn2) assert (ps2);
      // an armed WAKE condition is an environment condition
      if (a_e0_wake[5]) assert (a_e0_wake[3:0] >= 4'd4 && a_e0_wake[3:0] != 4'd7);
      if (a_e1_wake[5]) assert (a_e1_wake[3:0] >= 4'd4 && a_e1_wake[3:0] != 4'd7);
      if (a_e2_wake[5]) assert (a_e2_wake[3:0] >= 4'd4 && a_e2_wake[3:0] != 4'd7);
`endif
    end
  end

`ifdef NI_HALF
  // THE CLAIM, at the pads (ni_pad_chip.vh)
  `NI_PAD_CLAIM
  // Not vacuous: data decides WHETHER a pad changes. In some half clock
  // after a falling edge (a late edge) a pad changes in one chip and not
  // in the other.
  always @(*) if (f_half >= 2'd2 && !clk) cover (chg_a != chg_b);
`ifdef NI_COVERS
  // Vacuity covers (formal/ni_pad.sh modes P_cover and C_cover): under the
  // theorem's own assumptions, BMC from reset must reach every one of
  // these, so the assumptions leave programs that move pads, data that
  // differs and FIFOs that fill and drain. Kept out of the proof runs
  // (NI_COVERS) so the proved model is unchanged.
  reg [2:0]  tx_a_q = 3'd0, rx_a_q = 3'd0;   // engine 0's FIFO levels a clock ago
  reg [15:0] eng_q = 16'h0;                  // the engines' early footprint (no host term)
  reg        ev0_q = 1'b0;                   // engine 0 evaluated an instruction
  reg [1:0]  out_of_reset = 2'd0;            // rising edges since reset ended (to 2):
  `NI_POSEDGE begin                          // so the _q registers hold no pre-reset state
    if (!rst_n) out_of_reset <= 2'd0;
    else if (out_of_reset != 2'd2) out_of_reset <= out_of_reset + 2'd1;
    tx_a_q <= a_e0_tx_count;
    rx_a_q <= a_e0_rx_count;
    eng_q  <= a_fe0 | a_fe1 | a_fe2;
    ev0_q  <= a_ev0;
  end
  wire data_diff = a_e0_x != b_e0_x || a_e0_y != b_e0_y || a_e0_osr != b_e0_osr;
  always @(*) if (f_half >= 2'd2 && rst_n && out_of_reset == 2'd2) begin
    if (clk) begin
      // a program moves the same pad in both chips at once, data differing
      cover ((chg_a & chg_b & eng_q[14:0]) != 15'h0 && data_diff);
      // a program moves a pad in one chip only: data decides whether
      cover (((chg_a ^ chg_b) & eng_q[14:0]) != 15'h0);
    end
    cover (a_ctrl[0] && a_e0_x != b_e0_x);                   // engine 0 runs on different X
    cover (ev0_q && a_e0_rx_count > rx_a_q);                 // a word enters the RX FIFO
    cover (ev0_q && tx_a_q != 3'd0 && a_e0_tx_count < tx_a_q); // a word leaves the TX FIFO
    cover (a_ctrl[0] && a_e0_tx_count != b_e0_tx_count);     // the TX FIFO levels differ
  end
`endif
`endif
`endif
endmodule
