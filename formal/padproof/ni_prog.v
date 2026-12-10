/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

`include "ni_pad_chip.vh"

// One shipped program, on the whole chip top level, twice: the uart_tx
// proof (formal/ni_uart.v) made generic. formal/padproof/run.py writes the
// program and its configuration into build/prog.vh (formal/padproof/gen.py)
// and runs this harness for each program the timing tool does not flag.
//
// Both chips get the same host script: reset, the program's configuration
// writes (with the pin layout and the SHIFT timing fields the timing tool
// uses for it), then CTRL: enable and restart engine 0. Configuration bits
// the tool leaves open (CLKDIV, TIMEOUT, CRCPOLY, and X, Y, CRC unless the
// program's configuration fixes them) are any value, the same in both
// chips. After the start, on every clock the host may (the same choice and
// the same clock in both chips):
//   - push a word into engine 0's TX FIFO: the word is any value, PER CHIP;
//   - pop engine 0's RX FIFO (load and commit);
//   - write FLAGS, FLAG_SET or FLAG_CLR, the same value in both chips.
// Every input pin is free PER CHIP, except that on a clock where engine 0
// evaluates a WAIT on a pin (or a WAIT whose armed WAKE condition is a
// pin), that pin has the same level in both chips: the timing tool's
// premise (docs/timing-table.md, "the same levels on the pins that waits
// read"). Pins read by `in`, `mov`, `jmp pin` and `skip` stay free per
// chip: they are data. The packet RAM, MISO and the MAC and line decoders'
// outputs are free per chip, as in theorem P.
//
// THE CLAIM (never assumed, never dropped): from the end of reset on, both
// chips evaluate an instruction on the same clocks, their pin
// opportunities Opp (ni_pad_chip.vh) are equal on every clock, and
// (NI_PAD_CLAIM, half-clock steps) every pad and output enable of either
// chip changes only in a half clock and on a pin in that one Opp. So the
// set of half clocks at which any pad can change is the same for every
// value of the data; the data only chooses whether an edge occurs.
//
// Lines tagged //@name are helper assertions: invariants that make the
// claim inductive. run.py drops a helper whose base case fails (the state
// it names depends on the data, which does not by itself move an edge) and
// reports which helpers the proof used. Lines tagged //@claim are the claim.
module ni_prog (
    input wire        clk_in,
    input wire [2:0]  hop_i,      // host operation this clock (the same in both)
    input wire [15:0] hval_i,     // flag value / free configuration bits (the same in both)
    input wire [15:0] word_a_i,   // a TX FIFO word: any value, per chip
    input wire [15:0] word_b_i,
    input wire [7:0]  ui_a_i,
    input wire [7:0]  ui_b_i,
    input wire [7:0]  uio_a_i,
    input wire [7:0]  uio_b_i,
    input wire [15:0] pram_a_i,
    input wire [15:0] pram_b_i,
    input wire        miso_a_i,
    input wire        miso_b_i,
    input wire [`NI_XW-1:0] xf_a_i,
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
  `NI_IN(hop, 3)
  `NI_IN(hval, 16)
  `NI_IN(word_a, 16)
  `NI_IN(word_b, 16)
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
`include "prog.vh"

  // ---- the host script
  reg [5:0] cyc = 6'd0;
  `NI_POSEDGE if (cyc != 6'd63) cyc <= cyc + 6'd1;
  wire rst_n   = cyc != 6'd0;
  wire in_cfg  = cyc >= 6'd1 && cyc <= CFG_N;
  wire [4:0]  ci = cyc[4:0] - 5'd1;
  wire [19:0] cw = cfg(ci);
  wire [15:0] cm = cfgm(ci);
  wire go      = cyc == CFG_N + 1;              // CTRL: EN0 | RESTART0
  wire started = cyc > CFG_N + 1;
  wire push    = started && hop == 3'd1;        // TX FIFO word, per chip
  wire load    = started && hop == 3'd2;        // RX FIFO: load the word...
  wire commit  = started && hop == 3'd3;        // ...and pop it
  wire fl_w    = started && hop == 3'd4;        // FLAGS
  wire fl_s    = started && hop == 3'd5;        // FLAG_SET
  wire fl_c    = started && hop == 3'd6;        // FLAG_CLR

  wire        bus_we   = in_cfg || go || push || fl_w || fl_s || fl_c;
  wire        bus_re   = load;
  wire        bus_rc   = commit;
  wire        bus_pre  = 1'b0;
  wire [6:0]  bus_addr = in_cfg ? {3'b100, cw[19:16]} : go ? 7'h60 :
                         fl_w ? 7'h61 : fl_s ? 7'h6C : fl_c ? 7'h6D : 7'h4F;
  wire [15:0] wfix     = in_cfg ? ((cw[15:0] & ~cm) | (hval & cm)) : go ? 16'h0011 : hval;
  wire [15:0] wdata_a  = push ? word_a : wfix;
  wire [15:0] wdata_b  = push ? word_b : wfix;

  // the instruction SRAM's address register (as in ni_uart.v)
  reg [8:0] fq_a = 9'd0, fq_b = 9'd0;
  `NI_POSEDGE begin
    fq_a <= a_fetch0;
    fq_b <= b_fetch0;
  end
  wire [15:0] ia = rom(fq_a);
  wire [15:0] ib = rom(fq_b);
  `NI_CHIP(a, wdata_a, ui_a, uio_a, pram_a, miso_a, ia, 16'h0000, 16'h0000, xf_a)
  `NI_CHIP(b, wdata_b, ui_b, uio_b, pram_b, miso_b, ib, 16'h0000, 16'h0000, xf_b)

  // ---- the environment: the pin a WAIT reads (isa.md: WAIT sources)
  function [3:0] wpin(input [15:0] i, input [3:0] in_base);
    case (i[6:5])
      2'd0:    wpin = i[3:0];
      2'd1:    wpin = i[3:0] + in_base;
      2'd3:    wpin = {1'b0, i[2:0]} + in_base;
      default: wpin = 4'd0;
    endcase
  endfunction
  wire a_wait = a_ev0 && ia[15:13] == 3'd1;
  wire b_wait = b_ev0 && ib[15:13] == 3'd1;
  wire [3:0] a_wp = wpin(ia, a_e0_pinmap[15:12]);
  wire [3:0] b_wp = wpin(ib, b_e0_pinmap[15:12]);
  wire [3:0] jpin = a_e0_pincfg[15:12];
  always @(*) begin
    if (a_wait && ia[6:5] != 2'd2) assume (a_e0_pin_in[a_wp] == b_e0_pin_in[a_wp]);
    if (b_wait && ib[6:5] != 2'd2) assume (a_e0_pin_in[b_wp] == b_e0_pin_in[b_wp]);
    if ((a_wait && a_e0_wake[5] && a_e0_wake[3:0] == 4'd6) ||
        (b_wait && b_e0_wake[5] && b_e0_wake[3:0] == 4'd6))
      assume (a_e0_pin_in[jpin] == b_e0_pin_in[jpin]);
  end

  always @(*) begin
    if (rst_n) begin
      assert (a_ev0 == b_ev0);                                                    //@claim
      assert (a_opp_pos == b_opp_pos && a_opp_neg == b_opp_neg && a_opp_oe == b_opp_oe); //@claim
      // configuration and control
      assert (a_ctrl == b_ctrl && a_restart == b_restart && a_step == b_step);   //@cfg
      assert (a_e0_clkdiv == b_e0_clkdiv && a_e0_prog == b_e0_prog);             //@cfg
      assert (a_e0_pinmap == b_e0_pinmap && a_e0_pincfg == b_e0_pincfg);         //@cfg
      assert (a_e0_shiftcfg == b_e0_shiftcfg && a_e0_timeout == b_e0_timeout);   //@cfg
      assert (a_e0_trap == b_e0_trap);                                           //@cfg
      // engines 1 and 2 never run; no DMA, BANK, CTRL2 or IMEM_SEL
      assert (a_dma0 == 16'h0 && b_dma0 == 16'h0 && a_dma1 == 16'h0 && b_dma1 == 16'h0); //@static
      assert (!a_ctrl2 && !a_ctrl[1] && a_step[2:1] == 2'b00 && a_bank == 2'b00); //@static
      assert (a_ctrl2 == b_ctrl2 && a_bank == b_bank && a_imem_sel == b_imem_sel && a_freeze == b_freeze); //@static
      assert (a_e1_tick == b_e1_tick && a_e1_delay == b_e1_delay && a_e1_pc == b_e1_pc); //@static
      assert (a_e1_clkdiv == b_e1_clkdiv && a_e1_divcnt == b_e1_divcnt && a_e1_div_hit == b_e1_div_hit); //@static
      assert (a_e1_pincfg == b_e1_pincfg && a_e1_pinmap == b_e1_pinmap && a_e1_prog == b_e1_prog); //@static
      assert (a_e1_annul == b_e1_annul && a_e1_wake == b_e1_wake && a_e1_shiftcfg == b_e1_shiftcfg); //@static
      assert (a_e2_tick == b_e2_tick && a_e2_delay == b_e2_delay && a_e2_pc == b_e2_pc); //@static
      assert (a_e2_clkdiv == b_e2_clkdiv && a_e2_divcnt == b_e2_divcnt && a_e2_div_hit == b_e2_div_hit); //@static
      assert (a_e2_pincfg == b_e2_pincfg && a_e2_pinmap == b_e2_pinmap && a_e2_prog == b_e2_prog); //@static
      assert (a_e2_annul == b_e2_annul && a_e2_wake == b_e2_wake && a_e2_shiftcfg == b_e2_shiftcfg); //@static
      assert (a_e1_page == b_e1_page && a_e2_page == b_e2_page);                 //@static
      // engine 0's control state
      assert (a_fetch0 == b_fetch0 && fq_a == fq_b && a_e0_pc == b_e0_pc);      //@pc
      assert (a_e0_page == b_e0_page && a_e0_jump == b_e0_jump);                //@pc
      if (a_e0_jump) assert (a_e0_jump_addr == b_e0_jump_addr);                 //@pc
      assert (a_e0_delay == b_e0_delay);                                         //@delay
      assert (a_e0_tick == b_e0_tick && a_e0_divcnt == b_e0_divcnt && a_e0_div_hit == b_e0_div_hit); //@tick
      assert (a_e0_time_cnt == b_e0_time_cnt);                                   //@time
      assert (a_e0_to_cnt == b_e0_to_cnt);                                       //@to
      assert (a_e0_stalled == b_e0_stalled);                                     //@stall
      assert (a_e0_wake == b_e0_wake);                                           //@wake
      assert (a_e0_armed == b_e0_armed && a_e0_edge_lvl == b_e0_edge_lvl && a_e0_edge_sel == b_e0_edge_sel); //@edge
      assert (a_e0_done == b_e0_done && a_e0_trapped == b_e0_trapped);           //@done
      assert (a_e0_annul == a_cn0 && b_e0_annul == b_cn0);                       //@annul
      assert (a_cn0 == b_cn0);                                                   //@cn
      assert (a_e0_osr_cnt == b_e0_osr_cnt);                                     //@osrc
      assert (a_e0_isr_cnt == b_e0_isr_cnt);                                     //@isrc
      assert (a_e0_tx_count == b_e0_tx_count);                                   //@txc
      assert (a_e0_rx_count == b_e0_rx_count);                                   //@rxc
      assert (a_flags == b_flags);                                               //@flags
      assert (a_e0_x == b_e0_x);                                                 //@x
      assert (a_e0_y == b_e0_y);                                                 //@y
      assert (a_e0_out_mask == b_e0_out_mask && a_e0_oe_mask == b_e0_oe_mask);   //@masks
    end
  end

`ifdef NI_HALF
  `NI_PAD_CLAIM                                                                 //@claim
`endif

  // not vacuous (one step per clock, run.py's cover): after the start,
  // engine 0 drives a pad (it changes in chip a) on some clock
  reg [14:0] pad_q = 15'h0;
  reg        live = 1'b0;
  `NI_POSEDGE begin
    pad_q <= a_pad;
    live  <= started;
  end
  always @(*) if (live) cover (((a_pad ^ pad_q) & {7'h7f, a_uoe}) != 15'h0);
endmodule
