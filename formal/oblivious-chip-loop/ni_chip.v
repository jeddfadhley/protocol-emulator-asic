/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// Theorem T at chip level with the pad loop (step B3): the taint rule is
// sound for every program on the whole chip, with LOOPBACK, the physical uio
// pad loop, board wires from an output pad back to its input pad, and the
// three line decoders (pe_line) in place.
//
// As step B2 (formal/oblivious-chip/ni_chip.v), with these changes:
//  - the line decoders are the RTL (no longer cut); each engine's pins 12-14
//    are the decoder's outputs while LINECFG.EN is set, as pe_core builds them
//  - LOOPBACK may be on (pe_core: pins 8-15 read PIN_OUT, pins 0-7 read
//    PIN_OUT where PIN_OE is set and 1 elsewhere)
//  - the physical pad loop: a uio pad (pins 0-7) whose output enable is set
//    reads its own level back (uio_in = uio_out); the outside level counts
//    only while the pad is not driven
//  - board wires: on the pins in `board` (8-14), the board connects the
//    output pad uo_out[k-8] to the input pad ui_in[k-8], so pin k reads its
//    own output; pins 0-14 have both pads, pin 15 has no output pad
//  - the rule's loop-back mask fbmask (B1's) is a free constant, no longer 0,
//    so the rule's three pin-feedback lines ([R:FB-OUT], [R:FB-MOV],
//    [R:FB-DIFF]) take part
// The pad level a rising edge samples is, in the clock check, the pad AND-OR
// of pe_core with pin_neg = PIN_OUT (what the falling-edge flip-flop holds in
// the second half of every clock); in the half check it is the pad itself.
//
// Cut into free inputs (as B2): the SPI slave's bus outputs (the host's
// command stream), the three instruction memories' read data (the program:
// one free word per engine per clock, shared by both copies), the packet
// RAM's read data (free per copy) and the shared MAC's outputs (free per
// copy; the rule keeps mput/mget out).
//
// Free constants: a taint set per engine (tx[e], ty[e], tcrc[e], tisr[e]),
// the environment mask envmask (pins 0-15 whose outside level is the same in
// both runs), the loop-back mask fbmask (pins whose engine input may show the
// chip's own output), the board wires board (pins 8-14) and lenv[e] (engine
// e's line decoder reads only environment pins).
//
// ASSUME:
//   [A:RULE-E0..2]  every word engine e evaluates passes rule.vh for its own
//                   taint set and fbmask, twice: with envmask, and with
//                   engine e's own view env_e (envmask without pins 12-14
//                   unless lenv[e]: there the engine may read its decoder)
//   [A:ENV]         the outside level of every envmask pad is the same in
//                   both runs
//   [A:STRAP]       the strap pin ui_in[7] is the same during reset
//   [A:FB-PAD]      fbmask holds pins 0-7 (their pads always read back)
//   [A:FB-BOARD]    board wires only on fbmask pins
//   [A:FB-LB]       a CTRL write sets LOOPBACK only if fbmask is all 16 pins
//   [A:LINE-SRC]    while lenv[e], line decoder e's RX_PIN (and RX_PIN + 1
//                   with SE0 detection on) are envmask pins, at every clock
//   [A:HOST-PIN]    host writes to PIN_OUT, PIN_OE, PIN_SET, PIN_CLR carry the
//                   same bits on envmask pins in fbmask
//   the host: ONE command stream (the bus strobes and addresses are shared);
//   write data is equal except where it is data:
//   [A:HOST-CTRL]   core registers 0x60-0x7F, except the pin registers
//                   (PIN_OUT, PIN_OE, PIN_SET, PIN_CLR), RAM_ADDR and
//                   RAM_DATA, and the two groups below
//   [A:HOST-FLAGS]  FLAGS, FLAG_SET, FLAG_CLR
//   [A:HOST-DMA]    the DMA channel registers (DMA0, DMA1, DMAn_ADDR, DMAn_COUNT)
//   [A:HOST-CFG], [A:HOST-CRC], [A:HOST-X], [A:HOST-Y]  each engine's block,
//                   as in Theorem T (formal/oblivious-all/ni_taint.v); offsets
//                   0-7 include the line decoder's registers (BANK.EXT 0-3)
//   untagged: the run starts in reset.
// Free per copy: outside levels of pads outside envmask (and of driven uio
// pads, which the chip does not read), host writes to the pin registers
// outside envmask & fbmask, RAM_ADDR, RAM_DATA, the FIFO ports and X, Y, CRC
// of an engine whose T holds them, the program-memory write data, the packet
// RAM's words, the MAC's outputs.
//
// ASSERT, every clock after reset, unbounded (k-induction), every one proved
// and none assumed:
//   [S:CORE]  as B2 (CTRL, CTRL2, BANK, IMEM_SEL, IMEM_PAGE, control pulses,
//             freezes, fetch addresses, FLAGS, DMA state and strobes);
//             [S:SYNC] the synchroniser's two stages equal on envmask pins;
//             [S:LB] LOOPBACK on only with fbmask all 16 pins
//   [S:LOOP]  on envmask pins in fbmask: PIN_OUT, PIN_OE, the late mask, the
//             two rising-edge pad flip-flops (and in the half check the
//             falling-edge one) equal in both chips
//   [S:LINE]  each line decoder's configuration equal; with lenv[e], its
//             whole state equal
//   [S:E0..2] engine e: as B2, and THE CLAIM at engine level: equal pin
//             write masks (value, direction, side-set, late) and flag set and
//             clear requests
//   [S:PAD]   (NI_HALF) THE CLAIM at the pads, as B2
// So data cannot move a pad change, or a flag change, to another clock (or
// half clock); it can only change the value written.
//
// Run by run.sh; negative controls in controls.sh; pre-registered in
// PRENOTE-*.md beside this file.
module ni_chip (
    input wire        clk_in,
    input wire        rst_n_i,
    // the host's command stream: one access pattern, write data per copy
    input wire        bus_we_i,
    input wire        bus_re_i,
    input wire        bus_rc_i,
    input wire        bus_pre_i,
    input wire [6:0]  bus_addr_i,
    input wire [15:0] wdata_a_i,
    input wire [15:0] wdata_b_i,
    // the program: the word each engine fetches, the same in both copies
    input wire [15:0] instr0_i,
    input wire [15:0] instr1_i,
    input wire [15:0] instr2_i,
    // free per copy: the outside level of each input pad
    input wire [7:0]  ui_a_i,
    input wire [7:0]  ui_b_i,
    input wire [7:0]  uio_a_i,
    input wire [7:0]  uio_b_i,
    input wire [15:0] pram_a_i,
    input wire [15:0] pram_b_i,
    input wire        miso_a_i,
    input wire        miso_b_i,
    input wire [87:0] mac_a_i,      // q, busy, owner, en, acc, req, we, addr, wdata
    input wire [87:0] mac_b_i
);

