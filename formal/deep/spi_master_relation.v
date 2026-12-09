// SPDX-License-Identifier: Apache-2.0
// The four instruction addresses distinguish OUT, SKIP, its cancelled JMP,
// and IN. Each iteration produces one mode-0 pulse and receives one bit.
`default_nettype none
module spi_master_relation(input wire clk, push_req, garbage,
    input wire [7:0] push_byte, input wire [15:0] dev_in,
    input wire [4:0] dly_in, output wire started);
  wire chosen, annul, div_hit, sck, sck_p, mosi, sync1, sync2;
  wire [1:0] got, pushes, qn, rp, wp, rrp, rwp;
  wire [2:0] level, rx_level;
  wire [3:0] nbit, page;
  wire [4:0] falls, osr_cnt, isr_cnt, delay, dly;
  wire [7:0] cur, q0, q1, run, since, wait_cnt;
  wire [8:0] pc, fetch_q;
  wire [14:0] trap;
  wire [15:0] osr, isr, prog, pinmap, pincfg, shiftcfg, side_mask, clkdiv, divcnt, dev;
  wire [15:0] slot0, slot1, slot2, slot3;
  spi_observed m(.clk(clk), .push_req(push_req), .push_byte(push_byte), .dev_in(dev_in),
      .garbage(garbage), .dly_in(dly_in), .started(started), .chosen(chosen), .dev(dev),
      .qn(qn), .q0(q0), .q1(q1), .cur(cur), .falls(falls), .got(got), .nbit(nbit),
      .pushes(pushes), .fetch_q(fetch_q), .rx_level(rx_level), .sck(sck), .sck_p(sck_p),
      .mosi(mosi), .since(since), .run(run), .wait_cnt(wait_cnt), .sync1(sync1), .sync2(sync2),
      .dly(dly), .probe_pc(pc), .probe_delay(delay), .probe_page(page), .probe_trap(trap),
      .probe_osr(osr), .probe_osr_cnt(osr_cnt), .probe_isr(isr), .probe_isr_cnt(isr_cnt),
      .probe_prog(prog), .probe_pinmap(pinmap), .probe_pincfg(pincfg), .probe_shiftcfg(shiftcfg),
      .probe_side_mask(side_mask), .probe_annul(annul), .probe_div_hit(div_hit),
      .probe_clkdiv(clkdiv), .probe_divcnt(divcnt), .probe_tx_count(level),
      .rp(rp), .wp(wp), .rrp(rrp), .rwp(rwp), .slot0(slot0), .slot1(slot1), .slot2(slot2), .slot3(slot3));

  wire fall = !sck && sck_p;
  wire shifted = pc != 0 || fall;
  wire prefetched = (pc == 1 || pc == 2) && nbit == 0;
  wire [7:0] tx = prefetched ? q0 : cur;
  wire [3:0] bit_count = {1'b0, falls[2:0]} + 4'd1;
  wire [2:0] samples = falls[2:0] + {2'b0, fall};
  wire [7:0] rx = got[0] ? dev[7:0] : dev[15:8];
  wire [15:0] slots [0:3];
  assign slots[0] = slot0;
  assign slots[1] = slot1;
  assign slots[2] = slot2;
  assign slots[3] = slot3;
  wire [1:0] second = rp + 2'd1;

  always @(*) if (started) begin
    assert (chosen && div_hit && clkdiv == 0 && divcnt == 0 && delay == 0);
    assert (fetch_q == pc && pc <= 3 && annul == (pc == 2) && trap == 0 && page == 0);
    assert (prog == 16'h0c00 && shiftcfg == 16'h088c && pinmap == 16'h2001);
    assert (pincfg == 16'h0081 && side_mask == 1);
    assert (sck == (pc == 2 || pc == 3));
    if (pc != 0) assert (sck_p == (pc == 3));
    assert (nbit == {1'b0, falls[2:0]} + {3'b0, (pc == 3 || fall)});
    assert (falls <= 16 && got == falls[4:3] && pushes <= 2);
    assert ({2'b0,pushes} == {2'b0,got} + {2'b0,qn} + {3'b0,(nbit != 0)});
    assert ({1'b0, qn} == level + {2'b0, prefetched} && level <= 2);
    assert (wp == rp + level[1:0] && rwp == rrp + rx_level[1:0]);
    if (level != 0) assert (slots[rp] == {(prefetched ? q1 : q0),8'b0});
    if (level == 2) assert (slots[second] == {q1,8'b0});
    if (shifted) begin
      assert (osr_cnt == bit_count && osr == ({tx,8'b0} << bit_count));
      assert (mosi == tx[3'd7 - falls[2:0]]);
    end else begin
      assert (nbit == 0 && osr_cnt >= 8);
    end
    if (pc == 0 && !fall) assert (wait_cnt == 0);
    if (pc == 1) assert (wait_cnt <= 1);
    if (pc == 3 || fall) assert (wait_cnt == 0);
    if (pc == 2 || pc == 3 || fall) assert (since >= (pc == 2 ? 2 : 3));
    assert (dly <= 1);
    if (!fall && since >= 2) assert (sync1 == dev[4'd15 - falls[3:0]]);
    if (!fall && since >= 3) assert (sync2 == dev[4'd15 - falls[3:0]]);
    assert (rx_level == {2'b0, (fall && nbit == 8)});
    assert (isr_cnt == {2'b0, samples});
    assert (isr == ({8'b0, rx} >> (4'd8 - {1'b0, samples})));
  end
endmodule
