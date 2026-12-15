// SPDX-License-Identifier: Apache-2.0
// Independent stopwatch starting at the first clock after TP_IDL release.
// Count twelve 65,537-clock intervals and eight final clocks. The pair is
// positive in the final five clocks and released throughout the remainder.
`default_nettype none
module eth_link(input wire clk, input wire [15:0] data0, input wire [1:0] data1,
                output wire idle_seen);
  wire div_hit, annul, flag0;
  wire [1:0] poe, pout, plate, s_e, s_l;
  wire [3:0] page;
  wire [4:0] delay;
  wire [5:0] wake;
  wire [6:0] cyc;
  wire [8:0] fetch_q, pc;
  wire [14:0] trap;
  wire [15:0] clkdiv, divcnt, crc, y, to_cnt, prog, timeout, pinmap, pincfg;
  wire [15:0] set_mask, side_mask, shiftcfg;
  eth_observed m(.clk(clk), .data0(data0), .data1(data1), .idle_seen(idle_seen),
      .cyc(cyc), .fetch_q(fetch_q), .flag0(flag0), .poe(poe), .pout(pout),
      .plate(plate), .s_e(s_e), .s_l(s_l), .probe_div_hit(div_hit), .probe_annul(annul),
      .probe_page(page), .probe_delay(delay), .probe_wake(wake), .probe_pc(pc),
      .probe_trap(trap), .probe_clkdiv(clkdiv), .probe_divcnt(divcnt), .probe_crc(crc),
      .probe_y(y), .probe_to_cnt(to_cnt), .probe_prog(prog), .probe_timeout(timeout),
      .probe_pinmap(pinmap), .probe_pincfg(pincfg), .probe_set_mask(set_mask), .probe_side_mask(side_mask), .probe_shiftcfg(shiftcfg));

  reg [3:0] group = 0;
  reg [16:0] clock_in_group = 0;
  always @(posedge clk) if (idle_seen) begin
    if (group == 12 && clock_in_group == 7) begin
      group <= 0;
      clock_in_group <= 0;
    end else if (clock_in_group == 65536) begin
      group <= group + 1'b1;
      clock_in_group <= 0;
    end else clock_in_group <= clock_in_group + 1'b1;
  end

  wire positive = group == 12 && clock_in_group >= 3;
  always @(*) if (idle_seen) begin
    assert (cyc == 127 && !flag0 && clkdiv == 0 && divcnt == 0 && div_hit);
    assert (crc == 11 && timeout == 16'hffff && !annul && page == 0 && wake == 0);
    assert (prog == 16'h3c00 && trap == 11 && pinmap == 0 && pincfg == 16'h0691);
    assert (set_mask == 1 && side_mask == 1 && shiftcfg == 16'h000a);
    assert (group <= 12 && clock_in_group <= (group == 12 ? 7 : 65536));
    assert (pc == fetch_q && pout == 1 && plate == 0);
    assert (poe == (positive ? 3 : 0));
    assert (s_e == (positive ? 1 : 0) && s_l == (positive ? 1 : 0));
    if (group < 12) begin
      assert (y == 16'd11 - group && delay == 0 && to_cnt == clock_in_group[15:0]);
      assert (pc == (clock_in_group == 65536 ? 11 : 0));
    end else begin
      assert (to_cnt == 0 && y == (clock_in_group == 0 ? 16'hffff : 16'd11));
      if (positive) assert (pc == 15 && delay == 7 - clock_in_group);
      else assert (pc == 12 + clock_in_group && delay == 0);
    end
  end
endmodule
