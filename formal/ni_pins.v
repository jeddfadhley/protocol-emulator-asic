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
// Claim, for ANY engine outputs and any host traffic: a pad value changes
// after a rising edge only on a pin some engine wrote early (or the host
// wrote, or reset). A falling edge can deliver a late write or an early
// value held through OE release. OE changes only after a rising edge. With ni_pad.v's NI_FOOT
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
  wire [15:8] pad_if_low, pad_if_high;
  wire [7:0] gpio_rise, gpio_valid;
  wire reset_fall;
  tt_pins chip (
      .ui_in(ui_in), .uo_out(uo), .uio_in(uio_in), .uio_out(uio), .uio_oe(uoe),
      .ena(1'b1), .clk(clk), .rst_n(rst_n),
      .bus_we(bus_we), .bus_re(bus_re), .bus_rc(bus_rc), .bus_pre(bus_pre), .bus_addr(bus_addr),
      .bus_wdata(bus_wdata), .miso(1'b0),
      .in_om0(om0), .in_ov0(ov0), .in_lv0(lv0), .in_em0(em0), .in_ev0(ev0),
      .in_om1(om1), .in_ov1(ov1), .in_lv1(lv1), .in_em1(em1), .in_ev1(ev1),
      .in_om2(om2), .in_ov2(ov2), .in_lv2(lv2), .in_em2(em2), .in_ev2(ev2),
      .c_pin_out(pin_out), .c_pin_oe(pin_oe), .c_pin_late(pin_late), .c_pin_neg(pin_neg),
      .c_pad_if_low(pad_if_low), .c_pad_if_high(pad_if_high),
      .c_gpio_rise(gpio_rise), .c_gpio_valid(gpio_valid), .c_reset_fall(reset_fall));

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
  always @(posedge clk) begin
    early_q <= w_early;
    late_q  <= w_late;
    oe_q    <= w_oe;
  end

  reg        f_past = 1'b0;
  reg [2:0]  f_steps = 3'd0;
  reg [14:0] pad_prev;
  reg [7:0]  oe_prev;
  reg [7:0] released, rise_prev, valid_prev;
  always @($global_clock) begin
    released <= oe_prev & ~uoe;
    rise_prev <= gpio_rise;
    valid_prev <= gpio_valid;
    f_past   <= 1'b1;
    if (f_steps != 3'd7) f_steps <= f_steps + 3'd1;
    pad_prev <= pad;
    oe_prev  <= uoe;
  end
  wire [14:0] pad_chg = pad ^ pad_prev;
  wire [7:0]  oe_chg  = uoe ^ oe_prev;

  always @(*) begin
    if (f_steps < 3'd4) assume (!rst_n);   // reset across two rising edges
    if (f_past && f_steps >= 3'd2) begin
      // Dedicated pins retain the three monotonic A7 codes.
      assert (pad_if_low  == (pin_out[15:8] & ~pin_late[15:8]));
      assert (pad_if_high == (pin_out[15:8] |  pin_late[15:8]));
      assert (pad[14:8] == ((pin_out[14:8] & ~pin_late[14:8]) | (pin_neg[14:8] & pin_late[14:8])));
      // No invalid phase can belong to a driven GPIO. An invalid GPIO
      // is in its reset state, which seeds both phases by the falling edge.
      assert ((uoe & ~gpio_valid) == 0);
      assert (((gpio_rise | pin_out[7:0]) & ~gpio_valid) == 0);
      if (clk) begin
        // A release holds every rising control, even on warm reset.
        if (f_steps >= 4) begin
          // The startup mask is open throughout every release rise, so
          // movement of architectural PIN_OUT cannot reach the driver.
          if (|(oe_prev & ~uoe)) assert (!reset_fall);
          assert (((oe_prev & ~uoe) & (pad_chg[7:0] | (gpio_rise ^ rise_prev) |
                                        (gpio_valid ^ valid_prev))) == 0);
          assert (uio == ((pad_prev[7:0] & (pin_late[7:0] | (oe_prev & ~uoe))) |
                          (pin_out[7:0] & ~(pin_late[7:0] | (oe_prev & ~uoe)))));
        end
        assert ((pad_chg & ~early_q[14:0]) == 15'h0);
        assert ((oe_chg & ~oe_q[7:0]) == 8'h0);
      end else begin
        // A deferred early write can land here only on a released GPIO.
        assert ((pad_chg & ~(late_q[14:0] | {7'd0, released & early_q[7:0]})) == 0);
        assert (uio == pin_out[7:0]);
        assert (oe_chg == 8'h0);
        // induction strengthening: the falling-edge register has caught up
        assert (pin_neg == pin_out);
      end
    end
  end

  // the late path is live: a pad really changes after a falling edge
  always @(*) if (f_past && !clk && rst_n) cover (pad_chg != 15'h0);
endmodule
