/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// v5 stage 3: the MAC is constant-time (docs/v5-stage-designs.md 3.3).
//
// Two copies of pe_mac (A and B) from the same reset get the same command
// indexes on the same clocks, the same MAC_CTRL writes and the same RAM
// grants. Everything that is data is free per copy at every clock: the
// operand of every MULA, MUL, MACC, LOG and WR, the address of INC and RD,
// every RAM word read, and so the accumulator, the products and every
// result. Pointer and CFG writes (PA, PB, PW, CFG), RUN/BIAS operands and GIVE are
// the program's own constants and are the same in both.
//
// THE CLAIM: on every clock both copies are equally BUSY and make the same
// RAM requests (request, write, and the RAM_ADDR of every RUN/BIAS/WR
// access, which come from the pointers). So no operand, RAM word or
// accumulator value can change when the owning engine's mput/mget
// complete, or when the RAM port is free for anyone. (Addresses of INC and
// RD are the program's data, like a DMA address, and are not claimed.)
//
// Proved unbounded (k-induction) by formal/mac_run.sh.
module mac_ct (
    input wire        clk,
    input wire        rst_n,
    input wire        ctrl_we,
    input wire [15:0] ctrl_wdata,
    input wire        cmd_we,
    input wire [3:0]  cmd_idx,
    input wire [15:0] data_a,     // the operand, per copy...
    input wire [15:0] data_b,
    input wire        gnt,        // one RAM grant pattern
    input wire [15:0] rdata_a,    // RAM words read: free per copy
    input wire [15:0] rdata_b,
    input wire [3:0]  q_idx
);

  wire        busy_a, busy_b, req_a, req_b, we_a, we_b;
  wire [9:0]  addr_a, addr_b;
  wire [1:0]  own_a, own_b;
  wire        en_a, en_b;
  // the sequencer and pointers, lifted to ports by formal/mac_run.sh (expose)
  wire [3:0]  cmd_a_, cmd_b_;
  wire [1:0]  ph_a, ph_b;
  wire [2:0]  tl_a, tl_b;
  wire [9:0]  cnt_a, cnt_b, pa_a, pa_b, pb_a, pb_b, pw_a, pw_b, cfg_a, cfg_b;
  wire [2:0]  rtag_a, rtag_b, issue_tag_a, issue_tag_b;
  wire        issued_a, issued_b, issue_byte_a, issue_byte_b, rbyte_a, rbyte_b;
  wire        slot_a, slot_b, ab_a, ab_b, bb_a, bb_b, rv_a, rv_b, mv_a, mv_b, pv_a, pv_b;

  pe_mac_x u_a (.clk(clk), .rst_n(rst_n), .ctrl_we(ctrl_we), .ctrl_wdata(ctrl_wdata),
              .owner(own_a), .en(en_a), .busy(busy_a), .cmd_we(cmd_we), .cmd_idx(cmd_idx),
              .cmd_data(data_a), .q_idx(q_idx), .q(), .acc_o(), .ram_req(req_a), .ram_we(we_a),
              .ram_addr(addr_a), .ram_wdata(), .ram_gnt(gnt && req_a), .ram_rdata(rdata_a),
              .cmd(cmd_a_), .ph(ph_a), .tl(tl_a), .cnt(cnt_a), .slot(slot_a), .ab(ab_a), .bb(bb_a),
              .issued(issued_a), .issue_tag(issue_tag_a), .issue_byte(issue_byte_a),
              .rv(rv_a), .rtag(rtag_a), .rbyte(rbyte_a), .mv(mv_a), .pv(pv_a), .pa(pa_a), .pb(pb_a), .pw(pw_a), .cfg(cfg_a));
  pe_mac_x u_b (.clk(clk), .rst_n(rst_n), .ctrl_we(ctrl_we), .ctrl_wdata(ctrl_wdata),
              .owner(own_b), .en(en_b), .busy(busy_b), .cmd_we(cmd_we), .cmd_idx(cmd_idx),
              .cmd_data(data_b), .q_idx(q_idx), .q(), .acc_o(), .ram_req(req_b), .ram_we(we_b),
              .ram_addr(addr_b), .ram_wdata(), .ram_gnt(gnt && req_b), .ram_rdata(rdata_b),
              .cmd(cmd_b_), .ph(ph_b), .tl(tl_b), .cnt(cnt_b), .slot(slot_b), .ab(ab_b), .bb(bb_b),
              .issued(issued_b), .issue_tag(issue_tag_b), .issue_byte(issue_byte_b),
              .rv(rv_b), .rtag(rtag_b), .rbyte(rbyte_b), .mv(mv_b), .pv(pv_b), .pa(pa_b), .pb(pb_b), .pw(pw_b), .cfg(cfg_b));

  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;

  // the commands whose operand is the program's (pointers, CFG, RUN n, the
  // BIAS clear bit, the GIVE target engine); every other operand is data
  wire ctl_cmd = cmd_idx == 4'd0 || cmd_idx == 4'd1 || cmd_idx == 4'd2 || cmd_idx == 4'd3 ||
                 cmd_idx == 4'd4 || cmd_idx == 4'd5 || cmd_idx == 4'd13;

  always @(*) begin
    if (!f_past_valid) assume (!rst_n);
    // an engine issues a command only while the unit is idle (pe_engine)
    if (busy_a) assume (!cmd_we);
    if (cmd_we && ctl_cmd) assume (data_a == data_b);
  end

  always @(*) begin
    if (f_past_valid && rst_n) begin
      // THE CLAIM
      assert (busy_a == busy_b);
      assert (req_a == req_b && we_a == we_b);
      if (req_a && !(cmd_a_ == 4'd7 || cmd_a_ == 4'd8)) assert (addr_a == addr_b);
      // the inductive strengthening: the sequencer and the pointers agree
      assert (ph_a == ph_b && cmd_a_ == cmd_b_ && tl_a == tl_b && cnt_a == cnt_b);
      assert (slot_a == slot_b && ab_a == ab_b && bb_a == bb_b);
      assert (issued_a == issued_b && issue_tag_a == issue_tag_b && issue_byte_a == issue_byte_b);
      assert (rbyte_a == rbyte_b);
      assert (rv_a == rv_b && rtag_a == rtag_b && mv_a == mv_b && pv_a == pv_b);
      assert (pa_a == pa_b && pb_a == pb_b && pw_a == pw_b && cfg_a == cfg_b);
      assert (own_a == own_b && en_a == en_b);
    end
  end

endmodule
