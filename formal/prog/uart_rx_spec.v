/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The shipped uart_rx program on the real engine RTL, against an 8N1
// sender whose edges are anywhere within +-E clocks of where they belong.
//
// The host sends the same configuration writes as sw/pemu/host.py (the
// `uart_rx` scenario's: CLKDIV 3, so a bit is 32 clocks; in_base = jmp_pin
// = RX, in_right) and starts the engine. The RX line idles high; at ANY
// clock in the first 8 after start a frame begins: a start bit, 8 data bits
// of ANY value LSB first, and a stop bit that is either high (a good frame)
// or low (a framing error), then idle high. The start bit falls at clock 0
// of the frame; every later edge k (k = 1..10, the start of data bit k - 1,
// of the stop bit at k = 9, of the idle line at k = 10) is at ANY clock
// within 32k +- E. E = 12 (37% of a bit at every edge; a constant baud
// error within -4.0% .. +5.5% stays inside it: below). The line reaches the
// engine through the 2-flop input synchronizer, as on the chip. Then:
//
//   - a good frame puts exactly its byte in the RX FIFO, in bits [7:0],
//     by clock 330 of the frame, and sets no framing-error flag;
//   - a framing error sets flag 0 by clock 330 and puts nothing in the
//     RX FIFO;
//   - nothing is received before the frame.
`ifndef E
`define E 12
`endif
module uart_rx_spec (
    input wire        clk,
    input wire        go,          // the frame starts now (any clock)
    input wire [7:0]  data_in,     // its byte: any value
    input wire        stop_in,     // its stop bit: high (good) or low (error)
    input wire [49:0] err_in       // edge k's offset, k = 1..10: 5-bit signed
);
`include "uart_rx.vh"

  localparam RX = 11;

  reg [7:0]  data;
  reg        stop_ok;
  reg [49:0] err;
  reg        chosen = 1'b0;
  always @(posedge clk)
    if (!chosen) begin data <= data_in; stop_ok <= stop_in; err <= err_in; chosen <= 1'b1; end

  // ---- the host: reset, configuration writes, start
  reg [8:0] cyc = 9'd0;
  always @(posedge clk) if (cyc != 9'd511) cyc <= cyc + 9'd1;
  wire rst_n   = cyc != 9'd0;
  wire in_cfg  = cyc >= 9'd1 && cyc <= CFG_N;
  wire [19:0] cw = cfg(cyc[4:0] - 5'd1);
  wire restart = cyc == CFG_N + 1;
  wire started = cyc > CFG_N + 1;

  wire [8:0]  fetch_addr;   // v5: 9-bit PC
  reg  [8:0]  fetch_q = 9'd0;  // v5: the instruction SRAM's address register: the word comes a clock later
  always @(posedge clk) fetch_q <= fetch_addr;
  wire [2:0]  rx_level;
  wire [15:0] rx_word;
  wire [7:0]  flag_set;
  wire        pop = rst_n && rx_level != 3'd0;
  reg         sync1 = 1'b0, sync2 = 1'b0;   // pe_core resets them to 0

  pe_engine u_eng (
      .clk(clk), .rst_n(rst_n), .en(started || restart), .restart(restart),
      .step(1'b0), .flush(1'b0), .freeze(1'b0), .ext(1'b0), .pc_out(),  // v5: no host IMEM writes, no extension bank
      // The chip's host write decode for this engine's base register bank.
      .hw(in_cfg ? (16'h1 << cw[19:16]) : 16'h0), .hwx(2'b00), .hfsel(in_cfg && cw[19:16] == 4'hf),
      .sel(in_cfg), .we(in_cfg), .re(1'b0), .rc(1'b0), .off(cw[19:16]), .wdata(cw[15:0]),
      .rdata(), .fetch_addr(fetch_addr), .instr(rom(fetch_q)),
      .pin_in({4'd0, sync2, 11'd0}), .flags(8'h0),
      .out_mask(), .out_val(), .late_val(), .oe_mask(), .oe_val(),
      .flag_set(flag_set), .flag_clr(),
      .dma_push(1'b0), .dma_wdata(16'h0), .dma_pop(pop),
      .tx_level(), .rx_level(rx_level), .rx_word(rx_word),
      .cop_we(), .cop_idx(), .cop_wdata(), .cop_ready(1'b1), .cop_q(16'h0));   // v5: the MAC idle (not the owner)

  // ---- the sender
  reg        on = 1'b0;           // the frame has started
  reg [8:0]  t = 9'd0;            // clock of the frame
  reg [3:0]  wait_go = 4'd0;
  wire       begin_now = started && !on && go;
  wire [8:0] tn = begin_now ? 9'd0 : t;
  always @(*) if (started && !on && wait_go == 4'd8) assume (go);

  function signed [9:0] edge_at(input [3:0] k);
    reg [4:0] e;
    begin
      e = err[5 * (k - 4'd1) +: 5];
      edge_at = $signed({1'b0, k, 5'b00000}) + $signed({{5{e[4]}}, e});
    end
  endfunction
  // the error lies in -E..E; edges keep their order since E < 16
  integer i;
  always @(*) for (i = 0; i < 10; i = i + 1)
    assume ($signed(err[5*i +: 5]) <= `E && $signed(err[5*i +: 5]) >= -`E);

  // number of edges passed at frame clock tt
  function [3:0] nbits(input [8:0] tt);
    integer k;
    begin
      nbits = 4'd0;
      for (k = 1; k <= 10; k = k + 1)
        if ($signed({1'b0, tt}) >= edge_at(k)) nbits = k;
    end
  endfunction
  wire [3:0] nb = nbits(tn);
  wire line = !(on || begin_now) ? 1'b1 :
              (nb == 4'd0) ? 1'b0 :
              (nb <= 4'd8) ? data[nb - 4'd1] :
              (nb == 4'd9) ? stop_ok : 1'b1;

  always @(posedge clk) begin
    sync1 <= line;
    sync2 <= sync1;
    if (begin_now) begin on <= 1'b1; t <= 9'd1; end
    else if (on && t != 9'd511) t <= t + 9'd1;
    if (started && !on) wait_go <= wait_go + 4'd1;
  end

  // ---- the spec
  reg [1:0] words = 2'd0;
  reg       flagged = 1'b0;
  always @(posedge clk) begin
    if (pop) words <= words + 2'd1;
    if (started && flag_set[0]) flagged <= 1'b1;
  end

  always @(*) begin
    if (rst_n && started) begin
      if (pop) begin
        assert (on && stop_ok && words == 2'd0);
        assert (rx_word == {8'h00, data});
      end
      if (flag_set[0]) assert (on && !stop_ok);
      if (on && t >= 9'd330) begin
        if (stop_ok) assert (words == 2'd1);
        else assert (flagged);
      end
    end
  end

  // Reachability: a good frame and a framing error are both checked.
  // The cover runs (formal/prog/run.sh) pin the inputs to one concrete
  // frame each, with every edge as far off as allowed (alternately late
  // and early), which is quick to solve; any one run suffices to show that
  // the checks are reached.
`ifdef COVER_STOP
  always @(*) if (chosen) begin
    assume (data == 8'hA5 && stop_ok == `COVER_STOP);
    assume (err == {5'd`E, -5'sd`E, 5'd`E, -5'sd`E, 5'd`E, -5'sd`E, 5'd`E, -5'sd`E, 5'd`E, -5'sd`E});
  end
  always @(*) if (started && !on) assume (go);
`endif
  always @(*) cover (on && t == 9'd330 && (stop_ok ? words == 2'd1 : flagged));
endmodule
