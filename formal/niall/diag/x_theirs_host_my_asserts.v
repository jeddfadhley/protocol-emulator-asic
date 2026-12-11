/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

`include "ni_pad_chip.vh"

// The shipped uart_tx program, on the whole chip, twice. Nothing about its
// decisions is assumed.
//
// Both chips get the same host script, which is the real one (generated
// from sw/ by formal/prog/gen.py): reset, the configuration writes, TX
// high (PIN_SET), then enable and restart engine 0. After that the host
// pushes bytes into the TX FIFO at any clocks, as many as it likes, the
// same clocks for both chips, but each chip gets its OWN byte values. Every
// input pin is free per chip too.
//
// Claim: the two chips evaluate the same instruction on every clock and
// have the same pin opportunities (ni_pad_chip.vh). With the
// pad claim below (NI_HALF: a pad changes only at an opportunity), this says: the
// TX line's edges can only fall on the same half clocks for every byte
// value; the bytes decide only which of those edges happen. The FIFO
// levels the blocking PULL reads, and X, which `jmp x--` reads, are proven
// to agree, not assumed.
//
// With NI_HALF (as formal/ni_pad.sh runs it) both clock edges are modelled
// and the claim is also made on the pads themselves (NI_PAD_CLAIM in
// ni_pad_chip.vh): every pad and output enable of either chip changes only
// in a half clock and on a pin in the one Opp both chips share. Without
// NI_HALF (one step per clock) it is used for the reachability cover.
module ni_prog (
    input wire        clk_in,
    input wire        push_req_i, // the host pushes a byte now (same in both)
    input wire [7:0]  byte_a_i,   // the byte: any value, per chip
    input wire [7:0]  byte_b_i,
    input wire [7:0]  ui_a_i,
    input wire [7:0]  ui_b_i,
    input wire [7:0]  uio_a_i,
    input wire [7:0]  uio_b_i,
    input wire [15:0] pram_a_i,
    input wire [15:0] pram_b_i,
    input wire        miso_a_i,
    input wire        miso_b_i,
    input wire [`NI_XW-1:0] xf_a_i,   // v5 stage 3: the MAC's outputs, free per chip
    input wire [`NI_XW-1:0] xf_b_i
);
`ifdef NI_HALF
  reg clk = 1'b0;
  always @($global_clock) clk <= !clk;
`define NI_IN(N, W) reg [W-1:0] N; always @($global_clock) if (!clk) N <= N``_i;
`else
  wire clk = clk_in;
`define NI_IN(N, W) wire [W-1:0] N = N``_i;
`endif
  `NI_IN(push_req, 1)
  `NI_IN(byte_a, 8)
  `NI_IN(byte_b, 8)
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
`include "uart_tx.vh"

  // ---- the host script
  reg [5:0] cyc = 6'd0;
  `NI_POSEDGE if (cyc != 6'd63) cyc <= cyc + 6'd1;
  wire rst_n   = cyc != 6'd0;
  wire in_cfg  = cyc >= 6'd1 && cyc <= CFG_N;
  wire [19:0] cw = cfg(cyc[4:0] - 5'd1);
  wire set_tx  = cyc == CFG_N + 1;              // PIN_SET: TX (pin 8) high
  wire go      = cyc == CFG_N + 2;              // CTRL: EN0 | RESTART0
  wire started = cyc > CFG_N + 2;
  wire push    = started && push_req;

  wire        bus_we   = in_cfg || set_tx || go || push;
  wire        bus_re   = 1'b0;
  wire        bus_rc   = 1'b0;
  wire        bus_pre  = 1'b0;
  wire [6:0]  bus_addr = in_cfg ? {3'b100, cw[19:16]} : set_tx ? 7'h66 : go ? 7'h60 : 7'h4F;
  wire [15:0] wfix     = in_cfg ? cw[15:0] : set_tx ? 16'h0100 : 16'h0011;
  wire [15:0] wdata_a  = push ? {8'h00, byte_a} : wfix;
  wire [15:0] wdata_b  = push ? {8'h00, byte_b} : wfix;


  // v5: the instruction memory is a synchronous SRAM whose address register
  // takes the engine's next fetch address every clock (no host writes it
  // here); the word comes out a clock later. fq_a/fq_b are that register.
  reg [8:0] fq_a = 9'd0, fq_b = 9'd0;
  `NI_POSEDGE begin
    fq_a <= a_fetch0;
    fq_b <= b_fetch0;
  end
  `NI_CHIP(a, wdata_a, ui_a, uio_a, pram_a, miso_a, rom(fq_a), 16'h0000, 16'h0000, xf_a)
  `NI_CHIP(b, wdata_b, ui_b, uio_b, pram_b, miso_b, rom(fq_b), 16'h0000, 16'h0000, xf_b)

  always @(*) begin
    if (rst_n) begin
      assert (a_opp_pos == b_opp_pos);  // claim_opp_pos
      assert (a_opp_neg == b_opp_neg);  // claim_opp_neg
      assert (a_opp_oe == b_opp_oe);  // claim_opp_oe
      assert (a_ctrl == b_ctrl && a_restart == b_restart && a_step == b_step);  // h_ctrl
      assert (!a_ctrl2 && a_step[2] == 1'b0 && a_bank == 2'b00 && !a_ctrl[1] && a_step[1] == 1'b0);  // h_no_e2
      assert (a_ctrl2 == b_ctrl2 && a_bank == b_bank && a_imem_sel == b_imem_sel && a_freeze == b_freeze);  // h_ctrl2
      assert (a_dma0 == 16'h0 && b_dma0 == 16'h0 && a_dma1 == 16'h0 && b_dma1 == 16'h0);  // h_dma
      assert (a_e0_page == b_e0_page && a_e1_page == b_e1_page && a_e2_page == b_e2_page);  // h_pages
      assert (a_e0_clkdiv == b_e0_clkdiv);  // h_e0_clkdiv
      assert (a_e0_prog == b_e0_prog);  // h_e0_prog
      assert (a_e0_pinmap == b_e0_pinmap);  // h_e0_pinmap
      assert (a_e0_pincfg == b_e0_pincfg);  // h_e0_pincfg
      assert (a_e0_shiftcfg == b_e0_shiftcfg);  // h_e0_shiftcfg
      assert (a_e0_timeout == b_e0_timeout);  // h_e0_timeout
      assert (a_fetch0 == b_fetch0 && fq_a == fq_b);  // h_e0_fetch
      assert (a_e0_pc == b_e0_pc);  // h_e0_pc
      assert (a_e0_delay == b_e0_delay);  // h_e0_delay
      assert (a_e0_tick == b_e0_tick);  // h_e0_tick
      assert (a_e0_divcnt == b_e0_divcnt);  // h_e0_divcnt
      assert (a_e0_div_hit == b_e0_div_hit);  // h_e0_div_hit
      assert (a_e0_time_cnt == b_e0_time_cnt);  // h_e0_time_cnt
      assert (a_e0_to_cnt == b_e0_to_cnt);  // h_e0_to_cnt
      assert (a_e0_stalled == b_e0_stalled);  // h_e0_stalled
      assert (a_e0_wake == b_e0_wake);  // h_e0_wake
      assert (a_e0_annul == b_e0_annul);  // h_e0_annul
      assert (a_e0_trap == b_e0_trap);  // h_e0_trap
      assert (a_e0_done == b_e0_done);  // h_e0_done
      assert (a_e0_jump == b_e0_jump);  // h_e0_jump
      assert (a_e0_osr_cnt == b_e0_osr_cnt);  // h_e0_osr_cnt
      assert (a_e0_tx_count == b_e0_tx_count);  // h_e0_tx_count
      assert (a_e0_out_mask == b_e0_out_mask);  // h_e0_out_mask
      assert (a_e0_oe_mask == b_e0_oe_mask);  // h_e0_oe_mask
      if (a_e0_jump) assert (a_e0_jump_addr == b_e0_jump_addr);  // h_e0_jump_addr
      assert (a_ev0 == b_ev0);  // h_ev0
      assert (a_e0_annul == a_cn0 && b_e0_annul == b_cn0);  // h_cn0
      assert (a_e1_tick == b_e1_tick);  // h_e1_tick
      assert (a_e1_delay == b_e1_delay);  // h_e1_delay
      assert (a_e1_pc == b_e1_pc);  // h_e1_pc
      assert (a_e1_clkdiv == b_e1_clkdiv);  // h_e1_clkdiv
      assert (a_e1_divcnt == b_e1_divcnt);  // h_e1_divcnt
      assert (a_e1_div_hit == b_e1_div_hit);  // h_e1_div_hit
      assert (a_e1_pincfg == b_e1_pincfg);  // h_e1_pincfg
      assert (a_e1_pinmap == b_e1_pinmap);  // h_e1_pinmap
      assert (a_e1_prog == b_e1_prog);  // h_e1_prog
      assert (a_e1_annul == b_e1_annul);  // h_e1_annul
      assert (a_e1_wake == b_e1_wake);  // h_e1_wake
      assert (a_e1_shiftcfg == b_e1_shiftcfg);  // h_e1_shiftcfg
      assert (a_e2_tick == b_e2_tick);  // h_e2_tick
      assert (a_e2_delay == b_e2_delay);  // h_e2_delay
      assert (a_e2_pc == b_e2_pc);  // h_e2_pc
      assert (a_e2_clkdiv == b_e2_clkdiv);  // h_e2_clkdiv
      assert (a_e2_divcnt == b_e2_divcnt);  // h_e2_divcnt
      assert (a_e2_div_hit == b_e2_div_hit);  // h_e2_div_hit
      assert (a_e2_pincfg == b_e2_pincfg);  // h_e2_pincfg
      assert (a_e2_pinmap == b_e2_pinmap);  // h_e2_pinmap
      assert (a_e2_prog == b_e2_prog);  // h_e2_prog
      assert (a_e2_annul == b_e2_annul);  // h_e2_annul
      assert (a_e2_wake == b_e2_wake);  // h_e2_wake
      assert (a_e2_shiftcfg == b_e2_shiftcfg);  // h_e2_shiftcfg
      assert (a_e0_x == b_e0_x);  // h_e0_x
    end
  end
`ifdef NI_HALF
  reg [15:0] opp_pos_q, opp_neg_q, opp_oe_q;
  `NI_POSEDGE begin opp_pos_q <= a_opp_pos; opp_neg_q <= a_opp_neg; opp_oe_q <= a_opp_oe; end
  reg [14:0] pad_a_q, pad_b_q;
  reg [7:0]  oe_a_q, oe_b_q;
  reg [1:0]  f_half = 2'd0;
  always @($global_clock) begin
    pad_a_q <= a_pad; pad_b_q <= b_pad; oe_a_q <= a_uoe; oe_b_q <= b_uoe;
    if (f_half != 2'd3) f_half <= f_half + 2'd1;
  end
  wire [14:0] chg_a  = (a_pad ^ pad_a_q) & {7'h7f, a_uoe & oe_a_q};
  wire [14:0] chg_b  = (b_pad ^ pad_b_q) & {7'h7f, b_uoe & oe_b_q};
  wire [7:0]  chg_oe = (a_uoe ^ oe_a_q) | (b_uoe ^ oe_b_q);
  always @(*) begin
    if (f_half >= 2'd2) begin
      if (clk) begin
        assert (((chg_a | chg_b) & ~opp_pos_q[14:0]) == 15'h0);  // claim_pad_rise
        assert ((chg_oe & ~opp_oe_q[7:0]) == 8'h0);  // claim_oe_rise
      end else begin
        assert (((chg_a | chg_b) & ~opp_neg_q[14:0]) == 15'h0);  // claim_pad_fall
        assert (chg_oe == 8'h0);  // claim_oe_fall
        assert (a_pin_neg == a_pin_out && b_pin_neg == b_pin_out);  // h_pin_neg
      end
    end
  end
`endif
`ifdef NI_COVER
  reg [14:0] pq_a = 15'h0;
  reg st_q = 1'b0;
  `NI_POSEDGE begin pq_a <= a_pad; st_q <= started; end
  always @(*) cover (st_q && a_pad != pq_a);   // the program moves a pad
  always @(*) cover (started && a_pad != b_pad); // data reaches a pad
`endif
endmodule
