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
module ni_uart (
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
  // v5 pipe: the address the SRAM should hold, per pe_engine's fetch rule
  function [8:0] f_want(input iv, input [8:0] pc, input [15:0] prog, input [14:0] trap);
    reg [8:0] n;
    begin
      n = (pc == {trap[11:9], prog[15:10]}) ? {trap[14:12], prog[9:4]} : pc + 9'd1;
      if (!iv) n = pc;
      f_want = {n[8:6], n[5:0] + {prog[3:0], 2'b00}};
    end
  endfunction
  `NI_POSEDGE begin
    fq_a <= a_fetch0;
    fq_b <= b_fetch0;
  end
  `NI_CHIP(a, wdata_a, ui_a, uio_a, pram_a, miso_a, rom(fq_a), 16'h0000, 16'h0000, xf_a)
  `NI_CHIP(b, wdata_b, ui_b, uio_b, pram_b, miso_b, rom(fq_b), 16'h0000, 16'h0000, xf_b)

  wire [8:0] bottom_fa = f_want(1'b0, {a_e0_trap[14:12], a_e0_prog[9:4]}, a_e0_prog, a_e0_trap);
  wire [8:0] trap_fa = f_want(1'b0, a_e0_trap[8:0], a_e0_prog, a_e0_trap);
  always @(*) begin
    // from the end of reset on (both chips see the same writes, so this
    // also holds while the host is still configuring)
    if (rst_n) begin
      // configuration and control agree
      assert (a_ctrl == b_ctrl && a_restart == b_restart && a_step == b_step);
      assert (a_e0_clkdiv == b_e0_clkdiv && a_e0_prog == b_e0_prog);
      assert (a_e0_pinmap == b_e0_pinmap && a_e0_pincfg == b_e0_pincfg);
      assert (a_e0_shiftcfg == b_e0_shiftcfg && a_e0_timeout == b_e0_timeout);
      // the state that timing depends on agrees
      assert (a_fetch0 == b_fetch0 && a_e0_pc == b_e0_pc && a_e0_delay == b_e0_delay);
      assert (fq_a == fq_b);
      assert (a_e0_tick == b_e0_tick && a_e0_divcnt == b_e0_divcnt && a_e0_div_hit == b_e0_div_hit);
      assert (a_e0_time_cnt == b_e0_time_cnt && a_e0_to_cnt == b_e0_to_cnt);
      assert (a_e0_stalled == b_e0_stalled && a_e0_wake == b_e0_wake && a_e0_annul == b_e0_annul);
      assert (a_e0_x == b_e0_x);                         // the bit counter
      // v5: the armed page, the trap/wrap register and a jump's target
      assert (a_e0_page == b_e0_page && a_e0_trap == b_e0_trap);
      assert (a_e1_page == b_e1_page && a_e2_page == b_e2_page);
      if (a_e0_jump) assert (a_e0_jump_addr == b_e0_jump_addr);
      assert (a_dma0 == 16'h0 && b_dma0 == 16'h0);       // no DMA is set up
      assert (a_dma1 == 16'h0 && b_dma1 == 16'h0);
      assert (a_e0_osr_cnt == b_e0_osr_cnt && a_e0_tx_count == b_e0_tx_count);
      // engine 1 is never enabled; it must not differ either
      assert (a_e1_tick == b_e1_tick && a_e1_delay == b_e1_delay && a_e1_pc == b_e1_pc);
      assert (a_e1_clkdiv == b_e1_clkdiv && a_e1_divcnt == b_e1_divcnt && a_e1_div_hit == b_e1_div_hit);
      assert (a_e1_pincfg == b_e1_pincfg && a_e1_pinmap == b_e1_pinmap && a_e1_prog == b_e1_prog);
      assert (a_e1_annul == b_e1_annul && a_e1_wake == b_e1_wake && a_e1_shiftcfg == b_e1_shiftcfg);
      // v5 stage 4: nor is engine 2 (the script never writes CTRL2 or BANK)
      assert (!a_ctrl2 && !a_ctrl[1] && a_step[2:1] == 2'b00 && a_bank == 2'b00);
      assert (a_e2_tick == b_e2_tick && a_e2_delay == b_e2_delay && a_e2_pc == b_e2_pc);
      assert (a_e2_clkdiv == b_e2_clkdiv && a_e2_divcnt == b_e2_divcnt && a_e2_div_hit == b_e2_div_hit);
      assert (a_e2_pincfg == b_e2_pincfg && a_e2_pinmap == b_e2_pinmap && a_e2_prog == b_e2_prog);
      assert (a_e2_annul == b_e2_annul && a_e2_wake == b_e2_wake && a_e2_shiftcfg == b_e2_shiftcfg);
      assert (a_ctrl2 == b_ctrl2 && a_bank == b_bank && a_imem_sel == b_imem_sel && a_freeze == b_freeze);
      assert (a_e0_done == b_e0_done && a_e0_jump == b_e0_jump);
      // v5 pipe: the instruction registers agree
      assert (a_e0_iv == b_e0_iv && a_e1_iv == b_e1_iv && a_e2_iv == b_e2_iv);
      if (a_e0_iv) assert (a_e0_iq == b_e0_iq);
      // ...and hold the program's word at ORIGIN + PC (pe_engine proves iq
      // is the word read for that address): an inductive invariant
      if (a_e0_iv) assert (a_e0_iq == rom(f_want(1'b0, a_e0_pc, a_e0_prog, a_e0_trap)));
      if (b_e0_iv) assert (b_e0_iq == rom(f_want(1'b0, b_e0_pc, b_e0_prog, b_e0_trap)));
      // The single read port fills one vector at a time, before execution.
      // Only a retired PAGE (including an annulled one) sets page_prefix.
      assert (!(a_e0_trap_fill && a_e0_bottom_fill));
      if (a_e0_trap_fill || a_e0_bottom_fill) assert (!a_e0_iv);
      if (a_e0_page[3]) assert (a_e0_page_prefix);
      // Outside the vector fills, SRAM supplies the sequential successor
      // while the execute register is full, or PC's own word during refill.
      assert (fq_a == (a_e0_trap_fill ? trap_fa : a_e0_bottom_fill ? bottom_fa :
                       f_want(a_e0_iv, a_e0_pc, a_e0_prog, a_e0_trap)));
      assert (a_e0_trap_fill == b_e0_trap_fill && a_e1_trap_fill == b_e1_trap_fill &&
              a_e2_trap_fill == b_e2_trap_fill);
      if (!a_e0_trap_fill) assert (a_e0_trap_iq == rom(trap_fa) && b_e0_trap_iq == rom(trap_fa));
      if (!a_e1_trap_fill) assert (a_e1_trap_iq == 16'h0 && b_e1_trap_iq == 16'h0);
      if (!a_e2_trap_fill) assert (a_e2_trap_iq == 16'h0 && b_e2_trap_iq == 16'h0);
      assert (a_e0_bottom_fill == b_e0_bottom_fill && a_e1_bottom_fill == b_e1_bottom_fill &&
              a_e2_bottom_fill == b_e2_bottom_fill);
      assert (a_e0_page_prefix == b_e0_page_prefix && a_e1_page_prefix == b_e1_page_prefix &&
              a_e2_page_prefix == b_e2_page_prefix);
      if (!a_e0_trap_fill && !a_e0_bottom_fill)
        assert (a_e0_bottom_iq == rom(bottom_fa) && b_e0_bottom_iq == rom(bottom_fa));
      if (!a_e1_trap_fill && !a_e1_bottom_fill) assert (a_e1_bottom_iq == 0 && b_e1_bottom_iq == 0);
      if (!a_e2_trap_fill && !a_e2_bottom_fill) assert (a_e2_bottom_iq == 0 && b_e2_bottom_iq == 0);
      if (a_e1_iv) assert (a_e1_iq == 16'h0000 && b_e1_iq == 16'h0000);
      if (a_e2_iv) assert (a_e2_iq == 16'h0000 && b_e2_iq == 16'h0000);
      // THE CLAIM: the same opportunities on every clock, and (no SKIP in
      // uart_tx) the very same pin writes
      assert (a_ev0 == b_ev0);
      assert (a_opp_pos == b_opp_pos && a_opp_neg == b_opp_neg && a_opp_oe == b_opp_oe);
      assert (a_e0_out_mask == b_e0_out_mask && a_e0_oe_mask == b_e0_oe_mask);
      // ISA cancellation (no SKIP in uart_tx, so never)
      assert (a_e0_annul == a_cn0 && b_e0_annul == b_cn0);
    end
  end

`ifdef NI_HALF
  `NI_PAD_CLAIM
`endif

  // not vacuous: a byte is pushed and the blocking PULL takes it (the
  // frame itself is checked bit by bit in formal/prog/uart_tx_spec.v)
  reg pushed = 1'b0;
  `NI_POSEDGE if (push) pushed <= 1'b1;
  always @(*) cover (pushed && a_e0_pc == 9'd1 && a_ev0);
endmodule
