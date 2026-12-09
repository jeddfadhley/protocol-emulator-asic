/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// ISA conformance of one engine: src/pe_engine.v (with its FIFOs) against
// formal/isa_spec.v, the instruction set written from docs/isa.md.
//
// Every input of the engine is free on every clock: the instruction word
// (so every program, and programs rewritten while they run), the input
// pins, the flags, the MAC handshake and data, the enable, step and
// restart pulses, the host port (any register write, FIFO access) and the
// DMA channel (within its proven contract). Host writes reach every
// register value, so the state space covered is every reachable state.
//
// THE CLAIM (formal/isa.sh: BMC from reset, then k-induction, unbounded).
// On every clock in which the host and the DMA channel leave this engine
// alone (no register write, no FIFO push or read commit, no flush, no DMA
// word), with reset released:
//   T1  a tick moves the architectural state exactly as the spec says:
//       X, Y, ISR and its count, OSR and its count, CRC (V and H), PC,
//       delay counter, TIME, armed WAKE, armed page, pending SKIP cancel,
//       STALLED, TIMED_OUT, RX_OVERFLOW, and the configuration is unchanged;
//   T2  the tick's requests are exactly the spec's: the pins written (value
//       and direction masks, the values on the written pins, the late flags),
//       the flags set and cleared, the FIFO push (with its word) and pop,
//       and the MAC command (with its index and operand); FIFO levels move
//       by exactly that push and pop;
//   T3  a clock without a tick changes none of it and requests nothing;
//   T4  a restart resets exactly what the register map's "Restart" lists
//       and keeps the rest;
//   T5  the next fetch address is the spec's next PC placed by ORIGIN:
//       {PC[8:6], (PC[5:0] + ORIGIN) mod 64}.
// An instruction is its evaluation tick plus delay ticks; T1-T3 cover each
// tick, so they cover any instruction and any sequence of them.
//
// Lemmas (also proven; they tie the RTL's hidden state to the spec's
// history ghosts and make the induction close): the RTL's timeout counter
// equals the spec's count of stalled evaluations, and the RTL's edge
// registers match the spec's edge-wait observation.
//
// Not covered here: when ticks happen (CLKDIV, enable, step, IMEM freeze:
// the formal block of src/pe_engine.v, formal/run.sh); host register
// writes and reads, sticky-bit clears, FIFO data storage (pe_fifo's own
// proof); everything outside the engine: pin and flag arbitration, input
// synchroniser, loopback, line decoder, packet RAM, DMA, MAC (pe_core etc.).
module isa_check (
    input wire        clk,
    input wire        rst_n,
    input wire        en, restart, step, flush, freeze, ext,
    input wire        sel, we, re, rc,
    input wire [3:0]  off,
    input wire [15:0] hw,
    input wire [1:0]  hwx,
    input wire        hfsel,
    input wire [15:0] wdata,
    input wire [15:0] instr,
    input wire [15:0] pin_in,
    input wire [7:0]  flags,
    input wire        dma_push,
    input wire [15:0] dma_wdata,
    input wire        dma_pop,
    input wire        cop_ready,
    input wire [15:0] cop_q
);

  // ---- the engine, with its state exposed (formal/isa.sh: yosys expose) --
  wire [15:0] rdata, out_mask, out_val, late_val, oe_mask, oe_val, rx_word, cop_wdata;
  wire [8:0]  fetch_addr, pc_out;
  wire [7:0]  flag_set, flag_clr;
  wire [2:0]  tx_level, rx_level;
  wire        cop_we;
  wire [3:0]  cop_idx;
  wire [15:0] e_x, e_y, e_isr, e_osr, e_crc, e_crc_x, e_time, e_to_cnt;
  wire [15:0] e_prog, e_pinmap, e_pincfg, e_shiftcfg, e_timeout, e_crcpoly, e_crcpoly_x, e_clkdiv;
  wire [14:0] e_trap;
  wire [4:0]  e_isr_cnt, e_osr_cnt, e_delay, e_edge_sel;
  wire [8:0]  e_pc;
  wire [3:0]  e_page;
  wire [5:0]  e_wake;
  wire        e_annul, e_stalled, e_timed_out, e_rx_ovf, e_armed, e_edge_lvl, e_tick;
  wire        e_rx_push, e_tx_pop;
  wire [15:0] e_rx_data, e_tx_head;
  wire [2:0]  e_tx_count, e_rx_count;

  pe_engine dut (
      .clk(clk), .rst_n(rst_n), .en(en), .restart(restart), .step(step), .flush(flush),
      .freeze(freeze), .ext(ext), .sel(sel), .we(we), .re(re), .rc(rc), .off(off),
      .hw(hw), .hwx(hwx), .hfsel(hfsel), .wdata(wdata), .rdata(rdata),
      .fetch_addr(fetch_addr), .pc_out(pc_out), .instr(instr),
      .pin_in(pin_in), .flags(flags),
      .out_mask(out_mask), .out_val(out_val), .late_val(late_val),
      .oe_mask(oe_mask), .oe_val(oe_val), .flag_set(flag_set), .flag_clr(flag_clr),
      .dma_push(dma_push), .dma_wdata(dma_wdata), .dma_pop(dma_pop),
      .tx_level(tx_level), .rx_level(rx_level), .rx_word(rx_word),
      .cop_we(cop_we), .cop_idx(cop_idx), .cop_wdata(cop_wdata),
      .cop_ready(cop_ready), .cop_q(cop_q),
      // exposed
      .x(e_x), .y(e_y), .isr(e_isr), .osr(e_osr), .crc(e_crc), .crc_x(e_crc_x),
      .time_cnt(e_time), .to_cnt(e_to_cnt), .prog(e_prog), .pinmap(e_pinmap),
      .pincfg(e_pincfg), .shiftcfg(e_shiftcfg), .timeout(e_timeout), .crcpoly(e_crcpoly),
      .crcpoly_x(e_crcpoly_x), .clkdiv(e_clkdiv), .trap(e_trap),
      .isr_cnt(e_isr_cnt), .osr_cnt(e_osr_cnt), .delay(e_delay), .edge_sel(e_edge_sel),
      .pc(e_pc), .page(e_page), .wake(e_wake), .annul(e_annul), .stalled(e_stalled),
      .timed_out(e_timed_out), .rx_ovf(e_rx_ovf), .armed(e_armed), .edge_lvl(e_edge_lvl),
      .tick(e_tick), .rx_push(e_rx_push), .tx_pop(e_tx_pop), .rx_data(e_rx_data),
      .tx_head(e_tx_head), .tx_count(e_tx_count), .rx_count(e_rx_count)
  );

  // ---- spec history ghosts ----------------------------------------------
  reg [15:0] g_to;
  reg        g_obs_v, g_obs_lvl0, g_obs_np;
  reg [4:0]  g_obs_key;

  wire eval  = e_tick && e_delay == 5'd0;
  wire dtick = e_tick && e_delay != 5'd0;

  wire [15:0] s_x, s_y, s_isr, s_osr, s_crc, s_crc_x, s_time, s_to;
  wire [4:0]  s_isr_cnt, s_osr_cnt, s_delay, s_obs_key;
  wire [8:0]  s_pc;
  wire [3:0]  s_page;
  wire [5:0]  s_wake;
  wire        s_annul, s_stalled, s_timed_out, s_rx_ovf, s_obs_v, s_obs_lvl0, s_obs_np, s_done, s_trap;
  wire [15:0] w_out_mask, w_out_val, w_late, w_oe_mask, w_oe_val, w_rx_data, w_cop_wdata;
  wire [7:0]  w_flag_set, w_flag_clr;
  wire        w_rx_push, w_tx_pop, w_cop_we;
  wire [3:0]  w_cop_idx;

  isa_spec spec (
      .eval(eval), .dtick(dtick), .instr(instr),
      .prog(e_prog), .pinmap(e_pinmap), .pincfg(e_pincfg), .shiftcfg(e_shiftcfg),
      .timeout(e_timeout), .crcpoly(e_crcpoly), .crcpoly_x(e_crcpoly_x), .trap(e_trap),
      .x(e_x), .y(e_y), .isr(e_isr), .osr(e_osr), .crc(e_crc), .crc_x(e_crc_x), .time_cnt(e_time),
      .isr_cnt(e_isr_cnt), .osr_cnt(e_osr_cnt), .delay(e_delay), .pc(e_pc), .page(e_page),
      .wake(e_wake), .annul(e_annul), .stalled(e_stalled), .timed_out(e_timed_out), .rx_ovf(e_rx_ovf),
      .to_cnt(g_to), .obs_v(g_obs_v), .obs_key(g_obs_key), .obs_lvl0(g_obs_lvl0), .obs_np(g_obs_np),
      .pin_in(pin_in), .flags(flags), .tx_count(e_tx_count), .rx_count(e_rx_count),
      .tx_head(e_tx_head), .cop_ready(cop_ready), .cop_q(cop_q),
      .n_x(s_x), .n_y(s_y), .n_isr(s_isr), .n_osr(s_osr), .n_crc(s_crc), .n_crc_x(s_crc_x),
      .n_time(s_time), .n_to_cnt(s_to), .n_isr_cnt(s_isr_cnt), .n_osr_cnt(s_osr_cnt),
      .n_delay(s_delay), .n_pc(s_pc), .n_page(s_page), .n_wake(s_wake), .n_annul(s_annul),
      .n_stalled(s_stalled), .n_timed_out(s_timed_out), .n_rx_ovf(s_rx_ovf),
      .n_obs_v(s_obs_v), .n_obs_key(s_obs_key), .n_obs_lvl0(s_obs_lvl0), .n_obs_np(s_obs_np),
      .s_done(s_done), .s_trap(s_trap),
      .w_out_mask(w_out_mask), .w_out_val(w_out_val), .w_late(w_late),
      .w_oe_mask(w_oe_mask), .w_oe_val(w_oe_val), .w_flag_set(w_flag_set), .w_flag_clr(w_flag_clr),
      .w_rx_push(w_rx_push), .w_tx_pop(w_tx_pop), .w_cop_we(w_cop_we),
      .w_rx_data(w_rx_data), .w_cop_wdata(w_cop_wdata), .w_cop_idx(w_cop_idx)
  );

  // The ghosts follow the spec on every clock, and the documented host and
  // restart rules: restart clears the timeout counter and the edge
  // observation; a PINMAP write that changes IN_BASE starts a fresh
  // observation (3, WAIT sources).
  always @(posedge clk) begin
    if (!rst_n || restart) begin
      g_to <= 16'h0;
      g_obs_v <= 1'b0; g_obs_key <= 5'd0; g_obs_lvl0 <= 1'b0; g_obs_np <= 1'b0;
    end else begin
      g_to <= s_to;
      g_obs_v <= s_obs_v; g_obs_key <= s_obs_key; g_obs_lvl0 <= s_obs_lvl0; g_obs_np <= s_obs_np;
      if (sel && !ext && we && off == 4'h2 && wdata[15:12] != e_pinmap[15:12]) g_obs_v <= 1'b0;
    end
  end

  // ---- the checks --------------------------------------------------------
  reg f_init = 1'b1;
  always @(posedge clk) f_init <= 1'b0;

  // the host and the DMA leave the engine alone in this clock
  wire quiet = rst_n && !flush && !dma_push && !dma_pop && !(sel && we) && !(sel && rc);

  // Lemmas: hidden RTL state against the spec's history
  always @(*) if (!f_init && rst_n) begin
    assert (e_to_cnt == g_to);
    // RTL edge_sel = {pol && !any, any, index[2:0]}; spec key = {any, any ? 0 : pol, index}
    assert (e_armed == (g_obs_v && (g_obs_key[4] || g_obs_np)));
    if (e_armed) assert (e_edge_sel == {g_obs_key[3], g_obs_key[4], g_obs_key[2:0]});
    if (e_armed && g_obs_key[4]) assert (e_edge_lvl == g_obs_lvl0);
  end

  // T2, T3: this clock's requests
  always @(*) if (!f_init && quiet && !restart) begin
    assert (out_mask == w_out_mask);
    assert ((out_val & out_mask) == (w_out_val & w_out_mask));
    assert ((late_val & out_mask) == (w_late & w_out_mask));
    assert (oe_mask == w_oe_mask);
    assert ((oe_val & oe_mask) == (w_oe_val & w_oe_mask));
    assert (flag_set == w_flag_set && flag_clr == w_flag_clr);
    assert (e_rx_push == w_rx_push && e_tx_pop == w_tx_pop && cop_we == w_cop_we);
    if (w_rx_push) assert (e_rx_data == w_rx_data);
    if (w_cop_we) assert (cop_idx == w_cop_idx && cop_wdata == w_cop_wdata);
    // T5: the next fetch (ORIGIN = PROG[3:0] x 4)
    assert (fetch_addr == {s_pc[8:6], s_pc[5:0] + {e_prog[3:0], 2'b00}});
  end

  // T1, T4: the state after the clock
  reg        chk = 1'b0, chk_rst = 1'b0;
  reg [15:0] p_x, p_y, p_isr, p_osr, p_crc, p_crc_x, p_time;
  reg [4:0]  p_isr_cnt, p_osr_cnt, p_delay;
  reg [8:0]  p_pc;
  reg [3:0]  p_page;
  reg [5:0]  p_wake;
  reg        p_annul, p_stalled, p_timed_out, p_rx_ovf;
  reg [2:0]  p_txc, p_rxc;
  reg [15:0] p_prog, p_pinmap, p_pincfg, p_shiftcfg, p_timeout, p_crcpoly, p_crcpoly_x, p_clkdiv;
  reg [14:0] p_trap;
  always @(posedge clk) begin
    chk     <= !f_init && quiet && !restart;
    chk_rst <= !f_init && quiet && restart;
    p_x <= s_x; p_y <= s_y; p_isr <= s_isr; p_osr <= s_osr; p_crc <= s_crc; p_crc_x <= s_crc_x;
    p_time <= s_time; p_isr_cnt <= s_isr_cnt; p_osr_cnt <= s_osr_cnt; p_delay <= s_delay;
    p_pc <= s_pc; p_page <= s_page; p_wake <= s_wake; p_annul <= s_annul;
    p_stalled <= s_stalled; p_timed_out <= s_timed_out; p_rx_ovf <= s_rx_ovf;
    p_txc <= e_tx_count - {2'b0, w_tx_pop};
    p_rxc <= e_rx_count + {2'b0, w_rx_push};
    // snapshot for "unchanged" and for the restart rule
    p_prog <= e_prog; p_pinmap <= e_pinmap; p_pincfg <= e_pincfg; p_shiftcfg <= e_shiftcfg;
    p_timeout <= e_timeout; p_crcpoly <= e_crcpoly; p_crcpoly_x <= e_crcpoly_x;
    p_clkdiv <= e_clkdiv; p_trap <= e_trap;
    if (restart) begin
      p_x <= e_x; p_y <= e_y; p_crc <= e_crc; p_crc_x <= e_crc_x;
      p_txc <= e_tx_count; p_rxc <= e_rx_count;
      p_timed_out <= e_timed_out; p_rx_ovf <= e_rx_ovf;
    end
  end

  always @(*) if (chk || chk_rst) begin
    // configuration and FIFO levels
    assert (e_prog == p_prog && e_pinmap == p_pinmap && e_pincfg == p_pincfg);
    assert (e_shiftcfg == p_shiftcfg && e_timeout == p_timeout && e_crcpoly == p_crcpoly);
    assert (e_crcpoly_x == p_crcpoly_x && e_clkdiv == p_clkdiv && e_trap == p_trap);
    assert (e_tx_count == p_txc && e_rx_count == p_rxc);
    // kept by both
    assert (e_x == p_x && e_y == p_y && e_crc == p_crc && e_crc_x == p_crc_x);
    assert (e_timed_out == p_timed_out && e_rx_ovf == p_rx_ovf);
  end
  always @(*) if (chk) begin
    assert (e_isr == p_isr && e_isr_cnt == p_isr_cnt);
    assert (e_osr == p_osr && e_osr_cnt == p_osr_cnt);
    assert (e_pc == p_pc && e_delay == p_delay && e_time == p_time);
    assert (e_page == p_page && e_wake == p_wake && e_annul == p_annul);
    assert (e_stalled == p_stalled);
  end
  // T4: restart resets PC, delay, ISR, OSR (count 16), timeout counter, edge
  // state, WAKE, page, SKIP cancel, STALLED and TIME
  always @(*) if (chk_rst) begin
    assert (e_pc == 9'd0 && e_delay == 5'd0 && e_time == 16'd0);
    assert (e_isr == 16'd0 && e_isr_cnt == 5'd0 && e_osr == 16'd0 && e_osr_cnt == 5'd16);
    assert (e_to_cnt == 16'd0 && !e_armed && e_wake == 6'd0 && e_page == 4'd0);
    assert (!e_annul && !e_stalled);
  end

`ifdef ISA_DOCCLAIM
  always @(*) if (!f_init && rst_n) assert (!(e_osr_cnt == 5'd16 && e_osr != 16'h0));
`endif

  // Reachability: the claims must not hold vacuously
`ifdef ISA_COVER
  always @(*) if (!f_init && quiet) begin
    cover (eval && s_trap);
    cover (eval && instr[15:13] == 3'd1 && instr[6:5] == 2'd3 && instr[3] && s_done);
    cover (eval && instr[15:13] == 3'd3 && w_tx_pop && w_out_mask != 0);
    cover (eval && e_annul && e_pincfg[10] && out_mask != 0);
  end
`endif

  wire _unused = &{1'b0, rdata, rx_word, tx_level, rx_level, pc_out, s_done, re, hfsel, hw, hwx, dma_wdata};
endmodule