`ifdef NI_HALF
  // Both edges (as formal/ni_pad.v): one solver step per half clock; the
  // chip is tt_ch; inputs are held for a whole clock, from just after a
  // rising edge to just after the next, as the RTL's own inputs are (the bus
  // and the memories' read data come from rising-edge flip-flops; input pads
  // reach only the synchroniser's rising-edge flip-flops).
  reg clk = 1'b0;
  always @($global_clock) clk <= !clk;
`define NC_IN(N, W) reg [W-1:0] N; always @($global_clock) if (!clk) N <= N``_i;
`define NC_TT tt_ch
`define NC_PH .ni_rise(!clk), .ni_fall(clk),
`define NC_POSEDGE always @($global_clock) if (!clk)
`else
  wire clk = clk_in;
`define NC_IN(N, W) wire [W-1:0] N = N``_i;
`ifdef NC_RDATA
`define NC_TT tt_cr
`else
`define NC_TT tt_c
`endif
`define NC_PH
`define NC_POSEDGE always @(posedge clk)
`endif
  `NC_IN(rst_n, 1)
  `NC_IN(bus_we, 1)
  `NC_IN(bus_re, 1)
  `NC_IN(bus_rc, 1)
  `NC_IN(bus_pre, 1)
  `NC_IN(bus_addr, 7)
  `NC_IN(wdata_a, 16)
  `NC_IN(wdata_b, 16)
  `NC_IN(instr0, 16)
  `NC_IN(instr1, 16)
  `NC_IN(instr2, 16)
  `NC_IN(ui_a, 8)
  `NC_IN(ui_b, 8)
  `NC_IN(uio_a, 8)
  `NC_IN(uio_b, 8)
  `NC_IN(pram_a, 16)
  `NC_IN(pram_b, 16)
  `NC_IN(miso_a, 1)
  `NC_IN(miso_b, 1)
  `NC_IN(mac_a, 88)
  `NC_IN(mac_b, 88)

  (* anyconst *) reg [2:0]  tx;
  (* anyconst *) reg [2:0]  ty;
  (* anyconst *) reg [2:0]  tcrc;
  (* anyconst *) reg [2:0]  tisr;
  (* anyconst *) reg [15:0] envmask;
  (* anyconst *) reg [15:0] fbmask;
  (* anyconst *) reg [6:0]  board;
  (* anyconst *) reg [2:0]  lenv;

  // ---------------------------------------------------------------- chips
