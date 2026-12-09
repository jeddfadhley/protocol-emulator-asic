// SPDX-License-Identifier: Apache-2.0
// Relate the queued external falling edges in the original SENT monitor to
// the synchronized WAIT and its four following timestamp instructions.
`default_nettype none
module sent_relation(input wire clk, lv, output wire active);
  wire [7:0] cyc;
  wire edge_now, div_hit, annul;
  wire [1:0] qn, rptr, wptr;
  wire [2:0] level;
  wire [3:0] words;
  wire [4:0] delay;
  wire [5:0] wake;
  wire [8:0] pc, fetch_q;
  wire [14:0] trap;
  wire [15:0] last, now, y, engine_time, clkdiv, divcnt, prog, pinmap, shiftcfg;
  sent_observed m(.clk(clk), .lv(lv), .cyc(cyc), .edge_now(edge_now),
      .words(words), .qn(qn), .now(now), .last(last), .rx_level(level), .fetch_q(fetch_q),
      .probe_pc(pc), .probe_delay(delay), .probe_y(y), .probe_time_cnt(engine_time),
      .probe_clkdiv(clkdiv), .probe_divcnt(divcnt), .probe_div_hit(div_hit),
      .probe_prog(prog), .probe_pinmap(pinmap), .probe_shiftcfg(shiftcfg),
      .probe_annul(annul), .probe_trap(trap), .probe_wake(wake), .probe_rptr(rptr), .probe_wptr(wptr));

  assign active = cyc >= 17;
  reg [6:0] history = 0;
  reg [15:0] previous = 0;
  reg seen = 0, had_previous = 0;
  always @(posedge clk) begin
    history <= {history[5:0], edge_now};
    if (edge_now) begin
      previous <= last;
      seen <= 1;
      had_previous <= seen;
    end
  end

  integer i;
  reg [3:0] pending;
  always @(*) begin
    pending = 0;
    for (i = 0; i < 7; i = i + 1) pending = pending + history[i];
  end
  // State N denotes the state after N active clock edges. TIME is cleared
  // by the restart at N=12. For an external edge at e, MOV Y,~TIME executes
  // four clocks later, loading ~(e+4-13) = 8-e modulo 65536.
  always @(*) if (active) begin
    assert (!annul && wake == 0 && trap == 0 && delay == 0);
    assert (div_hit && clkdiv == 0 && divcnt == 0 && engine_time == now - 16'd13);
    assert (prog == 16'h1000 && pinmap == 16'h9000 && shiftcfg == 16'h0004);
    assert (fetch_q == pc);
    if (history[2]) assert (pc == 1);
    else if (history[3]) assert (pc == 2);
    else if (history[4]) assert (pc == 3);
    else if (history[5]) assert (pc == 4);
    else assert (pc == 0);
    assert (wptr - rptr == level[1:0]);
    assert (level == {2'b0, history[6]});
    assert ({2'b0, qn} == pending);
    if (!seen || ((|history) && !had_previous)) assert (words == 0);
    if (|history[3:0]) assert (y == (had_previous ? 16'd8 - previous : 16'd0));
    else assert (y == (seen ? 16'd8 - last : 16'd0));
  end
endmodule
