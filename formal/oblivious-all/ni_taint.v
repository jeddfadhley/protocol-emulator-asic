/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// Theorem T (engine level): the taint rule is sound for every program.
//
// Two copies of the engine (A and B, the taped-out src/pe_engine.v through a
// Yosys round trip that only lifts internal signals to ports) run from the
// same reset. They share ONE free instruction input: whatever word sits at the
// fetch address, at any clock, so the program is a free input and the proof
// covers every program (and every host rewrite of program memory).
//
// Free constants: the taint set T = {tx, ty, tcrc, tisr} (which of X, Y, CRC
// and ISR may hold data), the environment mask envmask (pins the outside
// world drives the same in both runs) and the loop-back mask fbmask (pins
// whose own pad drives the engine's input). One proof covers all of them.
//
// Free per copy at every clock: every input pin outside envmask, every host
// write to a register in T, the TX FIFO words (host and DMA), the MAC's
// busy bit and results.
//
// ASSUME, for every evaluated instruction word: rule_ok (rule.vh). That is,
//   closure:   no register outside T is written from data or from T;
//   decisions: no jmp, skip, wake, out pc or mov pc reads data or T;
//   waits:     pin, gpio and edge waits read only envmask pins;
//   feedback:  no data is written to an envmask pin that loops back;
//   MAC:       no mput/mget.
// and the environment: the same configuration, the same host access pattern
// (host data equal for registers outside T), the same flags, DMA schedule
// and freezes, and equal envmask pins. The MAC's busy bit and results are
// free per copy.
//
// ASSERT, on every clock, unbounded (k-induction): the two copies write the
// same pins (value and direction masks, side-set mask, late mask) and request
// the same flag changes, on the same clocks. So data cannot move a pin write
// to another clock; it can only change the value written. The helper
// invariants (every one asserted, none assumed): equal timing state, equal
// counts and levels, an armed wake that reads no data, equal registers
// outside T, and equal pad state on loop-back environment pins.
//
// Run by formal/oblivious-all/run.sh; negative controls in controls.sh.
// Pre-registered in PRENOTE-2026-12-16.md.
module ni_taint (
    input wire        clk,
    input wire        rst_n,
    input wire        en,
    input wire        restart,
    input wire        step,
    input wire        flush,
    input wire        freeze,
    input wire        ext,
    // host port: one access pattern, data per copy
    input wire        sel,
    input wire        we,
    input wire        re,
    input wire        rc,
    input wire [3:0]  off,
    input wire [15:0] wdata_a,
    input wire [15:0] wdata_b,
    // the program: the word at the fetch address, the same in both copies
    input wire [15:0] instr,
    // the outside world's pin levels, per copy
    input wire [15:0] pin_a,
    input wire [15:0] pin_b,
    input wire [7:0]  flags_a,
    input wire [7:0]  flags_b,
    input wire        dma_push_a,
    input wire        dma_push_b,
    input wire        dma_pop_a,
    input wire        dma_pop_b,
    input wire [15:0] dma_wdata_a,
    input wire [15:0] dma_wdata_b,
    input wire        cop_ready_a,
    input wire        cop_ready_b,
    input wire [15:0] cop_q_a,
    input wire [15:0] cop_q_b,
    // Amendment 1: what a loop-back pin shows, per pin and clock, the same in
    // both copies (anything outside the engine that decides it: PIN_OE written
    // by the host or another engine, LOOPBACK, an open-drain bus)
    input wire [15:0] show_out,
    input wire [15:0] show_oe,
    input wire [15:0] show_inv
);
  (* anyconst *) reg tx;
  (* anyconst *) reg ty;
  (* anyconst *) reg tcrc;
  (* anyconst *) reg tisr;
  (* anyconst *) reg [15:0] envmask;
  (* anyconst *) reg [15:0] fbmask;

  // the engine takes the host's writes as decoded strobes (pe_core's
  // pe_hostdec); here they are the decode of the free access, as in ni_timing.v
  wire [15:0] hw    = (sel && !ext && we) ? (16'h0001 << off) : 16'h0000;
  wire [1:0]  hwx   = {sel && ext && we && off == 4'h8, sel && ext && we && off == 4'h7};
  wire        hfsel = sel && !ext && off == 4'hF;

`define NT_WIRES(S) \
  wire [8:0]  fa_``S, pc_``S, ja_``S; wire [14:0] trap_``S; wire [3:0] page_``S; \
  wire [4:0]  dl_``S, ic_``S, oc_``S, es_``S; wire [5:0] wk_``S; \
  wire [15:0] om_``S, ov_``S, lv_``S, oem_``S, oev_``S, sm_``S, tm_``S, to_``S, dc_``S; \
  wire [15:0] cd_``S, pg_``S, pm_``S, pcf_``S, tmo_``S, sc_``S; \
  wire [15:0] x_``S, y_``S, isr_``S, osr_``S, crc_``S, crcx_``S, cp_``S, cpx_``S; \
  wire [7:0]  fs_``S, fc_``S; wire [2:0] txc_``S, rxc_``S, txl_``S, rxl_``S; \
  wire tick_``S, done_``S, jump_``S, trp_``S, st_``S, an_``S, dh_``S, arm_``S, el_``S, pa_``S; \
  wire [15:0] pin_in_``S;
  `NT_WIRES(a)
  `NT_WIRES(b)

`define NT_COPY(S) \
  pe_engine_x u_``S ( \
      .clk(clk), .rst_n(rst_n), .en(en), .restart(restart), .step(step), .flush(flush), \
      .freeze(freeze), .ext(ext), .pc_out(), .page(page_``S), \
      .sel(sel), .we(we), .re(re), .rc(rc), .off(off), .wdata(wdata_``S), .rdata(), \
      .hw(hw), .hwx(hwx), .hfsel(hfsel), \
      .fetch_addr(fa_``S), .instr(instr), .pin_in(pin_in_``S), .flags(flags_``S), \
      .out_mask(om_``S), .out_val(ov_``S), .late_val(lv_``S), .oe_mask(oem_``S), .oe_val(oev_``S), \
      .flag_set(fs_``S), .flag_clr(fc_``S), \
      .dma_push(dma_push_``S), .dma_wdata(dma_wdata_``S), .dma_pop(dma_pop_``S), \
      .tx_level(txl_``S), .rx_level(rxl_``S), .rx_word(), \
      .cop_we(), .cop_idx(), .cop_wdata(), .cop_ready(cop_ready_``S), .cop_q(cop_q_``S), \
      .clkdiv(cd_``S), .prog(pg_``S), .pinmap(pm_``S), .timeout(tmo_``S), .pincfg(pcf_``S), \
      .shiftcfg(sc_``S), .trap(trap_``S), .to_cnt(to_``S), .time_cnt(tm_``S), \
      .divcnt(dc_``S), .pc(pc_``S), .delay(dl_``S), .stalled(st_``S), .annul(an_``S), \
      .div_hit(dh_``S), .tick(tick_``S), .done(done_``S), .trapped(trp_``S), \
      .jump(jump_``S), .jump_addr(ja_``S), .smask(sm_``S), \
      .x(x_``S), .y(y_``S), .isr(isr_``S), .osr(osr_``S), .crc(crc_``S), .crc_x(crcx_``S), \
      .crcpoly(cp_``S), .crcpoly_x(cpx_``S), \
      .isr_cnt(ic_``S), .osr_cnt(oc_``S), .wake(wk_``S), .armed(arm_``S), .edge_lvl(el_``S), \
      .edge_sel(es_``S), .tx_count(txc_``S), .rx_count(rxc_``S), .pop_armed(pa_``S));
  `NT_COPY(a)
  `NT_COPY(b)

  // ---- Pads with loop-back (the pin-feedback case). Each copy keeps the
  // value and direction it last wrote to each pin (late writes land half a
  // clock later, inside the same clock). On a pin in fbmask the engine reads
  // its own pad. Amendment 1: what it reads is chosen per pin and clock by
  // free inputs shared by both copies: the value it wrote (show_out: LOOPBACK
  // on pins 8-15, or PIN_OE set by the host or another engine), its direction
  // (show_oe: LOOPBACK on pins 0-7 and an open-drain bus read back the
  // direction), or the outside level; show_inv inverts. The original model
  // (value while the engine drives, outside level otherwise) is one choice.
  reg [15:0] pad_out_a, pad_out_b, pad_oe_a, pad_oe_b;
  always @(posedge clk) begin
    if (!rst_n) begin
      pad_out_a <= 16'h0000; pad_out_b <= 16'h0000;
      pad_oe_a  <= 16'h0000; pad_oe_b  <= 16'h0000;
    end else begin
      pad_out_a <= (pad_out_a & ~om_a)  | (ov_a  & om_a);
      pad_out_b <= (pad_out_b & ~om_b)  | (ov_b  & om_b);
      pad_oe_a  <= (pad_oe_a  & ~oem_a) | (oev_a & oem_a);
      pad_oe_b  <= (pad_oe_b  & ~oem_b) | (oev_b & oem_b);
    end
  end
  wire [15:0] lb_a = show_inv ^ ((show_out & pad_out_a) | (~show_out & show_oe & pad_oe_a) | (~show_out & ~show_oe & pin_a));
  wire [15:0] lb_b = show_inv ^ ((show_out & pad_out_b) | (~show_out & show_oe & pad_oe_b) | (~show_out & ~show_oe & pin_b));
  assign pin_in_a = (fbmask & lb_a) | (~fbmask & pin_a);
  assign pin_in_b = (fbmask & lb_b) | (~fbmask & pin_b);

  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  wire host_commit = sel && rc && off == 4'hF;
  wire eval_a = tick_a && dl_a == 5'd0;   // an instruction word is evaluated

  // ---- The rule (rule.vh), on copy A's configuration (asserted equal to B's)
  wire [15:0] r_sc = sc_a, r_pm = pm_a, r_pcf = pcf_a;
`include "rule.vh"

  always @(*) begin
    if (!f_past_valid) assume (!rst_n);
`ifndef NO_RULE
    if (eval_a) assume (rule_ok);                                   // [A:RULE]
`endif
    // The same configuration: CLKDIV, PROG, PINMAP, PINCFG, SHIFT, TIMEOUT,
    // TRAP, CRCPOLY (offsets 0-7) and, with BANK.EXT, CRCPOLY_X (7) and the
    // line decoder's registers (0-3, not in this engine)
    if (sel && we && off <= 4'h7) assume (wdata_a == wdata_b);      // [A:HOST-CFG]
    // Host writes to a register outside T carry the same value
    if (sel && we && off == 4'h8 && !tcrc) assume (wdata_a == wdata_b); // [A:HOST-CRC] CRC, CRC_X
    if (sel && we && off == 4'h9 && !ext && !tx) assume (wdata_a == wdata_b); // [A:HOST-X]
    if (sel && we && off == 4'hA && !ext && !ty) assume (wdata_a == wdata_b); // [A:HOST-Y]
    // Shared schedules: the event flags (other engines and the host) and the
    // DMA requests. The MAC (busy and results) is free per copy: the rule
    // keeps mput/mget out, and nothing else in the engine reads it.
    assume (flags_a == flags_b);                                    // [A:FLAGS]
    assume (dma_push_a == dma_push_b && dma_pop_a == dma_pop_b);    // [A:DMA]
    // The DMA contract each engine relies on (proven in pe_dma), as in ni_timing.v
    assume (!(freeze && (restart || step)));
    assume (!(dma_push_a && txl_a == 3'd4));
    assume (!(dma_pop_a  && (rxl_a == 3'd0 || host_commit)));
    // The environment drives its pins the same in both runs
    assume (((pin_a ^ pin_b) & envmask) == 16'h0000);               // [A:ENV]
  end

  always @(*) begin
    if (f_past_valid && rst_n) begin
      // configuration
      assert (cd_a == cd_b && pg_a == pg_b && pm_a == pm_b && pcf_a == pcf_b);
      assert (sc_a == sc_b && tmo_a == tmo_b && trap_a == trap_b);
      assert (cp_a == cp_b && cpx_a == cpx_b);
      // timing state: the same word evaluated on the same clocks
      assert (pc_a == pc_b && fa_a == fa_b && dl_a == dl_b);
      assert (dc_a == dc_b && dh_a == dh_b && tick_a == tick_b);
      assert (tm_a == tm_b && to_a == to_b && st_a == st_b && trp_a == trp_b);
      assert (done_a == done_b && jump_a == jump_b);
      if (jump_a) assert (ja_a == ja_b);
      assert (an_a == an_b && wk_a == wk_b && page_a == page_b);
      assert (arm_a == arm_b && el_a == el_b && es_a == es_b);
      assert (ic_a == ic_b && oc_a == oc_b);
      assert (txc_a == txc_b && rxc_a == rxc_b && pa_a == pa_b);
      // an armed WAKE never reads data (the rule allowed the word that armed it)
      if (wk_a[5]) assert (!tcc(wk_a[3:0]));
      // registers outside T hold the same value
      if (!tx)   assert (x_a == x_b);                               // [C:X] [H:REG]
      if (!ty)   assert (y_a == y_b);                               // [H:REG]
      if (!tcrc) assert (crc_a == crc_b && crcx_a == crcx_b);          // [H:REG]
      if (!tisr) assert (isr_a == isr_b);                           // [H:REG]
      // loop-back environment pins carry the same pad state
      assert (((pad_out_a ^ pad_out_b) & envmask & fbmask) == 16'h0000); // [H:PAD]
      assert (((pad_oe_a  ^ pad_oe_b)  & envmask & fbmask) == 16'h0000); // [H:PAD]
      // THE CLAIM: the same pins written (value, direction, side-set and late
      // masks) and the same flag requests, on the same clocks
      assert (om_a == om_b && oem_a == oem_b && sm_a == sm_b && lv_a == lv_b);
      assert (fs_a == fs_b && fc_a == fc_b);
    end
  end

`ifdef COVERS
  // Non-vacuity: data does differ, and reaches the pins, under the premise
  always @(*) if (f_past_valid && rst_n) begin
    cover (tx && x_a != x_b && om_a != 16'h0000 && ov_a != ov_b);           // [K:X-PINS] data reaches a pin value
    cover (jump_a && instr[7:5] == 3'd4 && pc_a > 9'd2 && osr_a != osr_b);  // [K:JMP-Y] a y-- jump taken, OSR differing
    cover (tcrc && r_crc_in && crc_a != crc_b && pc_a > 9'd1);              // [K:CRC] the CRC carries data
    cover (eval_a && done_a && instr[15:13] == 3'd1 && instr[6:5] == 2'd3
           && (fbmask & envmask) != 16'h0000 && tisr && isr_a != isr_b);    // [K:EDGE-FB] an edge wait completes, loop-back on, data differing
    cover (eval_a && done_a && instr[15:13] == 3'd7 && instr[7:5] == 3'd6
           && !tx && !ty && x_a != y_a && tisr && isr_a != isr_b);          // [K:SKIP] a skip on clean X, Y, data differing
  end
`endif
endmodule