`define NC_ENG_WIRES(C, E) \
  wire        C``_e``E``_tick, C``_e``E``_done, C``_e``E``_trapped, C``_e``E``_jump, C``_e``E``_annul; \
  wire        C``_e``E``_div_hit, C``_e``E``_stalled, C``_e``E``_armed, C``_e``E``_edge_lvl, C``_e``E``_pop_armed; \
  wire [4:0]  C``_e``E``_delay, C``_e``E``_osr_cnt, C``_e``E``_isr_cnt, C``_e``E``_edge_sel; \
  wire [8:0]  C``_e``E``_jump_addr, C``_e``E``_pc; \
  wire [14:0] C``_e``E``_trap; \
  wire [5:0]  C``_e``E``_wake; \
  wire [3:0]  C``_e``E``_page; \
  wire [15:0] C``_e``E``_time_cnt, C``_e``E``_to_cnt, C``_e``E``_divcnt, C``_e``E``_clkdiv; \
  wire [15:0] C``_e``E``_prog, C``_e``E``_pinmap, C``_e``E``_pincfg, C``_e``E``_timeout, C``_e``E``_shiftcfg; \
  wire [15:0] C``_e``E``_smask, C``_e``E``_x, C``_e``E``_y, C``_e``E``_osr, C``_e``E``_isr; \
  wire [15:0] C``_e``E``_crc, C``_e``E``_crc_x, C``_e``E``_crcpoly, C``_e``E``_crcpoly_x; \
  wire [15:0] C``_e``E``_out_mask, C``_e``E``_late_val, C``_e``E``_oe_mask; \
  wire [7:0]  C``_e``E``_flag_set, C``_e``E``_flag_clr; \
  wire [2:0]  C``_e``E``_tx_count, C``_e``E``_rx_count; \
  wire        C``_ev``E = C``_e``E``_tick && C``_e``E``_delay == 5'd0;

`define NC_ENG_PORTS(C, E) \
  .e``E``_tick(C``_e``E``_tick), .e``E``_delay(C``_e``E``_delay), .e``E``_done(C``_e``E``_done), \
  .e``E``_trapped(C``_e``E``_trapped), .e``E``_jump(C``_e``E``_jump), .e``E``_jump_addr(C``_e``E``_jump_addr), \
  .e``E``_annul(C``_e``E``_annul), .e``E``_pc(C``_e``E``_pc), .e``E``_page(C``_e``E``_page), \
  .e``E``_time_cnt(C``_e``E``_time_cnt), .e``E``_to_cnt(C``_e``E``_to_cnt), .e``E``_divcnt(C``_e``E``_divcnt), \
  .e``E``_div_hit(C``_e``E``_div_hit), .e``E``_stalled(C``_e``E``_stalled), .e``E``_clkdiv(C``_e``E``_clkdiv), \
  .e``E``_prog(C``_e``E``_prog), .e``E``_pinmap(C``_e``E``_pinmap), .e``E``_pincfg(C``_e``E``_pincfg), \
  .e``E``_shiftcfg(C``_e``E``_shiftcfg), .e``E``_timeout(C``_e``E``_timeout), .e``E``_trap(C``_e``E``_trap), \
  .e``E``_smask(C``_e``E``_smask), .e``E``_wake(C``_e``E``_wake), .e``E``_armed(C``_e``E``_armed), \
  .e``E``_edge_lvl(C``_e``E``_edge_lvl), .e``E``_edge_sel(C``_e``E``_edge_sel), \
  .e``E``_x(C``_e``E``_x), .e``E``_y(C``_e``E``_y), .e``E``_osr(C``_e``E``_osr), .e``E``_isr(C``_e``E``_isr), \
  .e``E``_osr_cnt(C``_e``E``_osr_cnt), .e``E``_isr_cnt(C``_e``E``_isr_cnt), \
  .e``E``_tx_count(C``_e``E``_tx_count), .e``E``_rx_count(C``_e``E``_rx_count), \
  .e``E``_crc(C``_e``E``_crc), .e``E``_crc_x(C``_e``E``_crc_x), .e``E``_crcpoly(C``_e``E``_crcpoly), \
  .e``E``_crcpoly_x(C``_e``E``_crcpoly_x), .e``E``_pop_armed(C``_e``E``_pop_armed), \
  .e``E``_out_mask(C``_e``E``_out_mask), .e``E``_late_val(C``_e``E``_late_val), \
  .e``E``_oe_mask(C``_e``E``_oe_mask), .e``E``_flag_set(C``_e``E``_flag_set), .e``E``_flag_clr(C``_e``E``_flag_clr)

`ifdef NC_RDATA
`define NC_RD(C) .bus_rdata(C``_rdata),
`else
`define NC_RD(C)
`endif

`define NC_LINE_WIRES(C, E) \
  wire [13:0] C``_l``E``_cfg; wire [15:0] C``_l``E``_bitinc, C``_l``E``_phase; wire [7:0] C``_l``E``_sample_at; \
  wire [2:0]  C``_l``E``_stat, C``_l``E``_run_len, C``_lrx``E; wire [3:0] C``_l``E``_quiet; \
  wire        C``_l``E``_prev_in, C``_l``E``_prev_lvl, C``_l``E``_man_lvl, C``_l``E``_man_pending, C``_l``E``_man_valid; \
  wire        C``_l``E``_man_due, C``_l``E``_man_start, C``_l``E``_man_hunt, C``_l``E``_seen, C``_l``E``_unlocked; \
  wire        C``_l``E``_run_val, C``_l``E``_stuff_pend, C``_l``E``_hold, C``_l``E``_rx_bit, C``_l``E``_rx_clk; \
  wire        C``_l``E``_rx_evt, C``_len``E; \
  wire [94:0] C``_lst``E = {C``_l``E``_cfg, C``_l``E``_bitinc, C``_l``E``_phase, C``_l``E``_sample_at, C``_l``E``_stat, \
      C``_l``E``_run_len, C``_l``E``_quiet, C``_l``E``_prev_in, C``_l``E``_prev_lvl, C``_l``E``_man_lvl, \
      C``_l``E``_man_pending, C``_l``E``_man_valid, C``_l``E``_man_due, C``_l``E``_man_start, C``_l``E``_man_hunt, \
      C``_l``E``_seen, C``_l``E``_unlocked, C``_l``E``_run_val, C``_l``E``_stuff_pend, C``_l``E``_hold, \
      C``_l``E``_rx_bit, C``_l``E``_rx_clk, C``_l``E``_rx_evt};

