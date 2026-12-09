/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The shared units of src/pe_core.v against formal/shared_spec.v (written
// from docs/isa.md). formal/shared.sh builds pe_core_x: pe_core flattened,
// with the outputs of the three engines, the MAC and the three line decoders
// cut into free inputs, and the nets the check reads lifted to ports.
//
// So every engine program, every MAC behaviour and every line-decoder output
// is covered at once: what is proven is the glue between them. The engines
// themselves are formal/isa_check.v's and formal/host_check.v's subject, the
// MAC formal/mac_check.v's.
//
// Free on every clock: the host bus (any one write, read load, read commit or
// RAM pre-read per clock, at any address), the pins, and every cut output.
// Assumed (the engines' port contract): one engine does not set and clear
// the same flag in one clock (formal/isa_check.v T2: a tick requests what the
// spec says, and no instruction does both), and FIFO levels are 0-4. Nothing
// else: the FIFO levels, RX head words, MAC requests and line outputs may
// change arbitrarily from clock to clock.
//
// THE CLAIM (formal/shared.sh: BMC from reset, then k-induction, unbounded).
// On every clock, after reset:
//   P1 pins: PIN_OUT, PIN_OE and PIN_LATE are the spec's (engine 0, 1, 2,
//      then the host; reset strap); every engine's pin view is the spec's
//      (synchroniser of two flops, loopback, its line decoder on 12-14);
//   P2 flags: FLAGS is the spec's (engines in order, then the host) and every
//      engine reads FLAGS as it was before the clock;
//   P3 control: every engine's EN, RESTART, STEP, FLUSH and freeze inputs are
//      the spec's (EN at the write's edge, pulses on the clock after; freeze
//      on the clock after an instruction-memory write that reaches it); the
//      instruction memories are written exactly as IMEM_SEL/IMEM_PAGE say;
//   P4 host port: every engine's and line decoder's host strobes are the
//      spec's decode of the bus and BANK; every register read returns the
//      spec's value (the register map), engine blocks the engine's own read;
//   P5 packet RAM and DMA: each channel's ADDR, COUNT and DIR are the
//      spec's; a channel transfers exactly when the spec says (host, then
//      channels 0, 1, 2, then the MAC); RAM_ADDR is the spec's; the tracked
//      RAM word is always the last word the spec says was written to it, and
//      every read of it (host RAM_DATA load after its pre-read, a TX word
//      landing in the engine's FIFO, a MAC read) returns that word;
//   P6 MAC port: only the owner (MAC_CTRL.OWNER with EN) reaches the unit and
//      waits on it; every other engine sees ready and 0.
module shared_check (
    input wire        clk,
    input wire        rst_n,
    input wire [15:0] pins_ext,
    input wire        bus_we, bus_re, bus_pre, bus_rc,
    input wire [6:0]  bus_addr,
    input wire [15:0] bus_wdata,
    input wire [67:0] bus_dec,
    // cut outputs of the engines
    input wire [15:0] om0, ov0, lv0, em0, ev0, om1, ov1, lv1, em1, ev1, om2, ov2, lv2, em2, ev2,
    input wire [7:0]  fs0, fc0, fs1, fc1, fs2, fc2,
    input wire [2:0]  txl0, txl1, txl2, rxl0, rxl1, rxl2,
    input wire [15:0] rxw0, rxw1, rxw2, rdata0, rdata1, rdata2,
    input wire [8:0]  pc0, pc1, pc2, fetch0, fetch1, fetch2,
    input wire        cwe0, cwe1, cwe2,
    input wire [3:0]  cidx0, cidx1, cidx2,
    input wire [15:0] cwd0, cwd1, cwd2,
    // cut outputs of the MAC
    input wire [1:0]  mac_owner,
    input wire        mac_en, mac_busy,
    input wire [15:0] mac_q,
    input wire [39:0] mac_acc,
    input wire        mac_req, mac_we,
    input wire [9:0]  mac_addr,
    input wire [15:0] mac_wd,
    // cut outputs of the line decoders
    input wire [15:0] lrd0, lrd1, lrd2,
    input wire        len0, len1, len2,
    input wire [2:0]  lrx0, lrx1, lrx2
);
  // ---- the core ----------------------------------------------------------
  wire [15:0] pin_out, pin_pad, pin_oe, bus_rdata, c_pin_late;
  wire        fifo_port;
  wire [7:0]  c_flags;
  wire [9:0]  c_ram_addr, p_fa;
  wire [15:0] p_fw;
  wire        c_iwe0, c_iwe1, c_iwe2, c_dpush0, c_dpush1, c_dpush2, c_dpop0, c_dpop1, c_dpop2;
  wire [2:0]  c_iwe = {c_iwe2, c_iwe1, c_iwe0};
  wire [8:0]  c_iwa;
  wire [15:0] dmaa0, dmaa1, dmaa2, dmac0, dmac1, dmac2;
  wire [68:0] c_chs;
  wire [2:0]  c_dpush = {c_dpush2, c_dpush1, c_dpush0}, c_dpop = {c_dpop2, c_dpop1, c_dpop0};
  wire        c_mac_gnt;
  // per engine e: {en, restart, step, flush, freeze, sel, ext, we, re, rc}
  wire        e0_en, e0_restart, e0_step, e0_flush, e0_freeze, e0_sel, e0_ext, e0_we, e0_re, e0_rc;
  wire        e1_en, e1_restart, e1_step, e1_flush, e1_freeze, e1_sel, e1_ext, e1_we, e1_re, e1_rc;
  wire        e2_en, e2_restart, e2_step, e2_flush, e2_freeze, e2_sel, e2_ext, e2_we, e2_re, e2_rc;
  wire [9:0]  ei0 = {e0_en, e0_restart, e0_step, e0_flush, e0_freeze, e0_sel, e0_ext, e0_we, e0_re, e0_rc};
  wire [9:0]  ei1 = {e1_en, e1_restart, e1_step, e1_flush, e1_freeze, e1_sel, e1_ext, e1_we, e1_re, e1_rc};
  wire [9:0]  ei2 = {e2_en, e2_restart, e2_step, e2_flush, e2_freeze, e2_sel, e2_ext, e2_we, e2_re, e2_rc};
  wire [15:0] c_sync2, c_sync1;
  wire [2:0]  c_ctrl, c_imem_sel, c_imem_page;
  wire        c_ctrl2;
  wire [1:0]  c_bank;
  wire [3:0]  eoff0, eoff1, eoff2;
  wire [15:0] ehw0, ehw1, ehw2, ewd0, ewd1, ewd2, epin0, epin1, epin2, edw0, edw1, edw2;
  wire [15:0] ecq0, ecq1, ecq2;
  wire [1:0]  ehwx0, ehwx1, ehwx2;
  wire        ehf0, ehf1, ehf2, ecr0, ecr1, ecr2;
  wire [7:0]  efl0, efl1, efl2;
  wire [8:0]  ia0, ia1, ia2;            // each instruction memory's address
  wire        imwe0, imwe1, imwe2;
  wire [15:0] imwd0, imwd1, imwd2;
  wire [3:0]  lwr0, lwr1, lwr2;
  wire [15:0] lpin0, lpin1, lpin2;
  wire        m_cwe, m_ctrl_we;
  wire [3:0]  m_cidx, m_qidx;
  wire [15:0] m_cwd, m_rdata;

  pe_core_x dut (
      .clk(clk), .rst_n(rst_n), .pins_ext(pins_ext), .pin_out(pin_out), .pin_pad(pin_pad),
      .pin_oe(pin_oe), .bus_we(bus_we), .bus_re(bus_re), .bus_pre(bus_pre), .bus_rc(bus_rc),
      .bus_addr(bus_addr), .bus_wdata(bus_wdata), .bus_rdata(bus_rdata), .bus_dec(bus_dec),
      .fifo_port(fifo_port),
      .om0(om0), .ov0(ov0), .lv0(lv0), .em0(em0), .ev0(ev0),
      .om1(om1), .ov1(ov1), .lv1(lv1), .em1(em1), .ev1(ev1),
      .om2(om2), .ov2(ov2), .lv2(lv2), .em2(em2), .ev2(ev2),
      .fs0(fs0), .fc0(fc0), .fs1(fs1), .fc1(fc1), .fs2(fs2), .fc2(fc2),
      .txl0(txl0), .txl1(txl1), .txl2(txl2), .rxl0(rxl0), .rxl1(rxl1), .rxl2(rxl2),
      .rxw0(rxw0), .rxw1(rxw1), .rxw2(rxw2), .rdata0(rdata0), .rdata1(rdata1), .rdata2(rdata2),
      .pc0(pc0), .pc1(pc1), .pc2(pc2), .fetch0(fetch0), .fetch1(fetch1), .fetch2(fetch2),
      .cwe0(cwe0), .cwe1(cwe1), .cwe2(cwe2), .cidx0(cidx0), .cidx1(cidx1), .cidx2(cidx2),
      .cwd0(cwd0), .cwd1(cwd1), .cwd2(cwd2),
      .mac_owner(mac_owner), .mac_en(mac_en), .mac_busy(mac_busy), .mac_q(mac_q),
      .mac_acc(mac_acc), .mac_req(mac_req), .mac_we(mac_we), .mac_addr(mac_addr), .mac_wd(mac_wd),
      .lrd0(lrd0), .lrd1(lrd1), .lrd2(lrd2), .len0(len0), .len1(len1), .len2(len2),
      .lrx0(lrx0), .lrx1(lrx1), .lrx2(lrx2),
      // observed
      .c_pin_late(c_pin_late), .c_flags(c_flags), .c_ram_addr(c_ram_addr),
      .p_fa(p_fa), .p_fw(p_fw), .c_iwe0(c_iwe0), .c_iwe1(c_iwe1), .c_iwe2(c_iwe2), .c_iwa(c_iwa),
      .dmaa0(dmaa0), .dmaa1(dmaa1), .dmaa2(dmaa2), .dmac0(dmac0), .dmac1(dmac1), .dmac2(dmac2),
      .c_chs(c_chs), .c_dpush0(c_dpush0), .c_dpush1(c_dpush1), .c_dpush2(c_dpush2),
      .c_dpop0(c_dpop0), .c_dpop1(c_dpop1), .c_dpop2(c_dpop2), .c_mac_gnt(c_mac_gnt),
      .c_sync2(c_sync2), .c_sync1(c_sync1), .c_ctrl(c_ctrl), .c_ctrl2(c_ctrl2), .c_bank(c_bank),
      .c_imem_sel(c_imem_sel), .c_imem_page(c_imem_page),
      .e0_en(e0_en), .e0_restart(e0_restart), .e0_step(e0_step), .e0_flush(e0_flush), .e0_freeze(e0_freeze),
      .e0_sel(e0_sel), .e0_ext(e0_ext), .e0_we(e0_we), .e0_re(e0_re), .e0_rc(e0_rc),
      .e1_en(e1_en), .e1_restart(e1_restart), .e1_step(e1_step), .e1_flush(e1_flush), .e1_freeze(e1_freeze),
      .e1_sel(e1_sel), .e1_ext(e1_ext), .e1_we(e1_we), .e1_re(e1_re), .e1_rc(e1_rc),
      .e2_en(e2_en), .e2_restart(e2_restart), .e2_step(e2_step), .e2_flush(e2_flush), .e2_freeze(e2_freeze),
      .e2_sel(e2_sel), .e2_ext(e2_ext), .e2_we(e2_we), .e2_re(e2_re), .e2_rc(e2_rc),
      .eoff0(eoff0), .eoff1(eoff1), .eoff2(eoff2),
      .ehw0(ehw0), .ehw1(ehw1), .ehw2(ehw2), .ewd0(ewd0), .ewd1(ewd1), .ewd2(ewd2),
      .epin0(epin0), .epin1(epin1), .epin2(epin2), .edw0(edw0), .edw1(edw1), .edw2(edw2),
      .ecq0(ecq0), .ecq1(ecq1), .ecq2(ecq2), .ehwx0(ehwx0), .ehwx1(ehwx1), .ehwx2(ehwx2),
      .ehf0(ehf0), .ehf1(ehf1), .ehf2(ehf2), .ecr0(ecr0), .ecr1(ecr1), .ecr2(ecr2),
      .efl0(efl0), .efl1(efl1), .efl2(efl2),
      .ia0(ia0), .ia1(ia1), .ia2(ia2), .imwe0(imwe0), .imwe1(imwe1), .imwe2(imwe2),
      .imwd0(imwd0), .imwd1(imwd1), .imwd2(imwd2),
      .lwr0(lwr0), .lwr1(lwr1), .lwr2(lwr2), .lpin0(lpin0), .lpin1(lpin1), .lpin2(lpin2),
      .m_cwe(m_cwe), .m_ctrl_we(m_ctrl_we), .m_cidx(m_cidx), .m_qidx(m_qidx), .m_cwd(m_cwd),
      .m_rdata(m_rdata)
  );

  // ---- the spec ----------------------------------------------------------
  wire [15:0] s_pin_out, s_pin_oe, s_pin_late, s_fw, s_sync1, s_sync2, s_land_word, s_pre_word;
  wire [15:0] s_mrd_word, s_view;
  wire [7:0]  s_flags;
  wire [2:0]  s_en, s_restart, s_step, s_flush, s_freeze, s_imem_sel, s_imem_page;
  wire [2:0]  s_dir, s_win, s_land, s_xfer, s_push, s_commit, s_esel;
  wire        s_fw_known, s_loop, s_land_known, s_pre_known, s_mrd_known, s_host_ram, s_mac_gnt, s_eany;
  wire [1:0]  s_bank;
  wire [9:0]  s_ram_addr;
  wire [29:0] s_addr;
  wire [32:0] s_count;

  shared_spec spec (
      .clk(clk), .rst_n(rst_n), .bus_we(bus_we), .bus_re(bus_re), .bus_pre(bus_pre),
      .bus_rc(bus_rc), .bus_addr(bus_addr), .bus_wdata(bus_wdata), .pins_ext(pins_ext),
      .out_mask({om2, om1, om0}), .out_val({ov2, ov1, ov0}), .late_val({lv2, lv1, lv0}),
      .oe_mask({em2, em1, em0}), .oe_val({ev2, ev1, ev0}),
      .flag_set({fs2, fs1, fs0}), .flag_clr({fc2, fc1, fc0}),
      .tx_level({txl2, txl1, txl0}), .rx_level({rxl2, rxl1, rxl0}), .rx_word({rxw2, rxw1, rxw0}),
      .mac_req(mac_req), .mac_we(mac_we), .mac_addr(mac_addr), .mac_wd(mac_wd), .fa(p_fa),
      .pin_out(s_pin_out), .pin_oe(s_pin_oe), .pin_late(s_pin_late), .flags(s_flags),
      .en(s_en), .loopback(s_loop), .bank(s_bank), .imem_sel(s_imem_sel), .imem_page(s_imem_page),
      .restart(s_restart), .step(s_step), .flush(s_flush), .freeze(s_freeze),
      .ram_addr(s_ram_addr), .ch_addr(s_addr), .ch_dir(s_dir), .ch_win(s_win), .ch_count(s_count),
      .fw(s_fw), .fw_known(s_fw_known), .sync1(s_sync1), .sync2(s_sync2), .land(s_land), .land_known(s_land_known),
      .land_word(s_land_word), .pre_known(s_pre_known), .pre_word(s_pre_word),
      .mrd_known(s_mrd_known), .mrd_word(s_mrd_word),
      .host_ram(s_host_ram), .xfer(s_xfer), .mac_gnt(s_mac_gnt), .host_push(s_push),
      .host_commit(s_commit), .eng_sel(s_esel), .eng_any(s_eany), .pin_view(s_view)
  );

  // ---- assumptions: the bus and the engines' port contract ---------------
  wire [67:0] f_dec;
  pe_hostdec #(.REG(0)) f_hd (.clk(clk), .we(bus_we), .addr(bus_addr), .dec(f_dec));
  reg f_past = 1'b0;
  always @(posedge clk) f_past <= 1'b1;
  always @(*) begin
    if (!f_past) assume (!rst_n);
    // one bus operation per clock (pe_core's own assumption of this,
    // {1'b0, bus_we} + bus_re + bus_rc + bus_pre <= 2'd1, wraps at 4 and
    // admits all four at once)
    assume ({2'b0, bus_we} + {2'b0, bus_re} + {2'b0, bus_rc} + {2'b0, bus_pre} <= 3'd1);
    // the decoded bus is the decode of this clock's bus (formal/hostdec.v
    // proves the chip's registered decode equal to it)
    assume (bus_dec == f_dec);
    // FIFO levels are 0-4 (pe_fifo)
    assume (txl0 <= 3'd4 && txl1 <= 3'd4 && txl2 <= 3'd4 && rxl0 <= 3'd4 && rxl1 <= 3'd4 && rxl2 <= 3'd4);
    assume ((fs0 & fc0) == 8'h0 && (fs1 & fc1) == 8'h0 && (fs2 & fc2) == 8'h0);
  end

  // clocks since reset ended (the synchroniser's reset value is not in the docs)
  reg [1:0] g_up = 2'd0;
  always @(posedge clk) g_up <= !rst_n ? 2'd0 : (g_up == 2'd2 ? 2'd2 : g_up + 2'd1);

  // ---- P1 pins, P2 flags ----------------------------------------------------
  wire [15:0] view = s_view;
  wire view_ok = s_loop || g_up == 2'd2;
  function [15:0] eview(input [15:0] v, input l, input [2:0] r);
    eview = l ? {v[15], r, v[11:0]} : v;
  endfunction
  always @(*) if (f_past) begin
    assert (pin_out == s_pin_out);
    assert (pin_oe == s_pin_oe);
    assert (c_pin_late == s_pin_late);
    assert (c_flags == s_flags);
    assert (efl0 == s_flags && efl1 == s_flags && efl2 == s_flags);
    // the control registers (also visible through the register map)
    assert (c_ctrl == {s_loop, s_en[1:0]} && c_ctrl2 == s_en[2] && c_bank == s_bank);
    assert (c_imem_sel == s_imem_sel && c_imem_page == s_imem_page);
    if (g_up == 2'd2) assert (c_sync2 == s_sync2);
    if (g_up != 2'd0) assert (c_sync1 == s_sync1);
    if (rst_n && view_ok) begin
      assert (epin0 == eview(view, len0, lrx0));
      assert (epin1 == eview(view, len1, lrx1));
      assert (epin2 == eview(view, len2, lrx2));
      assert (lpin0 == view && lpin1 == view && lpin2 == view);
    end
  end

  // ---- P3 control and instruction memories --------------------------------
  wire wr = rst_n && bus_we;
  wire im_w = wr && !bus_addr[6];
  task ctl(input [9:0] ei, input [1:0] k);
    begin
      assert (ei[9] == s_en[k]);
      assert (ei[8] == s_restart[k]);
      if (!ei[8]) assert (ei[7] == s_step[k]);   // RESTART wins over STEP (the engine's rule)
      assert (ei[6] == s_flush[k]);
      assert (ei[5] == s_freeze[k]);
    end
  endtask
  always @(*) if (f_past) begin
    ctl(ei0, 0); ctl(ei1, 1); ctl(ei2, 2);
    assert (c_iwe == (im_w ? s_imem_sel : 3'b000));
    assert (imwe0 == c_iwe[0] && imwe1 == c_iwe[1] && imwe2 == c_iwe[2]);
    assert (ia0 == (c_iwe[0] ? {s_imem_page, bus_addr[5:0]} : fetch0));
    assert (ia1 == (c_iwe[1] ? {s_imem_page, bus_addr[5:0]} : fetch1));
    assert (ia2 == (c_iwe[2] ? {s_imem_page, bus_addr[5:0]} : fetch2));
    if (|c_iwe) assert (imwd0 == bus_wdata && imwd1 == bus_wdata && imwd2 == bus_wdata);
  end

  // ---- P4 host port -------------------------------------------------------
  wire [3:0] off = bus_addr[3:0];
  wire       ext = s_bank[1];
  task eport(input [9:0] ei, input [3:0] eo, input [15:0] hw, input [1:0] hwx, input hf,
             input [15:0] wd, input [3:0] lwr, input [1:0] k);
    begin
      assert (ei[4] == s_esel[k] && ei[3] == ext);
      assert (ei[2] == bus_we && ei[1] == bus_re && ei[0] == bus_rc);
      assert (eo == off && wd == bus_wdata);
      assert (hw == ((s_esel[k] && !ext && bus_we) ? (16'h0001 << off) : 16'h0000));
      assert (hwx == {s_esel[k] && ext && bus_we && off == 4'h8, s_esel[k] && ext && bus_we && off == 4'h7});
      assert (hf == (s_esel[k] && !ext && off == 4'hF));
      assert (lwr == ((s_esel[k] && ext && bus_we && off < 4'h4) ? (4'h1 << off[1:0]) : 4'h0));
    end
  endtask

  // the register map (docs/isa.md 4), for this clock's address
  function [15:0] dview(input [9:0] a, input [10:0] n, input d);
    dview = {d, n == 11'h7FF ? 8'd255 : (n > 11'd254 ? 8'd254 : n[7:0]), a[6:0]};
  endfunction
  wire [9:0]  a0 = s_addr[9:0], a1 = s_addr[19:10], a2 = s_addr[29:20];
  wire [10:0] n0 = s_count[10:0], n1 = s_count[21:11], n2 = s_count[32:22];
  reg [15:0] rd; reg rd_known;
  always @(*) begin
    rd_known = 1'b1; rd = 16'h0;
    if (!bus_addr[6]) rd = 16'h0;
    else if (bus_addr[6:5] == 2'b10) begin
      if (s_esel[0]) rd = (ext && off < 4'h4) ? lrd0 : rdata0;
      else if (s_esel[1]) rd = (ext && off < 4'h4) ? lrd1 : rdata1;
      else if (s_esel[2]) rd = (ext && off < 4'h4) ? lrd2 : rdata2;
      else rd = 16'h0;
    end else case (bus_addr)
      7'h60: rd = {13'd0, s_loop, s_en[1:0]};
      7'h61: rd = {8'd0, s_flags};
      7'h62: begin rd = view; rd_known = view_ok; end
      7'h63: rd = s_pin_out;
      7'h64: rd = s_pin_oe;
      7'h65: rd = 16'h5045;
      7'h68: rd = {6'd0, s_ram_addr};
      7'h69: begin rd = s_pre_word; rd_known = s_pre_known && bus_re; end
      7'h6A: rd = dview(a0, n0, s_dir[0]);
      7'h6B: rd = dview(a1, n1, s_dir[1]);
      7'h6E: rd = 16'h0005;
      7'h6F: rd = s_pin_late;
      7'h70: rd = {13'd0, s_imem_sel};
      7'h71: rd = {13'd0, s_imem_page};
      7'h72: rd = s_bank[0] ? {s_dir[2], 5'd0, a2} : {s_dir[0], 5'd0, a0};
      7'h73: rd = s_bank[0] ? {5'd0, n2} : {5'd0, n0};
      7'h74: rd = s_bank[0] ? 16'h0 : {s_dir[1], 5'd0, a1};
      7'h75: rd = s_bank[0] ? 16'h0 : {5'd0, n1};
      7'h76: rd = {7'd0, s_bank[0] ? pc2 : pc0};
      7'h77: rd = s_bank[0] ? 16'h0 : {7'd0, pc1};
      7'h78: rd = {14'd0, s_bank};
      7'h79: rd = {15'd0, s_en[2]};
      7'h7A: rd = {mac_busy, 12'd0, mac_en, mac_owner};
      7'h7B: rd = mac_acc[15:0];
      7'h7C: rd = mac_acc[31:16];
      7'h7D: rd = 16'h001F;
      default: rd = 16'h0;   // 0x66, 0x67, 0x6C, 0x6D write-only; 0x7E, 0x7F unused
    endcase
  end

  always @(*) if (f_past && rst_n) begin
    eport(ei0, eoff0, ehw0, ehwx0, ehf0, ewd0, lwr0, 0);
    eport(ei1, eoff1, ehw1, ehwx1, ehf1, ewd1, lwr1, 1);
    eport(ei2, eoff2, ehw2, ehwx2, ehf2, ewd2, lwr2, 2);
    if (rd_known) assert (bus_rdata == rd);
    assert (fifo_port == (s_eany && !ext && off == 4'hF));
  end

  // ---- P5 packet RAM and DMA ----------------------------------------------
  always @(*) if (f_past) begin
    assert (c_ram_addr == s_ram_addr);
    assert (dmaa0 == {s_dir[0], 5'd0, a0} && dmac0 == {5'd0, n0});
    assert (dmaa1 == {s_dir[1], 5'd0, a1} && dmac1 == {5'd0, n1});
    assert (dmaa2 == {s_dir[2], 5'd0, a2} && dmac2 == {5'd0, n2});
    // lemma: the short-form window bit is pe_dma's LEGACY bit
    assert (c_chs[22] == s_win[0] && c_chs[45] == s_win[1] && c_chs[68] == s_win[2]);
    // spec invariant: a short-form channel stays in words 0-127
    assert ((!s_win[0] || a0[9:7] == 3'd0) && (!s_win[1] || a1[9:7] == 3'd0) && (!s_win[2] || a2[9:7] == 3'd0));
    // the tracked word holds the last word written to it
    if (s_fw_known) assert (p_fw == s_fw);
    assert (c_dpush == s_land);
    if (rst_n) begin
      assert (c_dpop == (s_xfer & s_dir));
      assert (c_mac_gnt == s_mac_gnt);
    end
    // reads of the tracked word return it
    if (s_land_known) begin
      if (s_land[0]) assert (edw0 == s_land_word);
      if (s_land[1]) assert (edw1 == s_land_word);
      if (s_land[2]) assert (edw2 == s_land_word);
    end
    if (s_mrd_known) assert (m_rdata == s_mrd_word);
  end

  // ---- P6 MAC port --------------------------------------------------------
  wire [2:0] own = {3{mac_en}} & {mac_owner == 2'd2, mac_owner == 2'd1, mac_owner == 2'd0};
  always @(*) if (f_past && rst_n) begin
    assert (ecr0 == !(own[0] && mac_busy) && ecq0 == (own[0] ? mac_q : 16'h0));
    assert (ecr1 == !(own[1] && mac_busy) && ecq1 == (own[1] ? mac_q : 16'h0));
    assert (ecr2 == !(own[2] && mac_busy) && ecq2 == (own[2] ? mac_q : 16'h0));
    assert (m_cwe == |(own & {cwe2, cwe1, cwe0}));
    if (own[0]) assert (m_cidx == cidx0 && m_qidx == cidx0 && (!cwe0 || m_cwd == cwd0));
    if (own[1]) assert (m_cidx == cidx1 && m_qidx == cidx1 && (!cwe1 || m_cwd == cwd1));
    if (own[2]) assert (m_cidx == cidx2 && m_qidx == cidx2 && (!cwe2 || m_cwd == cwd2));
    assert (m_ctrl_we == (bus_we && bus_addr == 7'h7A));
  end

`ifdef SHARED_COVER
  always @(*) if (f_past && rst_n) begin
    cover (s_land_known && s_land[2]);                         // a TX word from the tracked address, channel 2
    cover (s_pre_known && bus_re && bus_addr == 7'h69 && s_fw != 16'h0);  // the host reads it back
    cover (s_xfer[1] && s_dir[1] && s_addr[19:10] == p_fa);   // RX DMA writes it
    cover (s_mac_gnt && mac_we && mac_addr == p_fa);           // the MAC writes it
    cover (s_mrd_known);                                       // the MAC reads it
    cover (om0[3] && om1[3] && om2[3] && ov2[3] != ov1[3]);    // three engines on one pin
    cover (s_win[0] && s_xfer[0] && a0[6:0] == 7'h7F);         // short-form wrap 127 -> 0
    cover (fs0[1] && fc1[1] && fs2[1]);                        // three engines on one flag
    cover (s_restart[2] && s_en[2]);
  end
`endif
endmodule
