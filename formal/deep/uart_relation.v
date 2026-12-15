// SPDX-License-Identifier: Apache-2.0
// Inductive relation between the existing arbitrary-push UART monitor and
// the actual engine. t=0 is the start bit, 8..71 are the data bits, and
// 72..79 are the stop bit. No input restriction is added.
`default_nettype none
module uart_relation(input wire clk, push_req, input wire [7:0] push_byte,
                     output wire started);
  wire busy, starting, line, annul, div_hit;
  wire [1:0] qn, pushes, rp, wp;
  wire [2:0] level, wait_cnt;
  wire [4:0] delay, osr_cnt;
  wire [3:0] page;
  wire [14:0] trap;
  wire [6:0] t;
  wire [7:0] q0, q1, cur;
  wire [8:0] pc, fetch_q;
  wire [15:0] x, osr, prog, pinmap, pincfg, shiftcfg, mov_mask, set_mask, side_mask;
  wire [15:0] clkdiv, divcnt, slot0, slot1, slot2, slot3;
  uart_observed m(.clk(clk), .push_req(push_req), .push_byte(push_byte),
      .started(started), .busy(busy), .starting(starting), .line(line),
      .qn(qn), .pushes(pushes), .wait_cnt(wait_cnt), .t(t), .q0(q0), .q1(q1), .cur(cur),
      .fetch_q(fetch_q), .probe_pc(pc), .probe_delay(delay), .probe_x(x), .probe_osr(osr),
      .probe_trap(trap), .probe_page(page), .probe_osr_cnt(osr_cnt), .probe_prog(prog), .probe_pinmap(pinmap), .probe_pincfg(pincfg),
      .probe_shiftcfg(shiftcfg), .probe_mov_mask(mov_mask), .probe_set_mask(set_mask),
      .probe_side_mask(side_mask), .probe_annul(annul), .probe_div_hit(div_hit),
      .probe_clkdiv(clkdiv), .probe_divcnt(divcnt), .probe_tx_count(level),
      .rp(rp), .wp(wp), .slot0(slot0), .slot1(slot1), .slot2(slot2), .slot3(slot3));

  // A PULL removes a word from the physical FIFO two clocks before the
  // independent monitor pops that byte on its start bit.
  wire prefetched = (pc == 1) || starting;
  wire [15:0] slots [0:3];
  assign slots[0] = slot0;
  assign slots[1] = slot1;
  assign slots[2] = slot2;
  assign slots[3] = slot3;
  wire [1:0] second = rp + 2'd1;
  wire [6:0] tick = starting ? 7'd0 : t;
  wire [7:0] byte_value = starting ? q0 : cur;
  wire [3:0] shifted = tick[6:3];
  wire [2:0] phase = tick[2:0];

  always @(*) if (started) begin
    assert (trap == 0 && page == 0);
    assert (!annul && div_hit && clkdiv == 0 && divcnt == 0 && fetch_q == pc);
    assert (pinmap == 16'h0088 && pincfg == 16'h0011);
    assert (mov_mask == 16'h0100 && set_mask == 16'h0100 && side_mask == 0);
`ifdef SHORT_UART
    assert (prog == 16'h1000 && shiftcfg == 16'h0802);
`else
    assert (prog == 16'h1400 && shiftcfg == 16'h0002);
`endif
    assert (pushes <= 2 && qn <= pushes && level <= 2);
    assert ({1'b0, qn} == level + {2'b0, prefetched});
    assert (wp == rp + level[1:0]);
    if (prefetched) assert (qn != 0 && osr == {8'b0, q0} && osr_cnt == 0);
    if (level != 0) assert (slots[rp] == {8'b0, (prefetched ? q1 : q0)});
    if (level == 2) assert (slots[second] == {8'b0, q1});

    if (!busy && !starting) begin
      assert (pc <= 1 && delay == 0);
      if (pc == 0) assert (wait_cnt == 0);
      else assert (wait_cnt <= 1);
    end
    if (starting) assert (wait_cnt <= 2);
    if (busy) assert (t >= 1 && t <= 79 && wait_cnt == 0);

    if (busy || starting) begin
      if (tick < 8) begin
        assert (pc == 2 && delay == 7 - phase && osr_cnt == 0);
        assert (osr == {8'b0, byte_value});
      end else if (tick < 72) begin
        assert (osr_cnt == {1'b0, shifted} && osr == ({8'b0, cur} >> shifted));
`ifdef SHORT_UART
        if (phase < 7) assert (pc == 3 && delay == 6 - phase);
        else assert (pc == (tick < 64 ? 2 : 4) && delay == 0);
`else
        if (phase == 0) assert (pc == 3 && delay == 0);
        else assert (pc == (tick < 64 ? 2 : 4) && delay == 7 - phase);
`endif
      end else if (tick < 78) begin
`ifdef SHORT_UART
        assert (pc == 0 && delay == 78 - tick);
`else
        assert (pc == 5 && delay == 77 - tick);
`endif
      end else if (tick == 78) assert (pc == 0 && delay == 0);
      else assert (pc <= 1 && delay == 0);
    end
`ifndef SHORT_UART
    if (!(busy || starting) || tick < 8 || tick >= 78) assert (x == 7);
    else if (tick < 72) begin
      if (phase == 0) assert (x == 16'd8 - shifted);
      else assert (x == 16'd7 - shifted);
    end else assert (x == 16'hffff);
`endif
  end
endmodule
