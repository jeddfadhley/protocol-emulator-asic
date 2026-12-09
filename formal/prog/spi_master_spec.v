/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The shipped spi_master program on the real engine RTL, against SPI
// mode 0 (CPOL = 0, CPHA = 0, MSB first), at CLKDIV `DIV (formal/prog/run.sh
// runs 0 to 3).
//
// The host sends the same configuration writes as sw/pemu/host.py (the
// `spi` scenario's: autopull + autopush, 8-bit thresholds) with CLKDIV
// `DIV, starts the engine, then pushes up to two bytes of
// ANY value at ANY clocks (at CLKDIV 0; with FIXPUSH, the slower runs, two
// bytes on the first two clocks after start, so they go back to back). A device of ANY two bytes answers on MISO: after
// each SCK falling edge it may take ANY time up to 4 * (CLKDIV + 1) - 2
// clocks (the documented limit) to present its next bit, and MISO is ANY
// value (garbage) meanwhile. MISO reaches the engine through the 2-flop
// input synchronizer, as on the chip. T = CLKDIV + 1 clocks is one tick.
// The pins must then be exactly SPI mode 0:
//
//   - SCK idles low; each byte is exactly 8 SCK pulses, high for exactly
//     2T and low for exactly 2T between them (at least 2T between bytes);
//   - MOSI at each rising edge is the byte's next bit, MSB first; it was
//     set up at least T before the edge and does not change while SCK is
//     high or on the clock SCK falls (held at least 2T);
//   - no SCK pulse without a byte; a waiting byte starts within 4T;
//   - the program never drives CS or any pin direction (CS is the host's);
//   - each byte read is exactly the device's byte, in order, and it is
//     in the RX FIFO within 2T of the byte's last falling edge.
`ifndef DIV
`define DIV 0
`endif
`ifndef COVN
`define COVN 2
`endif
module spi_master_spec (
    input wire       clk,
    input wire       push_req,   // the host pushes a byte now (any clock)
    input wire [7:0] push_byte,  // any value
    input wire [15:0] dev_in,    // the device's two bytes: any value
    input wire       garbage,    // MISO while the device is changing it
    input wire [4:0] dly_in      // the device's delay after this fall
);
`include "spi_master.vh"

  localparam SCK = 0, MOSI = 1, MISO = 2, CS = 3;

  reg [15:0] dev;
  reg        chosen = 1'b0;
  always @(posedge clk)
    if (!chosen) begin dev <= dev_in; chosen <= 1'b1; end
  wire [3:0] div = `DIV;
  wire [7:0] T = {4'd0, div} + 8'd1;

  // ---- the host: reset, configuration writes, start, then pushes
  reg [7:0] cyc = 8'd0;
  always @(posedge clk) if (cyc != 8'd255) cyc <= cyc + 8'd1;
  wire rst_n   = cyc != 8'd0;
  wire in_cfg  = cyc >= 8'd1 && cyc <= CFG_N;
  wire [19:0] cw = cfg(cyc[4:0] - 5'd1);
  wire started = cyc > CFG_N + 1;
  wire restart = cyc == CFG_N + 1;

  reg [1:0] pushes = 2'd0;
`ifdef FIXPUSH
  // the slower runs: two bytes pushed on the first two clocks after start
  wire do_push = cyc == CFG_N + 2 || cyc == CFG_N + 3;
`else
  wire do_push = started && push_req && pushes != 2'd2;
`endif

  wire        sel   = in_cfg || do_push;
  wire [3:0]  off   = in_cfg ? cw[19:16] : 4'hF;
  wire [15:0] wdata = !in_cfg ? {push_byte, 8'h00} :
                      (cw[19:16] == 4'h0) ? {12'd0, div} : cw[15:0];

  wire [8:0]  fetch_addr;   // v5: 9-bit PC
  reg  [8:0]  fetch_q = 9'd0;  // v5: the instruction SRAM's address register: the word comes a clock later
  always @(posedge clk) fetch_q <= fetch_addr;
  wire [15:0] out_mask, out_val, oe_mask;
  wire [2:0]  rx_level;
  wire [15:0] rx_word;
  wire        pop = rst_n && rx_level != 3'd0;

  // ---- MISO: the device, then the chip's 2-flop synchronizer
  reg  sync1 = 1'b0, sync2 = 1'b0;

  pe_engine u_eng (
      .clk(clk), .rst_n(rst_n), .en(started || restart), .restart(restart),
      .step(1'b0), .flush(1'b0), .freeze(1'b0), .ext(1'b0), .pc_out(),  // v5: no host IMEM writes, no extension bank
      // The chip's host write decode for this engine's base register bank.
      .hw(sel ? (16'h1 << off) : 16'h0), .hwx(2'b00), .hfsel(sel && off == 4'hf),
      .sel(sel), .we(sel), .re(1'b0), .rc(1'b0), .off(off), .wdata(wdata), .rdata(),
      .fetch_addr(fetch_addr), .instr(rom(fetch_q)),
      .pin_in({13'd0, sync2, 2'b00}), .flags(8'h0),
      .out_mask(out_mask), .out_val(out_val), .late_val(), .oe_mask(oe_mask), .oe_val(),
      .flag_set(), .flag_clr(),
      .dma_push(1'b0), .dma_wdata(16'h0), .dma_pop(pop),
      .tx_level(), .rx_level(rx_level), .rx_word(rx_word),
      .cop_we(), .cop_idx(), .cop_wdata(), .cop_ready(1'b1), .cop_q(16'h0));   // v5: the MAC idle (not the owner)

  // ---- SCK and MOSI as pe_core holds them (low after reset)
  reg sck = 1'b0, mosi = 1'b0, sck_p = 1'b0, mosi_p = 1'b0;
  always @(posedge clk) begin
    sck_p <= sck;
    mosi_p <= mosi;
    if (out_mask[SCK]) sck <= out_val[SCK];
    if (out_mask[MOSI]) mosi <= out_val[MOSI];
  end
  wire rise = sck && !sck_p, fall = !sck && sck_p;

  // ---- the device. A falling edge shows on the pad from the clock the
  // engine writes it (clock 0); the device's next bit is sampled correctly
  // by every clock edge at least A clocks later, A = 1 .. 4T - 2 (ANY, per
  // fall), and MISO is ANY value before that: in clocks 0 .. A - 2.
  reg [4:0] falls = 5'd0;       // SCK falling edges before this clock
  reg [4:0] dly = 5'd0;         // this bit's A - 1
  reg [7:0] since = 8'd255;     // clocks since the last fall
  wire [4:0] dly_now   = fall ? dly_in : dly;
  wire [7:0] since_now = fall ? 8'd0 : since;
  wire [4:0] fnow = falls + {4'd0, fall};
  wire dev_bit = dev[4'd15 - fnow[3:0]];
  wire miso = (fnow < 5'd16 && since_now < {3'd0, dly_now}) ? garbage : dev_bit;
`ifdef SLOWDEV
  always @(*) assume ({3'd0, dly_in} <= 8'd4 * T - 8'd2);  // one clock too slow
`else
  always @(*) assume ({3'd0, dly_in} <= 8'd4 * T - 8'd3);
`endif
  always @(posedge clk) begin
    sync1 <= miso;
    sync2 <= sync1;
    if (fall) begin
      falls <= falls + 5'd1;
      dly <= dly_in;
      since <= 8'd1;
    end else if (since != 8'd255) since <= since + 8'd1;
  end

  // ---- the spec
  reg [7:0] q0, q1;              // bytes asked for, not yet started
  reg [1:0] qn = 2'd0;
  reg [7:0] cur;                 // the byte being sent
  reg [3:0] nbit = 4'd0;         // rising edges so far in this byte
  reg [7:0] run = 8'd0;          // clocks SCK has been at its level
  reg [7:0] age = 8'd0;          // clocks MOSI has been at its level
  reg [7:0] wait_cnt = 8'd0;
  reg [1:0] got = 2'd0;          // bytes read from the RX FIFO
  reg [7:0] rx_wait = 8'd0;      // clocks since the last byte's last fall

  wire bstart = rise && nbit == 4'd0;
  wire [7:0] cb = bstart ? q0 : cur;
  wire [2:0] bi = bstart ? 3'd7 : 3'd7 - nbit[2:0];

  always @(posedge clk) begin
    if (do_push) pushes <= pushes + 2'd1;
    case ({do_push, bstart})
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
    if (bstart) cur <= q0;
    if (rise) nbit <= (nbit == 4'd7) ? 4'd8 : nbit + 4'd1;
    if (fall && nbit == 4'd8) nbit <= 4'd0;
    run <= (sck != sck_p) ? 8'd1 : (run != 8'd255 ? run + 8'd1 : run);
    age <= (mosi != mosi_p) ? 8'd1 : (age != 8'd255 ? age + 8'd1 : age);
    wait_cnt <= (!sck && nbit == 4'd0 && qn != 2'd0 && started) ? wait_cnt + 8'd1 : 8'd0;
    if (pop) got <= got + 2'd1;
    if (fall && nbit == 4'd8 && !pop) rx_wait <= 8'd1;
    else if (pop) rx_wait <= 8'd0;
    else if (rx_wait != 8'd0 && rx_wait != 8'd255) rx_wait <= rx_wait + 8'd1;
  end

  always @(*) begin
    if (rst_n && started) begin
      assert (!out_mask[CS] && oe_mask == 16'h0);    // CS and directions: the host's
      if (bstart) assert (qn != 2'd0);              // no pulse without a byte
      if (rise) begin
        assert (mosi == cb[bi]);                    // the right bit, MSB first
        assert (age >= T);                          // set up at least a tick
        if (nbit != 4'd0) assert (run == 8'd2 * T); // low 2 ticks inside a byte
        else assert (run >= 8'd2 * T);
      end
      if (fall) assert (run == 8'd2 * T);           // high exactly 2 ticks
      if (mosi != mosi_p) assert (!sck && !sck_p);  // held while high and at the fall
      assert (wait_cnt <= 8'd4 * T);                // a waiting byte starts promptly
      if (pop) begin
        assert (got != 2'd2 && fnow >= {got + 2'd1, 3'd0});
        assert (rx_word == {8'h00, got[0] ? dev[7:0] : dev[15:8]});
      end
      assert (rx_wait <= 8'd2 * T);                 // read promptly
    end
  end

  // Reachability: COVN whole bytes are exchanged (2 at CLKDIV 0, else 1),
  // so the assertions are not vacuous
  always @(*) cover (got == `COVN);
`ifdef COVER
  // the cover runs pin the inputs to one concrete exchange (quick to
  // solve): bytes pushed on the first two clocks, the slowest device
  // allowed, garbage the opposite of the coming bit
  always @(*) begin
    assume (push_req == (cyc == CFG_N + 2 || cyc == CFG_N + 3));
    assume (push_byte == (cyc == CFG_N + 2 ? 8'h9F : 8'h35));
    assume (dev_in == 16'hA53C);
    assume ({3'd0, dly_in} == 8'd4 * T - 8'd3);
    assume (garbage == !dev_bit);
  end
`endif
endmodule
