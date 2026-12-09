/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The clocks formal/isa_check.v leaves out: an engine while the host and its
// DMA channel touch it. Same engine, same free inputs, same spec
// (formal/isa_spec.v); on top of it, the host rules of docs/isa.md, written
// here before the engine's host port was read: 2.1 "Enable, restart and
// step", 2.3 "Host writes against the engine", 2.4 (TX FIFO full), 3a
// (FLUSH, DMA word landing), 4 (FIFO port reads, register map, STATUS
// sticky bits, Restart, Flush).
//
// THE CLAIM (formal/host.sh: BMC from reset, then k-induction, unbounded).
// On every clock with reset released, whatever the host and the DMA channel
// do in it:
//   H1 the engine ticks exactly when 2.1 says: never on a RESTART clock; when
//      disabled, only on a STEP clock; when enabled, when the divider reaches
//      CLKDIV, except on a freeze clock (divider held); STEP on an enabled
//      engine adds nothing. (After a CLKDIV write while enabled, until the
//      next tick or restart, the docs do not say when the tick comes: not
//      checked there.)
//   H2 the state after the clock is the spec's tick (or no change), then the
//      restart rule, then the host's write: a written register takes the
//      written value (PINCFG[11] reads 0), the host wins over the engine for
//      CRC (V), CRC_X (H), X and Y; a STATUS write clears TIMED_OUT /
//      RX_OVERFLOW / TX_OVERFLOW unless the engine raises it in that clock;
//      read-only registers ignore writes;
//   H3 FIFO levels: a host push is accepted unless the TX FIFO was full at the
//      start of the clock or a DMA word lands (then TX_OVERFLOW); a read
//      commit pops only if the FIFO held data at the load and neither the DMA
//      nor FLUSH took that head since; FLUSH empties both FIFOs after
//      everything else in the clock;
//   H4 the tick's requests are the spec's even in a host-touch clock, and a
//      clock without a tick (RESTART included) requests nothing;
//   H5 every host read of the block returns the register map's value (FIFO
//      port: the RX head, 0 when empty).
// Assumed: a read commit follows a load of the same address with no other bus
// access between (pe_spi); the DMA contract and the decoded write strobes are
// pe_engine's own formal assumptions (proven in pe_dma and formal/hostdec.v).
module host_check (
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
  wire        e_rx_push, e_tx_pop, e_tx_ovf, e_pop_armed;
  wire [15:0] e_divcnt;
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
      .tick(e_tick), .divcnt(e_divcnt), .tx_ovf(e_tx_ovf), .pop_armed(e_pop_armed), .rx_push(e_rx_push), .tx_pop(e_tx_pop), .rx_data(e_rx_data),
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
      .wake(e_wake), .annul(e_annul), .stalled(e_stalled), .timed_out(1'b0), .rx_ovf(1'b0),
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

  // host accesses to this engine's block
  wire hwr    = sel && we && !ext;                  // a register write
  wire hxw    = sel && we && ext;                   // an extension register write
  wire hpush  = hwr && off == 4'hF;
  wire hload  = sel && re && !ext && off == 4'hF;
  wire hcomm  = sel && rc && !ext && off == 4'hF;
  function hwo(input [3:0] k); hwo = hwr && off == k; endfunction

  // bus protocol (pe_spi): a commit follows a load of the same address, with
  // no other bus access between
  reg       g_open = 1'b0, g_lsel, g_lext;
  reg [3:0] g_loff;
  always @(posedge clk) begin
    if (re) begin g_open <= 1'b1; g_lsel <= sel; g_lext <= ext; g_loff <= off; end
    else if (we || rc) g_open <= 1'b0;
  end
  always @(*) begin
    if (rc) assume (g_open && sel == g_lsel && ext == g_lext && off == g_loff);
    assume ({1'b0, we} + {1'b0, re} + {1'b0, rc} <= 2'd1);   // one bus operation per clock
  end

  // H1: the divider (2.1), and whether its count is known (see the claim)
  reg [15:0] g_div;
  reg        g_div_ok;
  wire s_tick = !restart && (en ? (!freeze && g_div == e_clkdiv) : step);
  always @(posedge clk) begin
    if (!rst_n || restart || !en) begin g_div <= 16'd0; g_div_ok <= 1'b1; end
    else if (!freeze) begin
      if (g_div_ok) g_div <= (g_div == e_clkdiv) ? 16'd0 : g_div + 16'd1;
      else if (e_tick) begin g_div <= 16'd0; g_div_ok <= 1'b1; end  // a tick restarts the period
    end
    if (rst_n && !restart && en && hwo(4'h0)) g_div_ok <= 1'b0;
  end
  always @(*) if (!f_init && rst_n && g_div_ok) begin
    assert (e_tick == s_tick);
    assert (e_divcnt == g_div);
    assert (g_div <= e_clkdiv);
  end

  // H3: the FIFO read snapshot (4): the load found data, and the head it
  // loaded is still there
  reg g_armed, g_taken;
  always @(posedge clk) begin
    if (!rst_n) begin g_armed <= 1'b0; g_taken <= 1'b0; end
    else begin
      if (hload) begin g_armed <= e_rx_count != 3'd0; g_taken <= dma_pop || flush; end
      else begin
        if (hcomm) g_armed <= 1'b0;
        if (dma_pop || flush) g_taken <= 1'b1;
      end
    end
  end
  wire c_pop = hcomm && g_armed && !g_taken;

  // Lemmas: hidden RTL state against the spec's history
  always @(*) if (!f_init && rst_n) begin
    assert (e_to_cnt == g_to);
    assert (e_armed == (g_obs_v && (g_obs_key[4] || g_obs_np)));
    if (e_armed) assert (e_edge_sel == {g_obs_key[3], g_obs_key[4], g_obs_key[2:0]});
    if (e_armed && g_obs_key[4]) assert (e_edge_lvl == g_obs_lvl0);
    assert (e_pop_armed == (g_armed && !g_taken));
    assert (!e_pincfg[11]);
    if (g_armed && !g_taken) assert (e_rx_count != 3'd0);   // only DMA, FLUSH and the commit pop   // reserved: reads 0 (stored as 0)
    assert (e_tx_count <= 3'd4 && e_rx_count <= 3'd4);
    assert (e_isr_cnt <= 5'd16 && e_osr_cnt <= 5'd16);
  end

  wire eval_ok = !f_init && rst_n && !restart;
  // H4: this clock's requests
  always @(*) if (eval_ok && e_tick) begin
    assert (out_mask == w_out_mask);
    assert ((out_val & out_mask) == (w_out_val & w_out_mask));
    assert ((late_val & out_mask) == (w_late & w_out_mask));
    assert (oe_mask == w_oe_mask);
    assert ((oe_val & oe_mask) == (w_oe_val & w_oe_mask));
    assert (flag_set == w_flag_set && flag_clr == w_flag_clr);
    assert (e_rx_push == w_rx_push && e_tx_pop == w_tx_pop && cop_we == w_cop_we);
    if (w_rx_push) assert (e_rx_data == w_rx_data);
    if (w_cop_we) assert (cop_idx == w_cop_idx && cop_wdata == w_cop_wdata);
  end
  always @(*) if (!f_init && rst_n && !e_tick) begin
    assert (out_mask == 16'h0 && oe_mask == 16'h0 && flag_set == 8'h0 && flag_clr == 8'h0);
    assert (!e_rx_push && !e_tx_pop && !cop_we);
  end

  // H5: host reads (the register map)
  reg [15:0] rd;
  always @(*) begin
    if (ext) rd = off == 4'h7 ? e_crcpoly_x : off == 4'h8 ? e_crc_x : 16'h0;
    else case (off)
      4'h0: rd = e_clkdiv;   4'h1: rd = e_prog;     4'h2: rd = e_pinmap;
      4'h3: rd = e_pincfg & 16'hF7FF;                4'h4: rd = e_shiftcfg;
      4'h5: rd = e_timeout;  4'h6: rd = {1'b0, e_trap}; 4'h7: rd = e_crcpoly;
      4'h8: rd = e_crc;      4'h9: rd = e_x;        4'hA: rd = e_y;
      4'hB: rd = e_isr;      4'hC: rd = e_osr;
      4'hD: rd = {e_pc[5], e_tx_ovf, e_rx_ovf, e_timed_out, e_stalled, e_rx_count, e_tx_count, e_pc[4:0]};
      4'hE: rd = e_time;
      default: rd = e_rx_count == 3'd0 ? 16'h0 : rx_word;
    endcase
  end
  always @(*) if (!f_init && rst_n && sel && re) assert (rdata == rd);

  // H2, H3: the state after the clock
  reg        chk = 1'b0, chk_tick = 1'b0, chk_rst = 1'b0, chk_txo = 1'b0;
  reg [15:0] p_x, p_y, p_isr, p_osr, p_crc, p_crc_x, p_time;
  reg [4:0]  p_isr_cnt, p_osr_cnt, p_delay;
  reg [8:0]  p_pc;
  reg [3:0]  p_page;
  reg [5:0]  p_wake;
  reg        p_annul, p_stalled, p_timed_out, p_rx_ovf, p_tx_ovf;
  reg [2:0]  p_txc, p_rxc;
  reg [15:0] p_prog, p_pinmap, p_pincfg, p_shiftcfg, p_timeout, p_crcpoly, p_crcpoly_x, p_clkdiv;
  reg [14:0] p_trap;
  wire       tick = e_tick && !restart;
  wire       dropped = hpush && (e_tx_count == 3'd4 || dma_push);
  wire       w_status = hwo(4'hD);
  wire [2:0] txc_n = e_tx_count - {2'b0, tick && w_tx_pop} + {2'b0, dma_push}
                     + {2'b0, hpush && !dropped};
  wire [2:0] rxc_n = e_rx_count + {2'b0, tick && w_rx_push} - {2'b0, dma_pop} - {2'b0, c_pop};
  always @(posedge clk) begin
    chk      <= !f_init && rst_n;
    chk_tick <= !f_init && rst_n && tick;
    chk_rst  <= !f_init && rst_n && restart;
    chk_txo  <= !f_init && rst_n && !(flush && hpush);
    // the tick (or nothing)
    if (tick) begin
      p_x <= s_x; p_y <= s_y; p_isr <= s_isr; p_osr <= s_osr; p_crc <= s_crc; p_crc_x <= s_crc_x;
      p_time <= s_time; p_isr_cnt <= s_isr_cnt; p_osr_cnt <= s_osr_cnt; p_delay <= s_delay;
      p_pc <= s_pc; p_page <= s_page; p_wake <= s_wake; p_annul <= s_annul; p_stalled <= s_stalled;
    end else begin
      p_x <= e_x; p_y <= e_y; p_isr <= e_isr; p_osr <= e_osr; p_crc <= e_crc; p_crc_x <= e_crc_x;
      p_time <= e_time; p_isr_cnt <= e_isr_cnt; p_osr_cnt <= e_osr_cnt; p_delay <= e_delay;
      p_pc <= e_pc; p_page <= e_page; p_wake <= e_wake; p_annul <= e_annul; p_stalled <= e_stalled;
    end
    // sticky bits: the new event wins over a clear in the same clock
`ifdef SPEC_MUT_STICKY
    p_timed_out <= ((e_timed_out | (tick && s_timed_out)) & ~(w_status && wdata[12]));
`else
    p_timed_out <= (e_timed_out & ~(w_status && wdata[12])) | (tick && s_timed_out);
`endif
    p_rx_ovf    <= (e_rx_ovf & ~(w_status && wdata[13])) | (tick && s_rx_ovf);
`ifdef SPEC_MUT_DROP
    p_tx_ovf    <= (e_tx_ovf & ~(w_status && wdata[14])) | (hpush && e_tx_count == 3'd4);
`else
    p_tx_ovf    <= (e_tx_ovf & ~(w_status && wdata[14])) | dropped;
`endif
    // FIFO levels; FLUSH last
    p_txc <= flush ? 3'd0 : txc_n;
`ifdef SPEC_MUT_COMMIT
    p_rxc <= flush ? 3'd0 : e_rx_count + {2'b0, tick && w_rx_push} - {2'b0, dma_pop}
                            - {2'b0, hcomm && g_armed};
`else
    p_rxc <= flush ? 3'd0 : rxc_n;
`endif
    // configuration: the host's write, else unchanged
    p_clkdiv   <= hwo(4'h0) ? wdata : e_clkdiv;
    p_prog     <= hwo(4'h1) ? wdata : e_prog;
    p_pinmap   <= hwo(4'h2) ? wdata : e_pinmap;
    p_pincfg   <= hwo(4'h3) ? wdata : e_pincfg;
    p_shiftcfg <= hwo(4'h4) ? wdata : e_shiftcfg;
    p_timeout  <= hwo(4'h5) ? wdata : e_timeout;
    p_trap     <= hwo(4'h6) ? wdata[14:0] : e_trap;
    p_crcpoly  <= hwo(4'h7) ? wdata : e_crcpoly;
    p_crcpoly_x <= (hxw && off == 4'h7) ? wdata : e_crcpoly_x;
    // restart: resets what the register map lists (the values follow below)
    if (restart) begin
      p_x <= e_x; p_y <= e_y; p_crc <= e_crc; p_crc_x <= e_crc_x;
    end
    // the host's write comes last (2.3; X and Y: see host.sh's note)
`ifdef SPEC_MUT_HOSTX
    if (hwo(4'h9) && !(tick && s_x != e_x)) p_x <= wdata;
`else
    if (hwo(4'h9)) p_x <= wdata;
`endif
    if (hwo(4'hA)) p_y <= wdata;
    if (hwo(4'h8)) p_crc <= wdata;
    if (hxw && off == 4'h8) p_crc_x <= wdata;
  end

  always @(*) if (chk) begin
    assert (e_prog == p_prog && e_pinmap == p_pinmap && (e_pincfg & 16'hF7FF) == (p_pincfg & 16'hF7FF));
    assert (e_shiftcfg == p_shiftcfg && e_timeout == p_timeout && e_crcpoly == p_crcpoly);
    assert (e_crcpoly_x == p_crcpoly_x && e_clkdiv == p_clkdiv && e_trap == p_trap);
    assert (e_tx_count == p_txc && e_rx_count == p_rxc);
    assert (e_x == p_x && e_y == p_y && e_crc == p_crc && e_crc_x == p_crc_x);
    assert (e_timed_out == p_timed_out && e_rx_ovf == p_rx_ovf);
    if (chk_txo) assert (e_tx_ovf == p_tx_ovf);
    if (!chk_rst) begin
      assert (e_isr == p_isr && e_isr_cnt == p_isr_cnt);
      assert (e_osr == p_osr && e_osr_cnt == p_osr_cnt);
      assert (e_pc == p_pc && e_delay == p_delay && e_time == p_time);
      assert (e_page == p_page && e_wake == p_wake && e_annul == p_annul);
      assert (e_stalled == p_stalled);
    end else begin
      assert (e_pc == 9'd0 && e_delay == 5'd0 && e_time == 16'd0);
      assert (e_isr == 16'd0 && e_isr_cnt == 5'd0 && e_osr == 16'd0 && e_osr_cnt == 5'd16);
      assert (e_to_cnt == 16'd0 && !e_armed && e_wake == 6'd0 && e_page == 4'd0);
      assert (!e_annul && !e_stalled);
    end
  end

`ifdef HOST_COVER
  always @(*) if (!f_init && rst_n) begin
    cover (tick && hwo(4'h9) && s_x != e_x);             // host and engine write X together
    cover (tick && hwo(4'h8) && s_crc != e_crc);          // ...CRC
    cover (tick && s_timed_out && w_status && wdata[12]); // clear loses to a new trap
    cover (hpush && dma_push);                            // push dropped by a landing word
    cover (hcomm && g_armed && g_taken);                  // commit after the head was taken
    cover (step && !en && e_tick);
    cover (tick && flush && w_rx_push);
  end
`endif

  wire _unused = &{1'b0, s_done, s_trap, hfsel, hw, hwx, dma_wdata, tx_level, rx_level, pc_out, fetch_addr};
endmodule
