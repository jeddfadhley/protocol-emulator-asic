/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The shipped uart_tx program on the real engine RTL, against the UART spec.
//
// The host sends the same configuration writes as sw/pemu/host.py, starts
// the engine, then pushes up to two bytes of ANY value at ANY clocks.
// Bounded: formal/prog/run.sh checks 110 clocks from reset, which covers a
// complete frame of every byte value pushed at any time in the first 15
// clocks after start, and every partial frame after that. The
// TX line must then be exactly an 8N1 frame per byte, in order: low for
// 8 ticks (start), each data bit LSB first for exactly 8 ticks, then high
// (stop) for at least 8 ticks, with no glitch anywhere, no frame that was
// not asked for, and each frame starting within 3 clocks of its byte being
// available. (CLKDIV = 0 here; ticks are CLKDIV + 1 clocks apart for any
// CLKDIV, proven in formal/run.sh.)
`ifdef UART_TX_MIN
module uart_tx_min_spec (
`else
module uart_tx_spec (
`endif
    input wire       clk,
    input wire       push_req,   // the host pushes a byte now (any clock)
    input wire [7:0] push_byte   // any value
);
`ifdef UART_TX_MIN
`include "uart_tx_min.vh"
`else
`include "uart_tx.vh"
`endif

  localparam TX = 8;

  // ---- the host: reset, configuration writes, start, then pushes
  reg [5:0] cyc = 6'd0;
  always @(posedge clk) if (cyc != 6'd63) cyc <= cyc + 6'd1;
  wire rst_n   = cyc != 6'd0;
  wire in_cfg  = cyc >= 6'd1 && cyc <= CFG_N;
  wire [19:0] cw = cfg(cyc[4:0] - 5'd1);
  wire started = cyc > CFG_N + 1;
  wire restart = cyc == CFG_N + 1;

  reg [1:0] pushes = 2'd0;         // at most two bytes in this proof
  wire [2:0] tx_level;
  wire do_push = started && push_req && pushes != 2'd2 && tx_level != 3'd4;

  wire        sel   = in_cfg || do_push;
  wire        we    = sel;
  wire [3:0]  off   = in_cfg ? cw[19:16] : 4'hF;
  wire [15:0] wdata = in_cfg ? cw[15:0] : {8'h00, push_byte};

  wire [8:0]  fetch_addr;   // v5: 9-bit PC
  reg  [8:0]  fetch_q = 9'd0;  // v5: the instruction SRAM's address register: the word comes a clock later
  always @(posedge clk) fetch_q <= fetch_addr;
  wire [15:0] out_mask, out_val;

  pe_engine u_eng (
      .clk(clk), .rst_n(rst_n), .en(started || restart), .restart(restart),
      .step(1'b0), .flush(1'b0), .freeze(1'b0), .ext(1'b0), .pc_out(),  // v5: no host IMEM writes, no extension bank
      // The chip's host write decode for this engine's base register bank.
      .hw(sel ? (16'h1 << off) : 16'h0), .hwx(2'b00), .hfsel(sel && off == 4'hf),
      .sel(sel), .we(we), .re(1'b0), .rc(1'b0), .off(off), .wdata(wdata), .rdata(),
      .fetch_addr(fetch_addr), .instr(rom(fetch_q)),
      .pin_in(16'h0), .flags(8'h0),
      .out_mask(out_mask), .out_val(out_val), .late_val(), .oe_mask(), .oe_val(),
      .flag_set(), .flag_clr(),
      .dma_push(1'b0), .dma_wdata(16'h0), .dma_pop(1'b0),
      .tx_level(tx_level), .rx_level(), .rx_word(),
      .cop_we(), .cop_idx(), .cop_wdata(), .cop_ready(1'b1), .cop_q(16'h0));   // v5: the MAC idle (not the owner)

  // ---- the TX pin (the host set it high before starting, as uart_tx asks)
  reg line = 1'b1;
  always @(posedge clk) if (out_mask[TX]) line <= out_val[TX];

  // ---- the spec: a queue of bytes asked for, and a frame checker
  reg [7:0] q0, q1;
  reg [1:0] qn = 2'd0;
  reg       busy = 1'b0;   // inside a frame
  reg [6:0] t;             // clocks since the frame's start bit began
  reg [7:0] cur;           // the byte being sent
  reg [2:0] wait_cnt = 3'd0;

  wire starting = !busy && !line;            // the line falls: a start bit
  wire [6:0] tt = starting ? 7'd0 : t;
  wire [7:0] cb = starting ? q0 : cur;
  // the level the spec requires at clock tt of the frame
  wire expect = (tt < 7'd8) ? 1'b0 : (tt < 7'd72) ? cb[(tt - 7'd8) >> 3] : 1'b1;

  always @(posedge clk) begin
    if (do_push) begin
      pushes <= pushes + 2'd1;
    end
    // queue update (push at the back, pop at a start)
    case ({do_push, starting})
      2'b10: begin
        if (qn == 2'd0) q0 <= push_byte; else q1 <= push_byte;
        qn <= qn + 2'd1;
      end
      2'b01: begin q0 <= q1; qn <= qn - 2'd1; end
      2'b11: begin
        if (qn == 2'd1) q0 <= push_byte; else begin q0 <= q1; q1 <= push_byte; end
      end
      default: ;
    endcase
    if (starting) begin busy <= 1'b1; t <= 7'd1; cur <= q0; end
    else if (busy) begin
      t <= t + 7'd1;
      if (t == 7'd79) busy <= 1'b0;   // after 8 ticks of stop bit
    end
    wait_cnt <= (!busy && !starting && qn != 2'd0) ? wait_cnt + 3'd1 : 3'd0;
  end

  always @(*) begin
    if (rst_n && started) begin
      if (starting) assert (qn != 2'd0);       // no frame without a byte
      if (busy || starting) assert (line == expect);
      if (!busy && !starting) assert (line);   // idle (and stop bits) are high
      assert (wait_cnt <= 3'd3);               // a waiting byte starts promptly
    end
  end

  // Reachability (formal/prog/run.sh checks it): a whole frame really is
  // sent and checked, so the assertions above are not vacuous
  always @(*) cover (pushes != 2'd0 && busy && t == 7'd79);
endmodule
