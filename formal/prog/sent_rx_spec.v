/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The shipped sent_rx program on the real engine RTL: every falling-edge
// to falling-edge interval is measured exactly.
//
// The host sends the same configuration writes as sw/pemu/host.py
// (pemu.more.sent's, at CLKDIV 0 so an engine tick is a clock) and starts
// the engine. The SENT line, high (pulled up) until the engine has run 4
// clocks, is then ANY waveform whose low and high pulses each last at
// least 2 clocks and whose falling edges are at least `F clocks apart
// (SENT's are hundreds of ticks apart: 12 sensor ticks of 50 engine ticks
// at least). It reaches the engine through the 2-flop input synchronizer,
// as on the chip. Then the RX FIFO gets one word per falling edge, within 7
// clocks of it, and from the second edge on each word is exactly the
// number of clocks since the edge before (the first is meaningless, as the
// program says). The proof drains the FIFO at once, as RX DMA would.
`ifndef F
`define F 6
`endif
module sent_rx_spec (
    input wire clk,
    input wire lv               // the line's next level: any, within the limits above
);
`include "sent_rx.vh"

  localparam SENT = 9;

  // ---- the host: reset, configuration writes, start
  reg [7:0] cyc = 8'd0;
  always @(posedge clk) if (cyc != 8'd255) cyc <= cyc + 8'd1;
  wire rst_n   = cyc != 8'd0;
  wire in_cfg  = cyc >= 8'd1 && cyc <= CFG_N;
  wire [19:0] cw = cfg(cyc[4:0] - 5'd1);
  wire restart = cyc == CFG_N + 1;
  wire started = cyc > CFG_N + 1;

  wire [8:0]  fetch_addr;   // v5: 9-bit PC
  reg  [8:0]  fetch_q = 9'd0;  // v5: the instruction SRAM's address register: the word comes a clock later
  always @(posedge clk) fetch_q <= fetch_addr;
  wire [2:0]  rx_level;
  wire [15:0] rx_word;
  wire        pop = rst_n && rx_level != 3'd0;
  reg         sync1 = 1'b0, sync2 = 1'b0;

  pe_engine u_eng (
      .clk(clk), .rst_n(rst_n), .en(started || restart), .restart(restart),
      .step(1'b0), .flush(1'b0), .freeze(1'b0), .ext(1'b0), .pc_out(),  // v5: no host IMEM writes, no extension bank
      // The chip's host write decode for this engine's base register bank.
      .hw(in_cfg ? (16'h1 << cw[19:16]) : 16'h0), .hwx(2'b00), .hfsel(in_cfg && cw[19:16] == 4'hf),
      .sel(in_cfg), .we(in_cfg), .re(1'b0), .rc(1'b0), .off(cw[19:16]), .wdata(cw[15:0]),
      .rdata(), .fetch_addr(fetch_addr), .instr(rom(fetch_q)),
      .pin_in({6'd0, sync2, 9'd0}), .flags(8'h0),
      .out_mask(), .out_val(), .late_val(), .oe_mask(), .oe_val(),
      .flag_set(), .flag_clr(),
      .dma_push(1'b0), .dma_wdata(16'h0), .dma_pop(pop),
      .tx_level(), .rx_level(rx_level), .rx_word(rx_word),
      .cop_we(), .cop_idx(), .cop_wdata(), .cop_ready(1'b1), .cop_q(16'h0));   // v5: the MAC idle (not the owner)

  // ---- the line
  reg       line = 1'b1;
  reg [7:0] run = 8'd255;        // clocks at the current level
  reg [7:0] since = 8'd255;      // clocks since the last falling edge
  wire      fall = line && !lv;  // the line falls at the next clock
  always @(*) begin
    if (cyc <= CFG_N + 5) assume (lv);
    if (lv != line) assume (run >= 8'd2);
    if (fall) assume (since >= `F - 1);
  end
  always @(posedge clk) begin
    line <= lv;
    sync1 <= line;
    sync2 <= sync1;
    run <= (lv != line) ? 8'd1 : (run != 8'd255 ? run + 8'd1 : run);
    since <= fall ? 8'd0 : (since != 8'd255 ? since + 8'd1 : since);
  end

  // ---- the spec: the intervals, in order
  reg [15:0] now = 16'd0, last = 16'd0;
  reg [15:0] q0, q1;
  reg [1:0]  qn = 2'd0;          // intervals measured, not yet read
  reg [3:0]  edges = 4'd0;
  reg [3:0]  words = 4'd0;
  reg [3:0]  late = 4'd0;        // clocks the oldest edge has waited for its word
  wire edge_now = !line && since == 8'd0 && cyc > CFG_N + 5;  // the clock the line is low

  always @(posedge clk) begin
    now <= now + 16'd1;
    if (edge_now) begin
      last <= now;
      if (edges != 4'd15) edges <= edges + 4'd1;
    end
    case ({edge_now, pop})
      2'b10: begin
        if (qn == 2'd0) q0 <= now - last; else q1 <= now - last;
        qn <= qn + 2'd1;
      end
      2'b01: begin q0 <= q1; qn <= qn - 2'd1; end
      2'b11: begin
        if (qn == 2'd1) q0 <= now - last; else begin q0 <= q1; q1 <= now - last; end
      end
      default: ;
    endcase
    if (pop && words != 4'd15) words <= words + 4'd1;
    late <= (qn != 2'd0 && !pop) || (edge_now && !pop) ? late + 4'd1 : 4'd0;
  end

  always @(*) begin
    if (rst_n && started) begin
      if (pop) begin
        assert (qn != 2'd0);                       // no word without an edge
        if (words != 4'd0) assert (rx_word == q0); // the exact interval
      end
      assert (late <= 4'd7);                       // in the FIFO within 7 clocks
      assert (qn != 2'd3);
    end
  end

  // Reachability: four intervals measured
  always @(*) cover (words == 4'd5);
endmodule
