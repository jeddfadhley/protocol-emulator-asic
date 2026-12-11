/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The shipped ws2812 program on the real engine RTL, against the WS2812
// (NeoPixel) line code.
//
// The host sends the same configuration writes as sw/pemu/host.py (the
// `ws2812` scenario's: out_base = LED pin, autopull, pull_thresh 8),
// queues one LED's colour, G R B, as three FIFO words of ANY value, and
// starts the engine. The data pin must then be exactly: low until the
// frame; for each of the 24 bits, MSB of G first, a fixed 11-tick bit
// period, high for 3 ticks and low for 8 (a 0) or high for 6 and low for 5
// (a 1); then low for good (the LEDs latch). CLKDIV = 0 here, so a tick is
// a clock; ticks are CLKDIV + 1 clocks apart for any CLKDIV (formal/run.sh),
// so at the real setting (CLKDIV 5 at 50 MHz) that is 360/960 ns for a 0
// and 720/600 ns for a 1, 1.32 us a bit, inside the WS2812B V5 datasheet
// (T0H 220-380, T1H 580-1000, T0L and T1L 580-1000 ns; docs/spec-audit.md).
module ws2812_spec (
    input wire       clk,
    input wire [7:0] g_in,      // the colour: any value
    input wire [7:0] r_in,
    input wire [7:0] b_in
);
`include "ws2812.vh"

  localparam LED = 13;

  reg [23:0] grb;               // chosen once, at the start
  reg        grb_set = 1'b0;

  // ---- the host: reset, configuration, three pushes, start
  reg [8:0] cyc = 9'd0;
  always @(posedge clk) if (cyc != 9'd511) cyc <= cyc + 9'd1;
  wire rst_n   = cyc != 9'd0;
  wire in_cfg  = cyc >= 9'd1 && cyc <= CFG_N;
  wire [19:0] cw = cfg(cyc[4:0] - 5'd1);
  wire push0 = cyc == CFG_N + 1, push1 = cyc == CFG_N + 2, push2 = cyc == CFG_N + 3;
  wire restart = cyc == CFG_N + 4;
  wire started = cyc > CFG_N + 4;

  always @(posedge clk)
    if (!grb_set) begin grb <= {g_in, r_in, b_in}; grb_set <= 1'b1; end

  wire        sel   = in_cfg || push0 || push1 || push2;
  wire [3:0]  off   = in_cfg ? cw[19:16] : 4'hF;
  wire [15:0] wdata = in_cfg ? cw[15:0] :
                      {push0 ? grb[23:16] : push1 ? grb[15:8] : grb[7:0], 8'h00};

  wire [8:0]  fetch_addr;   // v5: 9-bit PC
  reg  [8:0]  fetch_q = 9'd0;  // v5: the instruction SRAM's address register: the word comes a clock later
  always @(posedge clk) fetch_q <= fetch_addr;
  wire [15:0] out_mask, out_val;

  pe_engine u_eng (
      .clk(clk), .rst_n(rst_n), .en(started || restart), .restart(restart),
      .step(1'b0), .flush(1'b0), .freeze(1'b0), .ext(1'b0), .pc_out(),  // v5: no host IMEM writes, no extension bank
      // The chip's host write decode for this engine's base register bank.
      .hw(sel ? (16'h1 << off) : 16'h0), .hwx(2'b00), .hfsel(sel && off == 4'hf),
      .sel(sel), .we(sel), .re(1'b0), .rc(1'b0), .off(off), .wdata(wdata), .rdata(),
      .fetch_addr(fetch_addr), .instr(rom(fetch_q)),
      .pin_in(16'h0), .flags(8'h0),
      .out_mask(out_mask), .out_val(out_val), .late_val(), .oe_mask(), .oe_val(),
      .flag_set(), .flag_clr(),
      .dma_push(1'b0), .dma_wdata(16'h0), .dma_pop(1'b0),
      .tx_level(), .rx_level(), .rx_word(),
      .cop_we(), .cop_idx(), .cop_wdata(), .cop_ready(1'b1), .cop_q(16'h0));   // v5: the MAC idle (not the owner)

  // ---- the data pin, as pe_core holds it (low after reset)
  reg line = 1'b0;
  always @(posedge clk) if (out_mask[LED]) line <= out_val[LED];

  // ---- the spec: each bit starts where the previous one ended and lasts
  // 11 clocks; a 0 is high 3 clocks and low 8, a 1 high 6 and low 5
  reg       on = 1'b0;          // the frame has started
  reg [4:0] k = 5'd0;           // bit number
  reg [3:0] ph = 4'd0;          // clock within the bit
  reg [5:0] lat = 6'd0;         // clocks from start to the first rise

  wire first = !on && line;
  wire [4:0] kk = first ? 5'd0 : k;
  wire [3:0] pp = first ? 4'd0 : ph;
  wire       bit_v = grb[5'd23 - kk];
  wire       want  = (kk < 5'd24) && (pp < (bit_v ? 4'd6 : 4'd3));

  always @(posedge clk) begin
    if (started && !on && !line && lat != 6'd63) lat <= lat + 6'd1;
    if (first) begin on <= 1'b1; ph <= 4'd1; end
    else if (on && k < 5'd24) begin
      if (ph == 4'd10) begin ph <= 4'd0; k <= k + 5'd1; end
      else ph <= ph + 4'd1;
    end
  end

  always @(*) begin
    if (rst_n && started) begin
      if (!on && !first) assert (!line);      // low before the frame
      if (on || first) assert (line == want); // each bit's waveform, then low
      assert (lat <= 6'd5);                   // the frame starts promptly (the
                                              // first bit's low lead-in, 4, + 1)
    end
  end

  // Reachability: all 24 bits are sent and checked
  always @(*) cover (on && k == 5'd24 && ph == 4'd0 && grb[0] && grb[23]);
`ifdef COVER
  // the cover run pins the colour to one value (quick to solve)
  always @(*) assume (g_in == 8'hA5 && r_in == 8'h3C && b_in == 8'h81);
`endif
endmodule
