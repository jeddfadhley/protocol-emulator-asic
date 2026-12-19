/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The added program uart_rx_stream (sw/programs/added/uart_rx_stream.pasm)
// on the real engine RTL, against an 8N1 sender that sends NF frames back to
// back (or with a short idle gap) at any rate inside a stated baud-error
// band. Pre-registration and results: test/uart-rx-stream-formal/.
//
// The host sends the configuration writes of sw/pemu/host.py for CLKDIV 3
// (a bit is 32 clocks), in_base = jmp_pin = RX, in_right, TIMEOUT 15, and
// starts the engine. The RX line idles high; at ANY clock in the first 8
// after start, frame 0 begins. Each frame f is a start bit, 8 data bits of
// ANY value LSB first, and a stop bit; frames 0 .. NF-2 have a high stop bit,
// the last frame's stop bit is ANY (high: a good frame; low: a framing
// error). The line reaches the engine through the 2-flop input synchronizer,
// as on the chip.
//
// Timing. Frame f's start edge falls at clock S_f (S_0 = 0, counted from the
// first edge). Its edge k (k = 1..8: the start of data bit k-1; k = 9: the
// stop bit; k = 10: the end of the stop bit) is at ANY clock in
//     S_f + [floor(32k / (1 + FAST)), ceil(32k / (1 - SLOW))].
// Frame f+1 starts G_f clocks after frame f's edge 10, G_f ANY in 0 .. GAP
// (GAP = 0: strictly back to back). After the last frame's edge 10 the line
// stays high. A sender whose bit lasts 32/(1+e) clocks, e constant in
// -SLOW .. +FAST, with ANY sub-clock phase, has its edges (as the
// synchronizer samples them, at the first clock at or after each edge)
// inside these windows; the windows also allow any jitter that stays inside
// them, and a different rate for every frame. FAST and SLOW are given in
// tenths of a percent (`FAST10`, `SLOW10`).
//
// The spec, for every such stream:
//   - the RX FIFO receives, in order, exactly the bytes of the good frames,
//     each in bits [7:0] with bits [15:8] zero, and no other word;
//   - no word for frame f is pushed before frame f's stop bit begins;
//   - flag 0 is set only if the last frame's stop bit is low, and not
//     before that stop bit begins;
//   - by clock S_{NF-1} + DL, every good byte is in the FIFO and flag 0 has
//     been set if (and only if) the last stop bit was low.
`ifndef NF
`define NF 2
`endif
`ifndef FAST10
`define FAST10 30
`endif
`ifndef SLOW10
`define SLOW10 40
`endif
`ifndef GAP
`define GAP 0
`endif
`ifndef DL
`define DL 400
`endif
`ifndef PROG_VH
`define PROG_VH "uart_rx_stream.vh"
`endif
module uart_rx_stream_spec (
    input wire                  clk,
    input wire                  go,                 // frame 0 starts now (any clock)
    input wire [8*`NF-1:0]      data_in,            // frame f's byte: any value
    input wire                  stop_in,            // the last frame's stop bit
    input wire [50*`NF-1:0]     off_in,             // frame f, edge k: offset in its window
    input wire [6*`NF-1:0]      gap_in              // idle clocks after frame f
);
`include `PROG_VH

  localparam RX = 11;
  localparam NF = `NF;
  localparam TW = 12;                // width of a frame clock

  // edge k's window, relative to its frame's start edge
  function integer lo(input integer k);
    lo = (32 * k * 1000) / (1000 + `FAST10);
  endfunction
  function integer hi(input integer k);
    hi = (32 * k * 1000 + (1000 - `SLOW10) - 1) / (1000 - `SLOW10);
  endfunction

  reg [8*NF-1:0]  data;
  reg             stop_last;
  reg [50*NF-1:0] off;
  reg [6*NF-1:0]  gap;
  reg             chosen = 1'b0;
  always @(posedge clk)
    if (!chosen) begin
      data <= data_in; stop_last <= stop_in; off <= off_in; gap <= gap_in; chosen <= 1'b1;
    end

  // ---- the host: reset, configuration writes, start (as in uart_rx_spec.v)
  reg [8:0] cyc = 9'd0;
  always @(posedge clk) if (cyc != 9'd511) cyc <= cyc + 9'd1;
  wire rst_n   = cyc != 9'd0;
  wire in_cfg  = cyc >= 9'd1 && cyc <= CFG_N;
  wire [19:0] cw = cfg(cyc[4:0] - 5'd1);
  wire restart = cyc == CFG_N + 1;
  wire started = cyc > CFG_N + 1;

  wire [8:0]  fetch_addr;
  reg  [8:0]  fetch_q = 9'd0;  // the instruction SRAM's address register
  always @(posedge clk) fetch_q <= fetch_addr;
  wire [2:0]  rx_level;
  wire [15:0] rx_word;
  wire [7:0]  flag_set;
  wire        pop = rst_n && rx_level != 3'd0;
  reg         sync1 = 1'b0, sync2 = 1'b0;   // pe_core resets them to 0

  pe_engine u_eng (
      .clk(clk), .rst_n(rst_n), .en(started || restart), .restart(restart),
      .step(1'b0), .flush(1'b0), .freeze(1'b0), .ext(1'b0), .pc_out(),
      .hw(in_cfg ? (16'h1 << cw[19:16]) : 16'h0), .hwx(2'b00), .hfsel(in_cfg && cw[19:16] == 4'hf),
      .sel(in_cfg), .we(in_cfg), .re(1'b0), .rc(1'b0), .off(cw[19:16]), .wdata(cw[15:0]),
      .rdata(), .fetch_addr(fetch_addr), .instr(rom(fetch_q)),
      .pin_in({4'd0, sync2, 11'd0}), .flags(8'h0),
      .out_mask(), .out_val(), .late_val(), .oe_mask(), .oe_val(),
      .flag_set(flag_set), .flag_clr(),
      .dma_push(1'b0), .dma_wdata(16'h0), .dma_pop(pop),
      .tx_level(), .rx_level(rx_level), .rx_word(rx_word),
      .cop_we(), .cop_idx(), .cop_wdata(), .cop_ready(1'b1), .cop_q(16'h0));

  reg [3:0] words = 4'd0;
  reg       flagged = 1'b0;

  // ---- the sender
  reg          on = 1'b0;           // frame 0 has started
  reg [TW-1:0] t = {TW{1'b0}};      // clock since frame 0's start edge
  reg [3:0]    wait_go = 4'd0;
  wire         begin_now = started && !on && go;
  wire [TW-1:0] tn = begin_now ? {TW{1'b0}} : t;
  always @(*) if (started && !on && wait_go == 4'd8) assume (go);

  // the offsets lie in their windows, the gaps in 0 .. GAP
  always @(*) begin : b1
    integer f, k;
    for (f = 0; f < NF; f = f + 1) begin
      for (k = 1; k <= 10; k = k + 1)
        assume (off[50*f + 5*(k-1) +: 5] <= hi(k) - lo(k));
      assume (gap[6*f +: 6] <= `GAP);
    end
  end

  // absolute edge times: es[f] = S_f, ed[f][k] = edge k of frame f
  // (flat vectors: es[f] is esv[TW*f +: TW], ed[f][k] is edv[TW*(10*f+k-1) +: TW])
  reg [TW*(NF+1)-1:0] esv;
  reg [TW*10*NF-1:0]  edv;
  always @(*) begin : b2
    integer f, k;
    esv[0 +: TW] = {TW{1'b0}};
    for (f = 0; f < NF; f = f + 1) begin
      for (k = 1; k <= 10; k = k + 1)
        edv[TW*(10*f+k-1) +: TW] = esv[TW*f +: TW] + lo(k) + off[50*f + 5*(k-1) +: 5];
      esv[TW*(f+1) +: TW] = edv[TW*(10*f+9) +: TW] + gap[6*f +: 6];
    end
  end
  wire [TW-1:0] s_last = esv[TW*(NF-1) +: TW];
  wire [TW-1:0] stop_last_edge = edv[TW*(10*(NF-1)+8) +: TW];
  // frame `words`'s stop-bit edge (edge 9)
  reg  [TW-1:0] stop_edge_w;
  always @(*) begin : b3
    integer f, k;
    stop_edge_w = {TW{1'b1}};
    for (f = 0; f < NF; f = f + 1)
      if (words == f) stop_edge_w = edv[TW*(10*f+8) +: TW];
  end

  // the line at frame clock tn
  reg       line;
  reg [3:0] nb;
  always @(*) begin : b4
    integer f, k;
    f = 0; k = 0;
    line = 1'b1;
    nb = 4'd0;
    if (on || begin_now)
      for (f = 0; f < NF; f = f + 1)
        if (tn >= esv[TW*f +: TW]) begin
          nb = 4'd0;
          for (k = 1; k <= 10; k = k + 1)
            if (tn >= edv[TW*(10*f+k-1) +: TW]) nb = k;
          line = (nb == 4'd0) ? 1'b0 :
                 (nb <= 4'd8) ? data[8*f + nb - 1] :
                 (nb == 4'd9) ? (f == NF - 1 ? stop_last : 1'b1) : 1'b1;
        end
  end

  always @(posedge clk) begin
    sync1 <= line;
    sync2 <= sync1;
    if (begin_now) begin on <= 1'b1; t <= 1; end
    else if (on && t != {TW{1'b1}}) t <= t + 1'b1;
    if (started && !on) wait_go <= wait_go + 4'd1;
  end

  // ---- the spec
  always @(posedge clk) begin
    if (pop) words <= words + 4'd1;
    if (started && flag_set[0]) flagged <= 1'b1;
  end
  wire [3:0] ngood = stop_last ? NF : NF - 1;

  always @(*) begin
    if (rst_n && started) begin
      if (pop) begin
        assert (on && words < ngood);
        if (words < ngood) begin
          assert (rx_word == {8'h00, data[8*words +: 8]});
          assert (t >= stop_edge_w);
        end
      end
      if (flag_set[0]) assert (on && !stop_last && t >= stop_last_edge);
      if (on && t >= s_last + `DL) begin
        assert (words == ngood);
        assert (flagged == !stop_last);
      end
    end
  end

  // Reachability: the cover runs pin one concrete stream (every edge at the
  // early or late end of its window, alternately, and the largest gap) and
  // check that the end of the stream is reached with every byte received.
`ifdef COVER_STOP
  always @(*) begin : bc
    integer f, k;
    f = 0; k = 0;
    if (chosen) begin
      assume (stop_last == `COVER_STOP);
      for (f = 0; f < NF; f = f + 1) begin
        assume (data[8*f +: 8] == (8'hA5 ^ f));
        assume (gap[6*f +: 6] == `GAP);
        for (k = 1; k <= 10; k = k + 1)
          assume (off[50*f + 5*(k-1) +: 5] == (((k + f) % 2) ? hi(k) - lo(k) : 0));
      end
    end
  end
  always @(*) if (started && !on) assume (go);
`endif
  always @(*) cover (on && t == s_last + `DL && words == ngood && flagged == !stop_last);
endmodule
