/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The shipped eth_tx program on the real engine RTL, against 10BASE-T's
// Manchester code, checked every 10 ns (half a clock at 50 MHz).
//
// The host sends the same configuration writes as sw/pemu/host.py, queues a
// frame of N = 18 bits of ANY value (two FIFO words, so the mid-frame refill
// from the FIFO is covered), and raises flag 0. The TD+/TD- pair, as the
// pads show it in each half clock (so `mov pins, x late` is modelled), must
// then be exactly: released (both wires pulled up) until the frame; for
// every bit b, LSB first, 50 ns of !b then 50 ns of b (+1 = TD+ high and
// TD- low); then TP_IDL, positive for 250-375 ns; then released.
module eth_tx_spec (
    input wire        clk,
    input wire [15:0] data0,    // the frame's bits 0-15: any value
    input wire [1:0]  data1     // bits 16-17: any value
);
`include "eth_tx.vh"

  localparam N = 18;

  // stable data (chosen once, at the start)
  reg [17:0] bits;
  reg        bits_set = 1'b0;

  // ---- the host
  reg [6:0] cyc = 7'd0;
  always @(posedge clk) if (cyc != 7'd127) cyc <= cyc + 7'd1;
  wire rst_n   = cyc != 7'd0;
  wire in_cfg  = cyc >= 7'd1 && cyc <= CFG_N;
  wire [19:0] cw = cfg(cyc[4:0] - 5'd1);
  wire restart = cyc == CFG_N + 1;
  wire started = cyc > CFG_N + 1;
  wire push0 = cyc == CFG_N + 2;      // bit count - 1
  wire push1 = cyc == CFG_N + 3;      // bits 0-15
  wire push2 = cyc == CFG_N + 4;      // bits 16-17
  reg  flag0 = 1'b0;                  // event flag 0 (in pe_core)
  wire flag_go = cyc == CFG_N + 5;
  wire [7:0] flag_clr;

  always @(posedge clk) begin
    if (!bits_set) begin bits <= {data1, data0}; bits_set <= 1'b1; end
    if (flag_go) flag0 <= 1'b1;
    else if (flag_clr[0]) flag0 <= 1'b0;
  end

  wire        sel   = in_cfg || push0 || push1 || push2;
  wire [3:0]  off   = in_cfg ? cw[19:16] : 4'hF;
  wire [15:0] wdata = in_cfg ? cw[15:0] :
                      push0 ? (N - 1) : push1 ? bits[15:0] : {14'd0, bits[17:16]};

  wire [8:0]  fetch_addr;   // v5: 9-bit PC
  reg  [8:0]  fetch_q = 9'd0;  // v5: the instruction SRAM's address register: the word comes a clock later
  always @(posedge clk) fetch_q <= fetch_addr;
  wire [15:0] out_mask, out_val, late_val, oe_mask, oe_val;

  pe_engine u_eng (
      .clk(clk), .rst_n(rst_n), .en(started || restart), .restart(restart),
      .step(1'b0), .flush(1'b0), .freeze(1'b0), .ext(1'b0), .pc_out(),  // v5: no host IMEM writes, no extension bank
      // The chip's host write decode for this engine's base register bank.
      .hw(sel ? (16'h1 << off) : 16'h0), .hwx(2'b00), .hfsel(sel && off == 4'hf),
      .sel(sel), .we(sel), .re(1'b0), .rc(1'b0), .off(off), .wdata(wdata), .rdata(),
      .fetch_addr(fetch_addr), .instr(rom(fetch_q)),
      .pin_in(16'h0), .flags({7'd0, flag0}),
      .out_mask(out_mask), .out_val(out_val), .late_val(late_val),
      .oe_mask(oe_mask), .oe_val(oe_val), .flag_set(), .flag_clr(flag_clr),
      .dma_push(1'b0), .dma_wdata(16'h0), .dma_pop(1'b0),
      .tx_level(), .rx_level(), .rx_word(),
      .cop_we(), .cop_idx(), .cop_wdata(), .cop_ready(1'b1), .cop_q(16'h0));   // v5: the MAC idle (not the owner)

  // ---- the pins TD+ (0) and TD- (1), as pe_core holds them
  reg [1:0] pout = 2'b00, poe = 2'b00, plate = 2'b00, pprev = 2'b00;
  always @(posedge clk) begin
    pprev <= pout;
    if (out_mask[0]) begin pout[0] <= out_val[0]; plate[0] <= late_val[0]; end
    if (out_mask[1]) begin pout[1] <= out_val[1]; plate[1] <= late_val[1]; end
    if (oe_mask[0]) poe[0] <= oe_val[0];
    if (oe_mask[1]) poe[1] <= oe_val[1];
  end
  // what each wire shows in the first and second half of this clock
  wire [1:0] v_early = (plate & pprev) | (~plate & pout);
  wire [1:0] w_early = (poe & v_early) | ~poe;      // released: pulled up
  wire [1:0] w_late  = (poe & pout) | ~poe;
  // line state: 0 released/equal, 1 positive (TD+ high), 2 negative
  function [1:0] st(input [1:0] w);
    st = (w[0] == w[1]) ? 2'd0 : (w[0] ? 2'd1 : 2'd2);
  endfunction
  wire [1:0] s_e = st(w_early), s_l = st(w_late);

  // ---- the spec, in 10 ns units u from the frame's first non-idle unit
  function [1:0] want(input [8:0] u);
    reg b;
    begin
      if (u < 10 * N) begin
        b = bits[u / 10];
        want = ((u % 10) < 5) ? (b ? 2'd2 : 2'd1) : (b ? 2'd1 : 2'd2);
      end else if (u < 10 * N + 25) want = 2'd1;       // TP_IDL, at least 250 ns
      else want = 2'd3;                                // checked separately
    end
  endfunction

  reg       on = 1'b0;          // the frame has started
  reg [8:0] u;                  // unit number of this clock's first half
  wire start_e = !on && s_e != 2'd0;
  wire start_l = !on && s_e == 2'd0 && s_l != 2'd0;
  wire [8:0] ue = start_e ? 9'd0 : u;                   // unit of the first half
  wire [8:0] ul = start_e ? 9'd1 : start_l ? 9'd0 : u + 9'd1;
  wire act_e = on || start_e;
  wire act_l = on || start_e || start_l;

  always @(posedge clk) begin
    if (start_e) begin on <= 1'b1; u <= 9'd2; end
    else if (start_l) begin on <= 1'b1; u <= 9'd1; end
    else if (on && u < 9'd400) u <= u + 9'd2;
  end

  function ok(input [1:0] s, input [8:0] uu);
    reg [1:0] w;
    begin
      w = want(uu);
      if (w != 2'd3) ok = (s == w);
      else if (uu < 10 * N + 37) ok = (s == 2'd1 || s == 2'd0);  // TP_IDL may end
      else ok = (s == 2'd0);                                       // then released
    end
  endfunction

  // TP_IDL ends at most once: no positive unit after a released one
  reg idle_seen = 1'b0;
  always @(posedge clk)
    if ((act_e && ue >= 10 * N && s_e == 2'd0) || (act_l && ul >= 10 * N && s_l == 2'd0))
      idle_seen <= 1'b1;

  // The separate link-pulse proof takes over after the first TP_IDL release.
  // The original frame-only job checks its original assertions throughout.
`ifdef ETH_LINK_PULSES
  wire check_frame = !idle_seen;
`else
  wire check_frame = 1'b1;
`endif
  always @(*) begin
    if (rst_n && started && check_frame) begin
      if (!act_e) assert (s_e == 2'd0);
      if (!act_l) assert (s_l == 2'd0);
      if (act_e) assert (ok(s_e, ue));
      if (act_l) assert (ok(s_l, ul));
      if (idle_seen) assert (s_e != 2'd1 && s_l != 2'd1);
    end
  end

  // Reachability: the whole frame and its TP_IDL are really checked
  always @(*) cover (on && u >= 10 * N + 40);
endmodule