`define NC_LINE_PORTS(C, E) \
  .l``E``_cfg(C``_l``E``_cfg), .l``E``_bitinc(C``_l``E``_bitinc), .l``E``_sample_at(C``_l``E``_sample_at), \
  .l``E``_stat(C``_l``E``_stat), .l``E``_phase(C``_l``E``_phase), .l``E``_prev_in(C``_l``E``_prev_in), \
  .l``E``_prev_lvl(C``_l``E``_prev_lvl), .l``E``_man_lvl(C``_l``E``_man_lvl), .l``E``_man_pending(C``_l``E``_man_pending), \
  .l``E``_man_valid(C``_l``E``_man_valid), .l``E``_man_due(C``_l``E``_man_due), .l``E``_man_start(C``_l``E``_man_start), \
  .l``E``_man_hunt(C``_l``E``_man_hunt), .l``E``_seen(C``_l``E``_seen), .l``E``_unlocked(C``_l``E``_unlocked), \
  .l``E``_quiet(C``_l``E``_quiet), .l``E``_run_val(C``_l``E``_run_val), .l``E``_stuff_pend(C``_l``E``_stuff_pend), \
  .l``E``_hold(C``_l``E``_hold), .l``E``_run_len(C``_l``E``_run_len), .l``E``_rx_bit(C``_l``E``_rx_bit), \
  .l``E``_rx_clk(C``_l``E``_rx_clk), .l``E``_rx_evt(C``_l``E``_rx_evt), .c_len``E(C``_len``E), .c_lrx``E(C``_lrx``E)

`define NC_CHIP(C) \
  `NC_ENG_WIRES(C, 0) \
  `NC_ENG_WIRES(C, 1) \
  `NC_ENG_WIRES(C, 2) \
  `NC_LINE_WIRES(C, 0) \
  `NC_LINE_WIRES(C, 1) \
  `NC_LINE_WIRES(C, 2) \
  wire [7:0]  C``_uo, C``_uio, C``_uoe, C``_ui_in, C``_uio_in; \
  wire [15:0] C``_pin_out, C``_pin_oe, C``_pin_late, C``_pin_neg, C``_pad_if_low, C``_pad_if_high; \
  wire [15:0] C``_sync1, C``_sync2, C``_rdata; \
  wire [2:0]  C``_ctrl, C``_imem_sel, C``_imem_page, C``_freeze, C``_restart, C``_step, C``_flush; \
  wire        C``_ctrl2, C``_dpush0, C``_dpush1, C``_dpush2, C``_dpop0, C``_dpop1, C``_dpop2; \
  wire [1:0]  C``_bank; \
  wire [7:0]  C``_flags; \
  wire [8:0]  C``_fetch0, C``_fetch1, C``_fetch2; \
  wire [68:0] C``_dma_chs; \
  `NC_TT chip_``C ( \
      `NC_PH \
      .ui_in(C``_ui_in), .uo_out(C``_uo), .uio_in(C``_uio_in), .uio_out(C``_uio), .uio_oe(C``_uoe), \
      .ena(1'b1), .clk(clk), .rst_n(rst_n), \
      .bus_we(bus_we), .bus_re(bus_re), .bus_rc(bus_rc), .bus_pre(bus_pre), .bus_addr(bus_addr), \
      .bus_wdata(wdata_``C), .miso(miso_``C), `NC_RD(C) \
      .in_instr0(instr0), .in_instr1(instr1), .in_instr2(instr2), .in_pram_rdata(pram_``C), \
      .in_mac_q(mac_``C[15:0]), .in_mac_busy(mac_``C[16]), .in_mac_owner(mac_``C[18:17]), \
      .in_mac_en(mac_``C[19]), .in_mac_acc(mac_``C[59:20]), .in_mac_req(mac_``C[60]), \
      .in_mac_we(mac_``C[61]), .in_mac_addr(mac_``C[71:62]), .in_mac_wd(mac_``C[87:72]), \
      `NC_ENG_PORTS(C, 0), `NC_ENG_PORTS(C, 1), `NC_ENG_PORTS(C, 2), \
      `NC_LINE_PORTS(C, 0), `NC_LINE_PORTS(C, 1), `NC_LINE_PORTS(C, 2), \
      .c_pin_out(C``_pin_out), .c_pin_oe(C``_pin_oe), .c_pin_late(C``_pin_late), .c_pin_neg(C``_pin_neg), \
      .c_pad_if_low(C``_pad_if_low), .c_pad_if_high(C``_pad_if_high), \
      .c_ctrl(C``_ctrl), .c_ctrl2(C``_ctrl2), .c_flags(C``_flags), .c_restart(C``_restart), \
      .c_step(C``_step), .c_flush(C``_flush), .c_fetch0(C``_fetch0), .c_fetch1(C``_fetch1), \
      .c_fetch2(C``_fetch2), .c_imem_sel(C``_imem_sel), .c_imem_page(C``_imem_page), .c_bank(C``_bank), \
      .c_freeze(C``_freeze), .c_sync1(C``_sync1), .c_sync2(C``_sync2), .c_dma_chs(C``_dma_chs), \
      .c_dpush0(C``_dpush0), .c_dpush1(C``_dpush1), .c_dpush2(C``_dpush2), \
      .c_dpop0(C``_dpop0), .c_dpop1(C``_dpop1), .c_dpop2(C``_dpop2));

  `NC_CHIP(a)
  `NC_CHIP(b)

  // ---------------------------------------------------------------- the pad loop
  // The level each pad shows at the rising edge that samples it. Half check:
  // the pads themselves. Clock check: pe_core's pad AND-OR with pin_neg =
  // PIN_OUT, which is what the falling-edge flip-flop holds then.
`ifdef NI_HALF
`define NC_PADV(C) wire [14:0] C``_padv = {C``_uo[6:0], C``_uio};
`else
`define NC_PADV(C) wire [14:0] C``_padv = C``_pad_if_low[14:0] | (C``_pad_if_high[14:0] & C``_pin_out[14:0]);
`endif
  // A driven uio pad reads its own level; an undriven one the outside's.
  // On a board wire (board, pins 8-14) the input pad reads the output pad.
  // ui_in[7] (pin 15) has no output pad.
`define NC_LOOP(C) \
  `NC_PADV(C) \
  assign C``_uio_in = (C``_pin_oe[7:0] & C``_padv[7:0]) | (~C``_pin_oe[7:0] & uio_``C); \
  assign C``_ui_in  = {ui_``C[7], (board & C``_padv[14:8]) | (~board & ui_``C[6:0])};
  `NC_LOOP(a)
  `NC_LOOP(b)

  // ---------------------------------------------------------------- the rule, per engine
  // On copy A's configuration (asserted equal to B's), engine e's taint set
  // Twice per engine: with envmask (what every engine must keep off the
  // loop-back environment pins), and with engine e's own view env_e (the
  // pins its waits may read: without 12-14, which its line decoder may
  // replace, unless lenv[e]). A word passes if it passes both.
`define NC_RULE(E, INSTR) \
  wire rok``E``_g, rok``E``_v, wok``E, wok``E``_v; \
  wire [15:0] env``E = lenv[E] ? envmask : (envmask & 16'h8FFF); \
  ni_rule u_rule``E (.instr(INSTR), .tx(tx[E]), .ty(ty[E]), .tcrc(tcrc[E]), .tisr(tisr[E]), \
      .envmask(envmask), .fbmask(fbmask), .r_sc(a_e``E``_shiftcfg), .r_pm(a_e``E``_pinmap), \
      .r_pcf(a_e``E``_pincfg), .wk(a_e``E``_wake[3:0]), .ok(rok``E``_g), .wake_ok(wok``E)); \
  ni_rule u_rulev``E (.instr(INSTR), .tx(tx[E]), .ty(ty[E]), .tcrc(tcrc[E]), .tisr(tisr[E]), \
      .envmask(env``E), .fbmask(fbmask), .r_sc(a_e``E``_shiftcfg), .r_pm(a_e``E``_pinmap), \
      .r_pcf(a_e``E``_pincfg), .wk(a_e``E``_wake[3:0]), .ok(rok``E``_v), .wake_ok(wok``E``_v)); \
  wire rok``E = rok``E``_g && rok``E``_v;
  `NC_RULE(0, instr0)
  `NC_RULE(1, instr1)
  `NC_RULE(2, instr2)

  reg f_past = 1'b0;
  `NC_POSEDGE f_past <= 1'b1;

  // the engine block a host write reaches (pe_core's esel, with BANK)
  wire        eng_blk = bus_addr[6:5] == 2'b10;
  wire [2:0]  hsel = {3{bus_we && eng_blk}} &
                     {a_bank[0] && !bus_addr[4], !a_bank[0] && bus_addr[4], !a_bank[0] && !bus_addr[4]};
  wire [3:0]  off  = bus_addr[3:0];
  wire        ext  = a_bank[1];
  wire        wsame = wdata_a == wdata_b;
  wire        core_w = bus_we && bus_addr[6:5] == 2'b11;
  wire        a_pin  = bus_addr == 7'h63 || bus_addr == 7'h64 || bus_addr == 7'h66 || bus_addr == 7'h67;
  wire        a_ram  = bus_addr == 7'h68 || bus_addr == 7'h69;
  wire        a_flg  = bus_addr == 7'h61 || bus_addr == 7'h6C || bus_addr == 7'h6D;
  wire        a_dma  = bus_addr == 7'h6A || bus_addr == 7'h6B || (bus_addr >= 7'h72 && bus_addr <= 7'h75);

`ifdef NC_ADAPT
  // Negative control only (controls.sh, host_adaptive): a host that has
  // read different data in the two runs may then send different CTRL-type
  // writes (it adapts its commands to what it read)
  reg seen = 1'b0;
  `NC_POSEDGE if (rst_n && bus_re && a_rdata != b_rdata) seen <= 1'b1;
`else
  wire seen = 1'b0;
`endif

  // ---------------------------------------------------------------- ASSUME
// line decoder e reads pin_in[RX_PIN], and pin_in[RX_PIN + 1] with SE0 on
`define NC_LSRC(E) \
    if (lenv[E]) assume (envmask[a_l``E``_cfg[3:0]] && (!a_l``E``_cfg[12] || envmask[a_l``E``_cfg[3:0] + 4'd1])); /* [A:LINE-SRC] */ \
    /* end of NC_LSRC */
`define NC_HOST_ENG(E) \
    if (hsel[E] && off <= 4'h7) assume (wsame);                            /* [A:HOST-CFG] */ \
    if (hsel[E] && off == 4'h8 && !tcrc[E]) assume (wsame);                /* [A:HOST-CRC] */ \
    if (hsel[E] && off == 4'h9 && !ext && !tx[E]) assume (wsame);          /* [A:HOST-X] */ \
    if (hsel[E] && off == 4'hA && !ext && !ty[E]) assume (wsame);          /* [A:HOST-Y] */ \
    /* end of NC_HOST_ENG */
  always @(*) begin
    if (!f_past) assume (!rst_n);
    if (a_ev0) assume (rok0);                                                // [A:RULE-E0]
    if (a_ev1) assume (rok1);                                                // [A:RULE-E1]
    if (a_ev2) assume (rok2);                                                // [A:RULE-E2]
    assume ((({ui_a, uio_a} ^ {ui_b, uio_b}) & envmask) == 16'h0000);       // [A:ENV]
    if (!rst_n) assume (ui_a[7] == ui_b[7]);                                 // [A:STRAP]
    assume (fbmask[7:0] == 8'hFF);                                           // [A:FB-PAD]
    assume ((board & ~fbmask[14:8]) == 7'h00);                               // [A:FB-BOARD]
    if (bus_we && bus_addr == 7'h60 && (wdata_a[2] || wdata_b[2])) assume (fbmask == 16'hFFFF); // [A:FB-LB]
    if (core_w && a_pin) assume (((wdata_a ^ wdata_b) & envmask & fbmask) == 16'h0000); // [A:HOST-PIN]
    `NC_LSRC(0)
    `NC_LSRC(1)
    `NC_LSRC(2)
    if (core_w && !a_pin && !a_ram && !a_flg && !a_dma && !seen) assume (wsame); // [A:HOST-CTRL]
    if (core_w && a_flg) assume (wsame);                                     // [A:HOST-FLAGS]
    if (core_w && a_dma) assume (wsame);                                     // [A:HOST-DMA]
    `NC_HOST_ENG(0)
    `NC_HOST_ENG(1)
    `NC_HOST_ENG(2)
`ifdef NC_NODMA
    // Negative controls only (xflag): no DMA channel is ever set up
    if (core_w && a_dma) assume (1'b0);
`endif
`ifdef NC_NOFLAG0
    // Negative controls only (xdma): engine 0 never touches a flag
    assume (a_e0_flag_set == 8'h00 && a_e0_flag_clr == 8'h00 && b_e0_flag_set == 8'h00 && b_e0_flag_clr == 8'h00);
    if (core_w && a_flg) assume (1'b0);
`endif
  end

  // ---------------------------------------------------------------- ASSERT
`define NC_SAME(E) \
      assert (a_e``E``_clkdiv == b_e``E``_clkdiv && a_e``E``_prog == b_e``E``_prog); \
      assert (a_e``E``_pinmap == b_e``E``_pinmap && a_e``E``_pincfg == b_e``E``_pincfg); \
      assert (a_e``E``_shiftcfg == b_e``E``_shiftcfg && a_e``E``_timeout == b_e``E``_timeout); \
      assert (a_e``E``_trap == b_e``E``_trap); \
      assert (a_e``E``_crcpoly == b_e``E``_crcpoly && a_e``E``_crcpoly_x == b_e``E``_crcpoly_x); \
      assert (a_e``E``_pc == b_e``E``_pc && a_e``E``_delay == b_e``E``_delay); \
      assert (a_e``E``_divcnt == b_e``E``_divcnt && a_e``E``_div_hit == b_e``E``_div_hit); \
      assert (a_e``E``_tick == b_e``E``_tick); \
      assert (a_e``E``_time_cnt == b_e``E``_time_cnt && a_e``E``_to_cnt == b_e``E``_to_cnt); \
      assert (a_e``E``_stalled == b_e``E``_stalled && a_e``E``_trapped == b_e``E``_trapped); \
      assert (a_e``E``_done == b_e``E``_done && a_e``E``_jump == b_e``E``_jump); \
      if (a_e``E``_jump) assert (a_e``E``_jump_addr == b_e``E``_jump_addr); \
      assert (a_e``E``_annul == b_e``E``_annul && a_e``E``_wake == b_e``E``_wake); \
      assert (a_e``E``_page == b_e``E``_page); \
      assert (a_e``E``_armed == b_e``E``_armed && a_e``E``_edge_lvl == b_e``E``_edge_lvl); \
      assert (a_e``E``_edge_sel == b_e``E``_edge_sel); \
      assert (a_e``E``_isr_cnt == b_e``E``_isr_cnt && a_e``E``_osr_cnt == b_e``E``_osr_cnt); \
      assert (a_e``E``_tx_count == b_e``E``_tx_count && a_e``E``_rx_count == b_e``E``_rx_count); \
      assert (a_e``E``_pop_armed == b_e``E``_pop_armed); \
      if (a_e``E``_wake[5]) assert (wok``E); \
      if (!tx[E])   assert (a_e``E``_x == b_e``E``_x);                                         /* [H:REG] [C:X] */ \
      if (!ty[E])   assert (a_e``E``_y == b_e``E``_y);                                         /* [H:REG] */ \
      if (!tcrc[E]) assert (a_e``E``_crc == b_e``E``_crc && a_e``E``_crc_x == b_e``E``_crc_x); /* [H:REG] */ \
      if (!tisr[E]) assert (a_e``E``_isr == b_e``E``_isr);                                     /* [H:REG] */ \
      assert (a_e``E``_out_mask == b_e``E``_out_mask && a_e``E``_oe_mask == b_e``E``_oe_mask); \
      assert (a_e``E``_smask == b_e``E``_smask && a_e``E``_late_val == b_e``E``_late_val); \
      assert (a_e``E``_flag_set == b_e``E``_flag_set && a_e``E``_flag_clr == b_e``E``_flag_clr);

`define NC_LSAME(E) \
      assert (a_l``E``_cfg == b_l``E``_cfg && a_l``E``_bitinc == b_l``E``_bitinc && a_l``E``_sample_at == b_l``E``_sample_at); \
      if (lenv[E]) assert (a_lst``E == b_lst``E);

  always @(*) begin
    if (f_past && rst_n) begin
      assert (a_ctrl == b_ctrl && a_ctrl2 == b_ctrl2 && a_bank == b_bank);                // [S:CORE]
      assert (a_imem_sel == b_imem_sel && a_imem_page == b_imem_page);                    // [S:CORE]
      assert (a_restart == b_restart && a_step == b_step && a_flush == b_flush);          // [S:CORE]
      assert (a_freeze == b_freeze);                                                      // [S:CORE]
      assert (a_fetch0 == b_fetch0 && a_fetch1 == b_fetch1 && a_fetch2 == b_fetch2);      // [S:CORE]
      assert (a_flags == b_flags);                                                        // [S:CORE] [S:FLAGS]
      assert (a_dma_chs == b_dma_chs);                                                    // [S:CORE] [S:DMA]
      assert (a_dpush0 == b_dpush0 && a_dpush1 == b_dpush1 && a_dpush2 == b_dpush2);      // [S:CORE] [S:DMA]
      assert (a_dpop0 == b_dpop0 && a_dpop1 == b_dpop1 && a_dpop2 == b_dpop2);            // [S:CORE] [S:DMA]
`ifndef NC_NOLOOPHELP
      // (negative controls of the loop delete these helpers with
      // NC_NOLOOPHELP, so their counterexample must reach an engine)
      if (a_ctrl[2]) assert (fbmask == 16'hFFFF);                                         // [S:LB] LOOPBACK only with every pin in fbmask
      assert (((a_sync1 ^ b_sync1) & envmask) == 16'h0000);                               // [S:SYNC]
      assert (((a_sync2 ^ b_sync2) & envmask) == 16'h0000);                               // [S:SYNC]
      assert (((a_pin_out  ^ b_pin_out)  & envmask & fbmask) == 16'h0000);                // [S:LOOP]
      assert (((a_pin_oe   ^ b_pin_oe)   & envmask & fbmask) == 16'h0000);                // [S:LOOP]
      assert (((a_pin_late ^ b_pin_late) & envmask & fbmask) == 16'h0000);                // [S:LOOP]
      // (a uio pad flip-flop counts while its pad is driven: one that has
      // just been released holds, and may hold its power-up level)
      assert (((a_pad_if_low  ^ b_pad_if_low)  & envmask & fbmask & {8'hFF, a_pin_oe[7:0]}) == 16'h0000); // [S:LOOP]
      assert (((a_pad_if_high ^ b_pad_if_high) & envmask & fbmask & {8'hFF, a_pin_oe[7:0]}) == 16'h0000); // [S:LOOP]
      `NC_LSAME(0)                                                                        // [S:LINE]
      `NC_LSAME(1)                                                                        // [S:LINE]
      `NC_LSAME(2)                                                                        // [S:LINE]
`endif
      `NC_SAME(0)                                                                         // [S:E0]
      `NC_SAME(1)                                                                         // [S:E1]
      `NC_SAME(2)                                                                         // [S:E2]
    end
  end

`ifdef NI_HALF
  // ---------------------------------------------------------------- THE CLAIM at the pads
  // What the engines and the host write in this clock (formal/ni_pins.v's
  // w_early, w_late, w_oe), from copy A; with [S:E0..2] they are the same
  // in copy B (the host terms come from the shared command stream).
`define NC_W(C) \
  wire        C``_hval = rst_n && bus_we && (bus_addr == 7'h63 || bus_addr == 7'h66 || bus_addr == 7'h67); \
  wire        C``_hout = rst_n && bus_we && bus_addr == 7'h63; \
  wire        C``_hoe  = rst_n && bus_we && bus_addr == 7'h64; \
  wire [15:0] C``_w_early = (C``_e0_out_mask & ~C``_e0_late_val) | (C``_e1_out_mask & ~C``_e1_late_val) | \
                            (C``_e2_out_mask & ~C``_e2_late_val) | {16{C``_hval || !rst_n}}; \
  wire [15:0] C``_w_late  = (rst_n && !C``_hout) ? ((C``_e0_out_mask & C``_e0_late_val) | \
                            (C``_e1_out_mask & C``_e1_late_val) | (C``_e2_out_mask & C``_e2_late_val)) : 16'h0; \
  wire [15:0] C``_w_oe    = C``_e0_oe_mask | C``_e1_oe_mask | C``_e2_oe_mask | {16{C``_hoe || !rst_n}}; \
  wire [14:0] C``_pad     = {C``_uo[6:0], C``_uio}; \
  reg  [7:0]  C``_prev_oe; \
  reg  [15:0] C``_prev_low, C``_prev_high; \
  `NC_POSEDGE begin \
    C``_prev_oe   <= C``_uoe; \
    C``_prev_low  <= C``_pad_if_low; \
    C``_prev_high <= C``_pad_if_high; \
  end \
  wire [15:0] C``_released = {8'b0, C``_prev_oe & ~C``_uoe};
  `NC_W(a)
  `NC_W(b)
  reg [15:0] early_q, late_q, oe_q;
  `NC_POSEDGE begin
    early_q <= a_w_early;
    late_q  <= a_w_late;
    oe_q    <= a_w_oe;
  end
  reg [14:0] pad_a_q, pad_b_q;
  reg [7:0]  oe_a_q, oe_b_q;
  reg [1:0]  f_half = 2'd0;
  always @($global_clock) begin
    pad_a_q <= a_pad;
    pad_b_q <= b_pad;
    oe_a_q  <= a_uoe;
    oe_b_q  <= b_uoe;
    if (f_half != 2'd3) f_half <= f_half + 2'd1;
  end
  wire [14:0] chg_a  = (a_pad ^ pad_a_q) & {7'h7f, a_uoe & oe_a_q};
  wire [14:0] chg_b  = (b_pad ^ pad_b_q) & {7'h7f, b_uoe & oe_b_q};
  wire [7:0]  chg_oe = (a_uoe ^ oe_a_q) | (b_uoe ^ oe_b_q);
`define NC_PINS(C) \
      assert ((C``_pad_if_low  & C``_released) == (C``_prev_low  & C``_released));          /* [H:PINS] */ \
      assert ((C``_pad_if_high & C``_released) == (C``_prev_high & C``_released));          /* [H:PINS] */ \
      assert (((C``_pad_if_low  ^ (C``_pin_out & ~C``_pin_late)) & ~C``_released) == 16'h0); /* [H:PINS] */ \
      assert (((C``_pad_if_high ^ (C``_pin_out |  C``_pin_late)) & ~C``_released) == 16'h0); /* [H:PINS] */ \
      assert (C``_pad == (C``_pad_if_low[14:0] | (C``_pad_if_high[14:0] & C``_pin_neg[14:0]))); /* [H:PINS] */ \
      if (!clk) assert (C``_pin_neg == C``_pin_out);                                          /* [H:PINS] */
  always @(*) begin
    if (f_half >= 2'd2) begin
      `NC_PINS(a)                                                                          // [S:PINS]
      `NC_PINS(b)                                                                          // [S:PINS]
      if (clk) begin
        assert (((chg_a | chg_b) & ~early_q[14:0]) == 15'h0);                              // [S:PAD] [C:PAD-RISE]
        assert ((chg_oe & ~oe_q[7:0]) == 8'h0);                                            // [S:PAD]
      end else begin
        assert (((chg_a | chg_b) & ~late_q[14:0]) == 15'h0);                               // [S:PAD] [C:PAD-FALL]
        assert (chg_oe == 8'h0);                                                           // [S:PAD]
      end
    end
`ifndef NC_NOLOOPHELP
    if (f_half >= 2'd2 && rst_n && f_past) assert (((a_pin_neg ^ b_pin_neg) & envmask & fbmask) == 16'h0000); // [S:LOOP]
`endif
    if (f_past && rst_n) begin
      // W is one set for both chips
      assert (a_w_early == b_w_early && a_w_late == b_w_late && a_w_oe == b_w_oe);        // [S:W]
    end
  end
`endif

`ifdef COVERS
  // Non-vacuity: under the premise, data differs and reaches the pins and the
  // pads, engines run, flags move, the DMA moves words.
  reg [2:0] tx0_q = 3'd0;
  `NC_POSEDGE tx0_q <= a_e0_tx_count;
  always @(*) if (f_past && rst_n) begin
    cover (tx[0] && a_e0_x != b_e0_x && a_e0_out_mask != 16'h0000);                       // [K:X-PINS] engine 0 writes pins, X differing
    cover (a_e1_flag_set != 8'h00 && a_ctrl[0] && a_e0_wake[5]);                           // [K:FLAG] engine 1 sets a flag while engine 0 has a WAKE armed
    cover (a_dpush0 && a_e0_tx_count == 3'd0 && pram_a != pram_b);                         // [K:DMA] the DMA lands a word, data differing
    cover (a_e2_out_mask != 16'h0000 && a_e1_out_mask != 16'h0000 && a_e0_out_mask != 16'h0000); // [K:THREE] all three engines write pins in one clock
    cover (tisr[1] && a_e1_isr != b_e1_isr && a_e1_jump && a_e1_pc > 9'd1);                // [K:JUMP] engine 1 jumps, its ISR differing
    // B3: the loop paths are live under the premise
    cover (a_ctrl[2] && a_ev0 && a_e0_done && instr0[15:13] == 3'd1 && a_e0_osr != b_e0_osr); // [K:LB] a wait completes with LOOPBACK on, data differing
    cover (a_ev0 && a_e0_done && instr0[15:13] == 3'd1 && instr0[6:5] == 2'd0 && !instr0[3]
           && a_pin_oe[instr0[2:0]] && a_e0_osr != b_e0_osr);                              // [K:PAD-LOOP] a gpio wait completes on a uio pad the chip drives
    cover (a_ev0 && a_e0_done && instr0[15:13] == 3'd1 && instr0[6:5] == 2'd0 && instr0[3]
           && board[instr0[2:0]] && a_e0_osr != b_e0_osr);                                 // [K:BOARD] a gpio wait completes on a board-wired pin
    cover (lenv[0] && a_len0 && a_ev0 && a_e0_done && instr0[15:13] == 3'd1 && instr0[6:5] == 2'd0
           && instr0[3:0] == 4'd13 && a_l0_cfg[3:0] != 4'd13 && a_e0_osr != b_e0_osr);     // [K:LINE-ENV] a wait on RX_CLK completes, decoding an environment pin
    cover (!lenv[1] && a_len1 && a_lrx1 != b_lrx1);                                        // [K:LINE-DATA] a decoder carries data to its engine
  end
`ifdef NI_HALF
  always @(*) if (f_half >= 2'd2 && rst_n) begin
    if (!clk) cover ((chg_a ^ chg_b) != 15'h0);                                            // [K:PAD-LATE] a late pad edge in one chip only
    if (clk)  cover ((chg_a & chg_b) != 15'h0 && a_e0_osr != b_e0_osr);      // [K:PAD-BOTH] a pad moves in both chips, data differing
  end
`endif
`endif
endmodule
