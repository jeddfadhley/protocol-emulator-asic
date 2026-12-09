/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The pad half of the timing proof: the chip's pin path, every half clock.
//
// The design is the chip top level from src/ unchanged (formal/ni_pad.sh
// builds it as tt_pins) with the engines' pin-write outputs (out_mask,
// out_val, late_val, oe_mask, oe_val) cut into free inputs, so what is
// left is exactly the pin path: PIN_OUT/PIN_OE/PIN_LATE with engine and
// host priority (v5 stage 4: three engines through the merge tree), the
// registered pad controls, the falling-edge sample and the top-level
// wiring to uo_out/uio_out/uio_oe. Both
// clock edges are modelled (clk2fflogic): one solver step per half clock.
//
// Claim, for ANY engine outputs and any host traffic: a continuously driven pad changes
// after a rising edge only on a pin some engine wrote early (or the host
// wrote, or reset), after a falling edge only on a pin some engine wrote
// late in the clock before; an output enable changes only after a rising
// edge, on a pin an engine or the host wrote. With ni_pad.v's NI_FOOT
// lemma (engine writes lie inside the footprint) this is "every pad
// changes only at an opportunity".
module ni_pins (
    input wire        rst_n,
    input wire        bus_we,
    input wire        bus_re,
    input wire        bus_rc,
    input wire        bus_pre,
    input wire [6:0]  bus_addr,
    input wire [15:0] bus_wdata,
    input wire [7:0]  ui_in,
    input wire [7:0]  uio_in,
    input wire [15:0] om0, ov0, lv0, em0, ev0,
    input wire [15:0] om1, ov1, lv1, em1, ev1,
    input wire [15:0] om2, ov2, lv2, em2, ev2
);
  reg clk = 1'b0;
  always @($global_clock) clk <= !clk;

  wire [7:0]  uo, uio, uoe;
  wire [15:0] pin_out, pin_oe, pin_late, pin_neg;
  wire [15:0] pad_if_low, pad_if_high;
  tt_pins chip (
      .ui_in(ui_in), .uo_out(uo), .uio_in(uio_in), .uio_out(uio), .uio_oe(uoe),
      .ena(1'b1), .clk(clk), .rst_n(rst_n),
      .bus_we(bus_we), .bus_re(bus_re), .bus_rc(bus_rc), .bus_pre(bus_pre), .bus_addr(bus_addr),
      .bus_wdata(bus_wdata), .miso(1'b0),
      .in_om0(om0), .in_ov0(ov0), .in_lv0(lv0), .in_em0(em0), .in_ev0(ev0),
      .in_om1(om1), .in_ov1(ov1), .in_lv1(lv1), .in_em1(em1), .in_ev1(ev1),
      .in_om2(om2), .in_ov2(ov2), .in_lv2(lv2), .in_em2(em2), .in_ev2(ev2),
      .c_pin_out(pin_out), .c_pin_oe(pin_oe), .c_pin_late(pin_late), .c_pin_neg(pin_neg),
      .c_pad_if_low(pad_if_low), .c_pad_if_high(pad_if_high));

  // what the engines and the host write on this clock
  wire        hval = rst_n && bus_we && (bus_addr == 7'h63 || bus_addr == 7'h66 || bus_addr == 7'h67);
  wire        hout = rst_n && bus_we && bus_addr == 7'h63;
  wire        hoe  = rst_n && bus_we && bus_addr == 7'h64;
  wire [15:0] w_early = (om0 & ~lv0) | (om1 & ~lv1) | (om2 & ~lv2) | {16{hval || !rst_n}};
  wire [15:0] w_late  = (rst_n && !hout) ? ((om0 & lv0) | (om1 & lv1) | (om2 & lv2)) : 16'h0;
  wire [15:0] w_oe    = em0 | em1 | em2 | {16{hoe || !rst_n}};
  wire [14:0] pad     = {uo[6:0], uio};

  // the writes of the clock that just ended, held for both halves of the
  // next one
  reg [15:0] early_q, late_q, oe_q;
  reg reset_q;
  reg [7:0] previous_oe;
  reg [15:0] previous_low, previous_high;
  always @(posedge clk) begin
    reset_q <= !rst_n;
    previous_oe <= uoe;
    previous_low <= pad_if_low;
    previous_high <= pad_if_high;
    early_q <= w_early;
    late_q  <= w_late;
    oe_q    <= w_oe;
  end

  reg        f_past = 1'b0;
  reg [2:0]  f_steps = 3'd0;
  reg [14:0] pad_prev;
  reg [7:0]  oe_prev;
  always @($global_clock) begin
    f_past   <= 1'b1;
    if (f_steps != 3'd7) f_steps <= f_steps + 3'd1;
    pad_prev <= pad;
    oe_prev  <= uoe;
  end
  wire [14:0] pad_chg = pad ^ pad_prev;
  wire [7:0]  oe_chg  = uoe ^ oe_prev;

  wire [15:0] released = {8'b0, previous_oe & ~uoe};
  wire [14:0] driven = {7'h7f, uoe & oe_prev};
  always @(*) begin
    if (f_steps < 3'd4) assume (!rst_n);   // reset across two rising edges
    if (f_past && f_steps >= 3'd2) begin
      // Test the retained code on exactly the release cycle. Every
      // other bit must follow the original code, even with OE off.
      assert ((pad_if_low & released) == (previous_low & released));
      assert ((pad_if_high & released) == (previous_high & released));
      assert (((pad_if_low ^ (pin_out & ~pin_late)) & ~released) == 0);
      assert (((pad_if_high ^ (pin_out | pin_late)) & ~released) == 0);
      assert (pad == (pad_if_low[14:0] | (pad_if_high[14:0] & pin_neg[14:0])));
      if (reset_q) assert (uoe == 0);
      if (clk) begin
        // the half clock after a rising edge
        assert ((pad_chg[7:0] & released[7:0]) == 0);
        assert ((pad_chg & driven & ~early_q[14:0]) == 15'h0);
        assert ((oe_chg & ~oe_q[7:0]) == 8'h0);
      end else begin
        // the half clock after a falling edge: only late writes land here
        assert ((pad_chg & driven & ~late_q[14:0]) == 15'h0);
        assert (oe_chg == 8'h0);
        // induction strengthening: the falling-edge register has caught up
        assert (pin_neg == pin_out);
      end
    end
  end

  // Reach a warm reset and a normal all-pin release from actively high.
  always @(*) if (f_steps >= 4 && clk && released[7:0] == 8'hff && uio == 8'hff) begin
    cover (reset_q);
    cover (!reset_q);
  end

  // On release the data port keeps its previous half-clock value, even when
  // a data write lands in the same clock (src/pe_core.v release retention).
  // `expected` tracks that winning write only so the covers can show a
  // release whose same-clock write would otherwise have moved the pad.
`ifdef RELEASE_CHECK
  genvar p;
  generate for (p = 0; p < 8; p = p + 1) begin : release_pin
    reg expected, value_written;
    always @(posedge clk) begin
      expected <= pin_out[p];
      value_written <= 1'b0;
      if (!rst_n) begin
        expected <= 1'b0;
        value_written <= 1'b1;
      end else if (hout || (hval && bus_wdata[p])) begin
        expected <= hout ? bus_wdata[p] : (bus_addr == 7'h66);
        value_written <= 1'b1;
      end else if (om2[p]) begin
        if (!lv2[p]) expected <= ov2[p];
        value_written <= !lv2[p];
      end else if (om1[p]) begin
        if (!lv1[p]) expected <= ov1[p];
        value_written <= !lv1[p];
      end else if (om0[p]) begin
        if (!lv0[p]) expected <= ov0[p];
        value_written <= !lv0[p];
      end
    end
    always @(*) if (f_steps >= 4 && clk && oe_prev[p] && !uoe[p]) begin
      assert (uio[p] == pad_prev[p]);
    end
    always @(*) if (f_steps >= 4 && clk && rst_n && oe_prev[p] && !uoe[p]) begin
      cover (!value_written);
      cover (value_written && expected != pad_prev[p]);
    end
  end endgenerate
`endif

  // the late path is live: a pad really changes after a falling edge
  always @(*) if (f_past && !clk && rst_n) cover (pad_chg != 15'h0);
endmodule
