/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// v5 stage 5: receive line decoding and clock recovery, one per engine.
//
// A 16-bit phase accumulator adds BITINC every clock (bit rate = clk x
// BITINC / 65536). An edge on RX_PIN re-synchronises it: to 0 (a bit
// boundary) for NRZ, NRZI and biphase-mark, to 0x8000 (mid-bit) for
// Manchester when the edge falls in the mid-bit window. The line is sampled
// when the phase passes SAMPLE; the sample is decoded (NRZI, Manchester,
// biphase), destuffed, and delivered to the engine on its pins 12-14:
//   12 RX_BIT  the decoded data bit, held
//   13 RX_CLK  toggles once per delivered bit or event
//   14 RX_EVT  stuff error, code violation or SE0; high until the next bit
// Nothing here depends on an engine; the engine only sees three pins.
// Behaviour must match sw/pemu/model.py (Line) clock for clock.
module pe_line (
    input  wire        clk,
    input  wire        rst_n,
    // host port: this engine's block with BANK.EXT, offsets 0-3 (reads: rdata
  // by off, which pe_core shows only when this block is addressed)
    input  wire [3:0]  wr,    // v5-speed: write strobes by offset (pe_core, registered)
    input  wire [1:0]  off,
    input  wire [15:0] wdata,
    output reg  [15:0] rdata,
    input  wire [15:0] pin_in,   // the inputs the engines see
    output wire        en,       // LINECFG.EN: pins 12-14 are replaced
    output wire [2:0]  rx        // {RX_EVT, RX_CLK, RX_BIT}
);

  localparam C_NRZ = 2'd0, C_NRZI = 2'd1, C_MAN = 2'd2, C_BIPH = 2'd3;

  reg [13:0] cfg;      // LINECFG
  reg [15:0] bitinc;   // BITINC
  reg [7:0]  sample_at;  // LINEPH.SAMPLE
  reg [2:0]  stat;     // LINESTAT [0] STUFF_ERR, [1] CODE_VIOL, [2] SE0

  reg [15:0] phase;
  reg        prev_in;  // line level last clock (edge detection)
  reg        prev_lvl; // line level at the last sample (NRZI, biphase)
  reg        man_lvl;  // level after the accepted Manchester mid-bit edge
  reg        man_pending; // an accepted bit (or a closed, missed window) awaits delivery
  reg        seen;     // Manchester/biphase: the bit's transition was seen
  reg        unlocked; // Manchester/biphase: the last sample was a violation
  reg [3:0]  quiet;    // samples since the last accepted edge (saturates)
  reg        run_val, stuff_pend;
  reg        hold;     // destuffing waits for the first 0 after an event
                       // (CAN SOF, USB SYNC, HDLC flag), so an idle line
                       // of ones is not a stream of stuff errors
  reg [2:0]  run_len;
  reg        rx_bit, rx_clk, rx_evt;

  wire [3:0] rx_pin    = cfg[3:0];
  assign     en        = cfg[4];
  wire [1:0] code      = cfg[6:5];
  wire       inv       = cfg[7];
  wire [2:0] stuff_n   = cfg[10:8];
  wire       ones      = cfg[11];
  wire       se0_on    = cfg[12];
  wire       sync_fall = cfg[13];
  // LOCKED: an edge was accepted within the last 8 samples and, for
  // Manchester/biphase-mark, the last sample was no code violation. (NRZ and
  // NRZI have no violations: only the edge rule applies to them.)
  wire       locked    = !(code[1] && unlocked) && !quiet[3];

  assign rx = {rx_evt, rx_clk, rx_bit};

  wire lvl  = pin_in[rx_pin] ^ inv;
  wire edg  = lvl != prev_in;
  wire fall = prev_in && !lvl;
  wire in_win = phase[15] ^ phase[14];   // 0x4000-0xBFFF: the mid-bit window
  wire biphase_like = code[1];           // Manchester and biphase-mark

  reg        accept;
  reg [15:0] resync;
  always @(*) begin
    case (code)
      C_MAN:   begin accept = edg && (in_win || (unlocked && !seen)); resync = 16'h8000; end
      C_BIPH:  begin accept = edg && (!in_win || unlocked); resync = 16'h0000; end
      default: begin accept = edg && (!sync_fall || fall);  resync = 16'h0000; end
    endcase
  end

  // The phase moves from base (the phase, or resync after an accepted edge)
  // to base + BITINC, and the line is sampled when that step crosses SAMPLE:
  // base < thr ? base + BITINC >= thr : base + BITINC >= thr + 0x10000,
  // which is BITINC > (thr - base - 1) mod 0x10000 = BITINC > thr + ~base.
  // v5-speed: both candidates (from the phase, from resync) are computed from
  // registers alone, in parallel with the pin path; accept, which waits for
  // the pin, only picks one. (Before, the pin's edge chose base, and the add
  // and both compares followed it: the 19.8 ns slow-corner path of A+B+C.)
  wire [15:0] thr     = {sample_at, 8'h00};
  wire [15:0] nxt_ph  = phase + bitinc;
  wire [15:0] nxt_rs  = {bitinc[15] ^ resync[15], bitinc[14:0]};  // resync is 0 or 0x8000
  wire [15:0] gap_ph  = thr + ~phase;
  wire [15:0] gap_rs  = thr + ~resync;
  wire        smp_ph  = bitinc > gap_ph;
  wire        smp_rs  = bitinc > gap_rs;
  wire [15:0] nxt     = accept ? nxt_rs : nxt_ph;
  // A target in the second half of the mid-bit window can come before a
  // slightly late edge. Wait for the edge, or report a miss at window end.
  wire man_window = code == C_MAN && sample_at[7:6] == 2'b10;
  // As for smp_ph, compare BITINC to (0xBFFF - phase) mod 65536.
  wire end_window = bitinc > {~in_win, phase[14], ~phase[13:0]};
  wire before_target = phase[15:8] < sample_at;
  wire late_edge = man_window && phase[15:14] == 2'b10 && !before_target;
  wire pending = code == C_MAN && man_pending;
  wire at_midpoint = code == C_MAN && sample_at == 8'h80;
  wire sample_on_edge = smp_rs || (bitinc != 0 && (pending || at_midpoint || late_edge));
  wire sample = accept ? sample_on_edge : (man_window && !pending ? !seen && end_window : smp_ph);
  // Outside the window, its close creates a result even when the edge was
  // missing. If one increment crosses both deadlines, keep the later close.
  wire after_close = phase[15:14] == 2'b11;
  wire close_last = sample_at[7] ? after_close && before_target : after_close || before_target;
  wire missed_due = !man_window && end_window && (!smp_ph || close_last);

  // the sample, decoded
  wire seen_now = seen || (accept && biphase_like);
  // A pending result outside man_window can be a miss. Only the saved
  // edge can validate it, even if the next edge arrives on this clock.
  wire valid    = pending ? (seen || man_window) : seen_now;
  wire viol     = biphase_like && !valid;
  wire se0      = se0_on && !pin_in[rx_pin] && !pin_in[rx_pin + 4'd1];
  // The pin may already be in the first half of the following bit.
  wire raw      = (code == C_NRZI || code == C_BIPH) ? (lvl == prev_lvl) :
                  pending ? man_lvl : lvl;
  // destuffing: after STUFF equal bits (ones only with ONES) the next bit
  // must differ and is dropped
  wire       stuffing = stuff_n != 3'd0;
  wire       drop     = stuffing && stuff_pend && !hold;
  wire       serr     = drop && raw == run_val;
  wire [2:0] len_n    = (raw == run_val && run_len != 3'd7) ? run_len + 3'd1 : 3'd1;
  wire       pend_n   = stuffing && len_n == stuff_n && (!ones || raw) && !(hold && raw);

  wire ev_se0  = en && sample && se0;
  wire ev_viol = en && sample && !se0 && viol;
  wire ev_serr = en && sample && !se0 && !viol && serr;
  wire deliver = en && sample && !se0 && !viol && !drop;
  wire event_  = ev_se0 || ev_viol || ev_serr;

  always @(posedge clk) begin
    if (!rst_n) begin
      cfg <= 14'd0;
      bitinc <= 16'd0;
      sample_at <= 8'd0;
      stat <= 3'd0;
      phase <= 16'd0;
      prev_in <= 1'b0;
      prev_lvl <= 1'b0;
      man_lvl <= 1'b0;
      man_pending <= 1'b0;
      seen <= 1'b0;
      unlocked <= 1'b1;
      quiet <= 4'd15;
      run_val <= 1'b0;
      run_len <= 3'd0;
      stuff_pend <= 1'b0;
      hold <= 1'b1;
      rx_bit <= 1'b0;
      rx_clk <= 1'b0;
      rx_evt <= 1'b0;
    end else begin
      prev_in <= lvl;
      if (!en) begin
        phase <= 16'd0;
        prev_lvl <= lvl;
        man_pending <= 1'b0;
        seen <= 1'b0;
        unlocked <= 1'b1;
        quiet <= 4'd15;
        run_val <= 1'b0;
        run_len <= 3'd0;
        stuff_pend <= 1'b0;
        hold <= 1'b1;
      end else begin
        phase <= nxt;
        if (code == C_MAN && accept) man_lvl <= lvl;
        man_pending <= code == C_MAN && (accept ? (pending || !sample_on_edge) :
                                                  (pending && !smp_ph) || missed_due);
        if (event_) hold <= 1'b1;
        else if (deliver && !raw) hold <= 1'b0;
        if (accept) quiet <= 4'd0;
        else if (sample && quiet != 4'd15) quiet <= quiet + 4'd1;
        if (man_window)
          seen <= accept ? bitinc < 16'h4000 : seen && !end_window;
        else
          seen <= sample ? (accept && pending) : seen_now;
        if (sample) begin
          if (biphase_like) unlocked <= viol;
          if (se0) begin
            prev_lvl <= !(code == C_NRZI && inv);  // J in the NRZI comparator's polarity
            run_val <= 1'b0;
            run_len <= 3'd0;
            stuff_pend <= 1'b0;
          end else begin
            prev_lvl <= lvl;
            if (!viol) begin
              if (drop) begin
                run_val <= raw;
                run_len <= 3'd1;
                stuff_pend <= 1'b0;
              end else begin
                run_val <= raw;
                run_len <= len_n;
                stuff_pend <= pend_n;
              end
            end
          end
        end
      end
      if (deliver) begin
        rx_bit <= raw;
        rx_clk <= !rx_clk;
        rx_evt <= 1'b0;
      end else if (event_) begin
        rx_clk <= !rx_clk;
        rx_evt <= 1'b1;
      end

      // host writes; LINESTAT is write-1-to-clear, and an event in the
      // same clock wins (as STATUS, stage 2)
      stat <= (stat & ~(wr[3] ? wdata[2:0] : 3'd0))
              | {ev_se0, ev_viol, ev_serr};
      if (wr[0]) cfg <= wdata[13:0];
      if (wr[1]) bitinc <= wdata;
      if (wr[2]) sample_at <= wdata[7:0];
    end
  end

  always @(*) begin
    case (off)
      2'd0: rdata = {2'b00, cfg};
      2'd1: rdata = bitinc;
      2'd2: rdata = {8'd0, sample_at};
      default: rdata = {12'd0, locked, stat};
    endcase
  end

`ifdef FORMAL
  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) if (!f_past_valid) assume (!rst_n);

  always @(posedge clk) begin
    if (f_past_valid && $past(rst_n) && rst_n) begin
      // RX_CLK toggles at most once per sample, and only on one
      if (rx_clk != $past(rx_clk)) assert ($past(en && sample));
      // a delivered bit clears RX_EVT; an event sets it
      if ($past(deliver)) assert (!rx_evt && rx_bit == $past(raw));
      if ($past(event_)) assert (rx_evt);
      // the phase depends only on the pin, the configuration and itself
      if ($past(en)) assert (phase == $past(nxt));
      // events always land in LINESTAT, even against a clear
      if ($past(ev_se0)) assert (stat[2]);
      if ($past(ev_viol)) assert (stat[1]);
      if ($past(ev_serr)) assert (stat[0]);
    end
  end
  always @(*) begin
    // Check the constant-window comparator and the ordering on a step
    // that crosses both thresholds, including a wrap or an exact hit.
    assert (end_window == (bitinc > (16'hBFFF - phase)));
    if (code == C_MAN && !man_window && end_window && smp_ph)
      assert (close_last == ((16'hBFFF - phase) > gap_ph));
    // a sample is a bit, a dropped stuff bit or one event, never two
    assert (!(deliver && event_));
    assert ((ev_se0 + ev_viol + ev_serr) <= 2'd1);
    if (rst_n && f_past_valid) assert (run_len <= 3'd7);
  end
`endif

endmodule
