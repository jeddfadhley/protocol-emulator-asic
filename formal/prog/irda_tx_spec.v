/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The shipped irda_tx program on the real engine RTL, against IrDA SIR
// (IrDA 1.0) line coding.
//
// The host sends the same configuration writes as sw/pemu/host.py
// (pemu.more.irda's tx_cfg, at CLKDIV 0 so a tick is a clock), starts the
// engine, then pushes two bytes of ANY value on the next two clocks (so
// the second waits for the first: back to back). The LED
// must then be exactly a SIR frame per byte, in order: 10 bit slots of 16
// ticks (start bit, 8 data bits LSB first, stop bit); a 0 bit (and the
// start bit) is light for exactly the first 3 ticks of its slot (3/16) and
// dark for the other 13; a 1 bit and the stop bit are dark. No light
// otherwise: no frame that was not asked for, and a waiting byte starts
// within 4 clocks; a byte queued 4 ticks before a stop bit ends starts
// right after it (back-to-back bytes have exactly one stop bit).
// Ticks are CLKDIV + 1 clocks apart for any CLKDIV (formal/run.sh).
module irda_tx_spec (
    input wire       clk,
    input wire [7:0] push_byte   // any value
);
`include "irda_tx.vh"

  localparam LED = 8;

  // ---- the host: reset, configuration writes, start, then pushes
  reg [7:0] cyc = 8'd0;
  always @(posedge clk) if (cyc != 8'd255) cyc <= cyc + 8'd1;
  wire rst_n   = cyc != 8'd0;
  wire in_cfg  = cyc >= 8'd1 && cyc <= CFG_N;
  wire [19:0] cw = cfg(cyc[4:0] - 5'd1);
  wire started = cyc > CFG_N + 1;
  wire restart = cyc == CFG_N + 1;

  reg [1:0] pushes = 2'd0;
  wire do_push = cyc == CFG_N + 2 || cyc == CFG_N + 3;   // two bytes, back to back

  wire        sel   = in_cfg || do_push;
  wire [3:0]  off   = in_cfg ? cw[19:16] : 4'hF;
  wire [15:0] wdata = in_cfg ? cw[15:0] : {8'h00, push_byte};

  wire [8:0]  fetch_addr;   // v5: 9-bit PC
  reg  [8:0]  fetch_q = 9'd0;  // v5: the instruction SRAM's address register: the word comes a clock later
  always @(posedge clk) fetch_q <= fetch_addr;
  wire [15:0] out_mask, out_val;

`ifdef IRDA_TAIL
  wire [8:0] idle_pc;
  wire [2:0] idle_level;
  wire [15:0] idle_prog, idle_side_mask;
  wire idle_annul;
`endif
  pe_engine u_eng (
      .clk(clk), .rst_n(rst_n), .en(started || restart), .restart(restart),
      .step(1'b0), .flush(1'b0), .freeze(1'b0), .ext(1'b0),  // v5: no host IMEM writes, no extension bank
`ifdef IRDA_TAIL
      .pc_out(idle_pc), .tx_level(idle_level), .prog(idle_prog),
      .annul(idle_annul), .side_mask(idle_side_mask),
`else
      .pc_out(), .tx_level(),
`endif
      .hw(sel ? (16'h1 << off) : 16'h0), .hwx(2'd0), .hfsel(sel && off == 4'hf),
      .sel(sel), .we(sel), .re(1'b0), .rc(1'b0), .off(off), .wdata(wdata), .rdata(),
      .fetch_addr(fetch_addr), .instr(rom(fetch_q)),
      .pin_in(16'h0), .flags(8'h0),
      .out_mask(out_mask), .out_val(out_val), .late_val(), .oe_mask(), .oe_val(),
      .flag_set(), .flag_clr(),
      .dma_push(1'b0), .dma_wdata(16'h0), .dma_pop(1'b0),
      .rx_level(), .rx_word(),
      .cop_we(), .cop_idx(), .cop_wdata(), .cop_ready(1'b1), .cop_q(16'h0));   // v5: the MAC idle (not the owner)

  // ---- the LED pin (dark after reset)
  reg led = 1'b0;
  always @(posedge clk) if (out_mask[LED]) led <= out_val[LED];

  // ---- the spec: a queue of bytes asked for, and a frame checker
  reg [7:0] q0, q1;
  reg [1:0] qn = 2'd0;
  reg       busy = 1'b0;   // inside a frame
  reg [3:0] slot;          // bit slot (0 = start, 9 = stop)
  reg [3:0] ph;            // tick in the slot
  reg [7:0] cur;
  reg [2:0] wait_cnt = 3'd0;
  reg       b2b = 1'b0;      // a byte was waiting 4 ticks before the stop bit ended
  reg       ended = 1'b0;    // a frame ended last clock

  wire starting = !busy && led;              // light while idle: a start bit
  wire [3:0] ss = starting ? 4'd0 : slot;
  wire [3:0] pp = starting ? 4'd0 : ph;
  wire [7:0] cb = starting ? q0 : cur;
  wire       b  = (ss == 4'd0) ? 1'b0 : (ss <= 4'd8) ? cb[ss - 4'd1] : 1'b1;
  wire expect = !b && pp < 4'd3;

  always @(posedge clk) begin
    if (do_push) pushes <= pushes + 2'd1;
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
    if (starting) begin busy <= 1'b1; slot <= 4'd0; ph <= 4'd1; cur <= q0; end
    else if (busy) begin
      if (ph == 4'd15) begin
        ph <= 4'd0;
        if (slot == 4'd9) busy <= 1'b0; else slot <= slot + 4'd1;
      end else ph <= ph + 4'd1;
    end
    wait_cnt <= (!busy && !starting && qn != 2'd0) ? wait_cnt + 3'd1 : 3'd0;
    if (busy && slot == 4'd9 && ph == 4'd12) b2b <= qn != 2'd0;
    ended <= busy && slot == 4'd9 && ph == 4'd15;
  end

  always @(*) begin
    if (rst_n && started) begin
      if (starting) assert (qn != 2'd0);       // no frame without a byte
      if (busy || starting) assert (led == expect);
      assert (wait_cnt <= 3'd4);               // a waiting byte starts promptly
      if (ended && b2b) assert (starting);     // back to back: exactly one stop bit
    end
  end

  // Reachability: both frames are sent whole (the second right behind the
  // first) and checked, so the assertions are not vacuous
  reg [1:0] frames = 2'd0;
  always @(posedge clk) if (ended) frames <= frames + 2'd1;
  always @(*) cover (frames == 2'd2);
`ifdef IRDA_TAIL
  // The stock host sends only two bytes. BMC proves the ordinary waveform
  // assertions and entry to this state at step 350. The induction job then
  // asserts tail as a goal too, proving that the state and waveform persist.
  reg [8:0] age = 0;
  always @(posedge clk) if (age != 350) age <= age + 1'b1;
  (* keep *) wire tail = age == 350;
  always @(*) if (tail) begin
    assert (cyc == 255 && pushes == 2 && frames == 2);
    assert (!busy && !led && qn == 0 && wait_cnt == 0 && !ended);
    assert (idle_pc == 0 && fetch_q == 0 && idle_level == 0);
    assert (idle_prog[3:0] == 0 && !idle_annul && idle_side_mask == 0);
  end
`endif
`ifdef COVER
  // the cover run pins the data to one concrete pair (quick to solve)
  always @(*) assume (push_byte == (cyc == CFG_N + 2 ? 8'h35 : 8'hCA));
`endif
endmodule
