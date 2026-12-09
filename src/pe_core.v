/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// v5-speed: width of the decoded host bus (pe_hostdec, end of this file)
`define HD_W 68

// PEMU core: three engines (v5 stage 4; v4 had two), each with its own
// instruction memory, pin registers, event flags, the packet RAM with its DMA
// channels and the host register bus. v5: the memories are SRAM macros
// (pe_sram): 512 words per engine (page 0, the first 64, is the v4 memory)
// and a 1,024-word packet RAM (the first 128 words are the v4 RAM). Engine 2
// sits behind BANK.ENG (its registers at 0x40-0x4F, its DMA channel at
// 0x72/0x73, its PC at 0x76) and has its own control register, CTRL2.
// Matches sw/pemu/model.py (Core).
module pe_core (
    input  wire        clk,
    input  wire        rst_n,

    // External pins: [7:0] = uio_in, [15:8] = ui_in
    input  wire [15:0] pins_ext,
    output reg  [15:0] pin_out,   // architectural PIN_OUT
    output wire [15:0] pin_pad,   // what the pads drive (late pins half a clock later)
    output reg  [15:0] pin_oe,

    // Host register bus: at most one write, read load (re), read commit
    // (rc) or pre-read (pre: at least two clocks before a RAM load) per clock
    input  wire        bus_we,
    input  wire        bus_re,
    input  wire        bus_pre,
    input  wire        bus_rc,
    input  wire [6:0]  bus_addr,
    input  wire [15:0] bus_wdata,
    output reg  [15:0] bus_rdata,
    // v5-speed: bus_we and bus_addr decoded (pe_hostdec, below): on the chip
    // registered in step with them, so no write enable waits for an address
    // compare; it always equals pe_hostdec's decode of this clock's bus_we
    // and bus_addr (formal/hostdec.v proves it)
    input  wire [`HD_W-1:0] bus_dec,
    output wire             fifo_port
);

  localparam A_CTRL = 7'h60, A_FLAGS = 7'h61, A_PIN_IN = 7'h62, A_PIN_OUT = 7'h63,
             A_PIN_OE = 7'h64, A_ID = 7'h65, A_PIN_SET = 7'h66, A_PIN_CLR = 7'h67,
             A_RAM_ADDR = 7'h68, A_RAM_DATA = 7'h69, A_DMA0 = 7'h6A, A_DMA1 = 7'h6B,
             A_FLAG_SET = 7'h6C, A_FLAG_CLR = 7'h6D, A_VERSION = 7'h6E, A_PIN_LATE = 7'h6F,
             A_IMEM_SEL = 7'h70, A_IMEM_PAGE = 7'h71,
             // v5 1b
             A_DMA0_ADDR = 7'h72, A_DMA0_COUNT = 7'h73, A_DMA1_ADDR = 7'h74, A_DMA1_COUNT = 7'h75,
             A_PC0 = 7'h76, A_PC1 = 7'h77, A_BANK = 7'h78, A_FEATURES = 7'h7D,
             // v5 stage 4
             A_CTRL2 = 7'h79,
             // v5 stage 3
             A_MAC_CTRL = 7'h7A, A_MAC_ACC0 = 7'h7B, A_MAC_ACC1 = 7'h7C;
  localparam [15:0] CHIP_ID = 16'h5045, VERSION = 16'h0005;
  // FEATURES: [0] CRC32, [1] MAC, [2] LINE, [5:3] engines, [7:6] RAM size
  // (0 = 1,024 words). Each stage sets its bit.
  localparam [15:0] FEATURES = {8'd0, 2'd0, 3'd3, 1'b1, 1'b1, 1'b1};  // S2 CRC32, S3 MAC, S4 3 engines, S5 LINE

  // One instruction memory per engine, each read only by its engine's fetch.
  // The host writes them through the 0x00-0x3F window (IMEM_SEL picks which)
  // and cannot read them back: a host read port would be a third
  // 64-to-1 multiplexer, and on this process wiring is the scarce resource.
  // The memories themselves are at the end of this module.
  wire [15:0] instr0, instr1, instr2;  // each engine's fetched instruction
  reg [9:0]  ram_addr;     // host port address (v5 1b: 10 bits)
  reg [1:0]  bank;         // v5 1b BANK: [0] ENG (engines 2/3), [1] EXT (extension registers)
  reg [2:0]  ctrl;  // [1:0] engine enables, [2] loopback
  reg        ctrl2; // CTRL2 [0]: engine 2 enable (stage 4)
  reg [2:0]  imem_sel;  // which memories a host write reaches: [c] engine c
  reg [2:0]  imem_page; // v5: which 64-word page of them the 0x00-0x3F window writes
  reg [7:0]  flags;
  reg [15:0] sync1, sync2;
  reg [15:0] pin_late;  // pins whose last write was "late"
  reg [15:0] pin_neg;   // PIN_OUT captured on the falling clock edge

  // Dedicated-output rising-edge controls encode early 0, late, early 1 as 00, 01, 11
  // (pad_if_low, pad_if_high). Between any two codes the bits move in
  // the same direction, so clock-to-Q skew cannot pulse this AND-OR.
  // On the falling edge only pin_neg can change.
  reg [15:8] pad_if_low, pad_if_high;
  always @(negedge clk) pin_neg <= pin_out;
  assign pin_pad[15:8] = pad_if_low | (pad_if_high & pin_neg[15:8]);

  // Dual-edge GPIO data. Only one XOR input can move on each edge.
  // At a fall, choose the falling phase that makes the pad equal PIN_OUT.
  // At a rise, an early write can change the rising phase. A late write
  // or OE release holds it. No release depends on relative cell delays.
  reg [7:0] gpio_rise, gpio_fall, gpio_valid;
  reg reset_rise, reset_fall;
  always @(posedge clk) reset_rise <= !rst_n;
  always @(negedge clk) begin
    reset_fall <= reset_rise;
    gpio_fall <= reset_rise ? 8'h00 : pin_out[7:0] ^ gpio_rise;
  end
  // A reset fall supplies a known zero reference even if the power-up
  // phases were X. PIN_OUT is zero on that fall. On the first live rise
  // an early one can pass, and a late write starts from zero. By the
  // following fall the ordinary two-phase encoding is established again.
  wire [7:0] gpio_from_reset = {8{!reset_fall}} | pin_out[7:0];
  assign pin_pad[7:0] = gpio_from_reset & gpio_valid & (gpio_rise ^ gpio_fall);

  wire loopback = ctrl[2];

  // What the engines see on their inputs
  wire [7:0]  lb_low = (pin_out[7:0] & pin_oe[7:0]) | ~pin_oe[7:0];
  wire [15:0] pin_in = loopback ? {pin_out[15:8], lb_low} : sync2;

  // v5-speed: the decoded host bus (pe_hostdec). wc[k]: a write to 0x60 + k;
  // wlo[k] / whi[k]: to 0x40 + k / 0x50 + k; wim: to the instruction memory
  // window 0x00-0x3F; a4f, a5f, a69: bus_addr is 0x4F, 0x5F, 0x69 (for the
  // read strobes). Bank-dependent selects are made from these and BANK.
  wire [31:0] wc  = bus_dec[31:0];
  wire [15:0] wlo = bus_dec[47:32];
  wire [15:0] whi = bus_dec[63:48];
  wire        wim = bus_dec[64];
  wire        a4f = bus_dec[65];
  wire        a5f = bus_dec[66];
  wire        a69 = bus_dec[67];
  function [4:0] wcx(input [6:0] a);  // 0x60-0x7F -> index into wc
    wcx = a[4:0];
  endfunction
  `define WC(a) wc[wcx(a)]

  // Control pulses from a CTRL or CTRL2 write act on the next clock.
  // Registering them keeps the host bus decode out of the engines' timing
  // paths. CTRL[10] restarts engine 2 too, so one CTRL write restarts all
  // three engines on the same clock; CTRL2 has CTRL's layout for engines
  // 2 (and 3): [0] EN, [4] RESTART, [6] STEP, [8] FLUSH.
  wire       ctrl_w  = `WC(A_CTRL);
  wire       ctrl2_w = `WC(A_CTRL2);
  reg  [2:0] restart, step, flush;
  always @(posedge clk) begin
    if (!rst_n) begin
      restart <= 3'b000;
      step    <= 3'b000;
      flush   <= 3'b000;
    end else begin
      restart <= {(ctrl_w && bus_wdata[10]) || (ctrl2_w && bus_wdata[4]),
                  ctrl_w ? bus_wdata[5:4] : 2'b00};
      step    <= {ctrl2_w && bus_wdata[6], ctrl_w ? bus_wdata[7:6] : 2'b00};
      flush   <= {ctrl2_w && bus_wdata[8], ctrl_w ? bus_wdata[9:8] : 2'b00};
    end
  end

  // ---------------------------------------------------------------------
  // Engines

  wire        eng_blk = bus_addr[6:5] == 2'b10;  // 0x40-0x5F
  // BANK.ENG = 1 addresses engines 2/3 there: engine 2 at 0x40-0x4F (stage
  // 4), engine 3 (0x50-0x5F) does not exist and reads 0
  wire [2:0]  esel = {eng_blk && bank[0] && !bus_addr[4],
                      eng_blk && !bank[0] && bus_addr[4], eng_blk && !bank[0] && !bus_addr[4]};
  wire        ext  = bank[1];

  wire [8:0]  fetch0, fetch1, fetch2, pc0, pc1, pc2;
  wire [15:0] rdata0, rdata1, rdata2;
  wire [15:0] om0, ov0, em0, ev0, om1, ov1, em1, ev1, om2, ov2, em2, ev2, lv0, lv1, lv2;
  wire [7:0]  fs0, fc0, fs1, fc1, fs2, fc2;
  wire [2:0]  txl0, txl1, txl2, rxl0, rxl1, rxl2;
  wire [15:0] rxw0, rxw1, rxw2;

  // ---------------------------------------------------------------------
  // DMA

  // the FIFO ports, unless BANK points the block elsewhere (v5 1b); with
  // BANK.ENG, 0x4F is engine 2's
  wire        hfifo        = bank == 2'b00;
  wire        hfifo2       = bank == 2'b01;
  wire        host_push0   = hfifo && wlo[15];
  wire        host_push1   = hfifo && whi[15];
  wire        host_push2   = hfifo2 && wlo[15];
  wire        host_commit0 = hfifo && bus_rc && a4f;
  wire        host_commit1 = hfifo && bus_rc && a5f;
  wire        host_commit2 = hfifo2 && bus_rc && a4f;
  wire        host_ram_we  = `WC(A_RAM_DATA);
  wire [15:0] dma0, dma1;
  wire [9:0]  dma_addr;
  wire [15:0] dmaa0, dmaa1, dmaa2, dmac0, dmac1, dmac2;
  wire        dreg  = !bank[0];  // v5 1b registers of channels 0/1...
  wire        dreg2 = bank[0];   // ...and, with BANK.ENG, channel 2 (0x72/0x73)
  wire        dma_ram_we, dma_ram_re, dpush0, dpush1, dpush2, dpop0, dpop1, dpop2;
  wire [2:0]  dma_pending;
  wire [1:0]  dma_sel;
  wire [68:0] dma_chs;
  // v5: the packet RAM has one port for both directions. The host takes it
  // for a RAM_DATA write or an SPI read-ahead (bus_pre).
  wire        host_ram_pre = bus_pre && a69;
  wire [15:0] pram_raw;
  reg  [15:0] pram_rdata;  // sole consumer of the macro's DOUT
  always @(posedge clk) pram_rdata <= pram_raw;

  // SPI can pause between pre-read and load while DMA/MAC use the port.
  // Present the new response immediately, then hold it until the next one.
  reg host_pre_q, host_return;
  reg [15:0] host_hold;
  always @(posedge clk) begin
    host_pre_q <= rst_n && host_ram_pre && !host_ram_we;
    host_return <= rst_n && host_pre_q;
    if (host_return) host_hold <= pram_rdata;
  end
  wire [15:0] host_rdata = host_return ? pram_rdata : host_hold;
  wire [15:0] dma_rdata    = pram_rdata;

  pe_dma #(.N(3)) u_dma (
      .clk         (clk),
      .rst_n       (rst_n),
      .tx_level    ({txl2, txl1, txl0}),
      .rx_level    ({rxl2, rxl1, rxl0}),
      .host_push   ({host_push2, host_push1, host_push0}),
      .host_commit ({host_commit2, host_commit1, host_commit0}),
      .host_ram_we (host_ram_we),
      .host_ram_pre(host_ram_pre),
      .reg_we      ({`WC(A_DMA1), `WC(A_DMA0)}),
      .addr_we     ({dreg2 && `WC(A_DMA0_ADDR), dreg && `WC(A_DMA1_ADDR),
                     dreg && `WC(A_DMA0_ADDR)}),
      .count_we    ({dreg2 && `WC(A_DMA0_COUNT), dreg && `WC(A_DMA1_COUNT),
                     dreg && `WC(A_DMA0_COUNT)}),
      .wdata       (bus_wdata),
      .dma0        (dma0),
      .dma1        (dma1),
      .dma_addr    ({dmaa2, dmaa1, dmaa0}),
      .dma_count   ({dmac2, dmac1, dmac0}),
      .chs         (dma_chs),
      .ram_addr    (dma_addr),
      .ram_we      (dma_ram_we),
      .ram_re      (dma_ram_re),
      .sel         (dma_sel),
      .pending     (dma_pending),
      .push        ({dpush2, dpush1, dpush0}),
      .pop         ({dpop2, dpop1, dpop0})
  );

  // ---------------------------------------------------------------------
  // v5 stage 3: the shared MAC (pe_mac), owned by one engine at a time
  // (MAC_CTRL.OWNER, static). The owner's mput/mget reach it; every other
  // engine's complete at once and do nothing (mget reads 0), so no engine's
  // timing depends on another's use of the MAC.
  wire        cwe0, cwe1, cwe2;
  wire [3:0]  cidx0, cidx1, cidx2;
  wire [15:0] cwd0, cwd1, cwd2;
  wire [1:0]  mac_owner;
  wire        mac_en, mac_busy;
  wire [15:0] mac_q;
  wire [39:0] mac_acc;
  wire        mac_req, mac_we, mac_gnt;
  wire [9:0]  mac_addr;
  wire [15:0] mac_wd;
  // v5 stage 4: three engines can own it (OWNER 3 owns nothing until a
  // fourth engine exists, HOOK:S6)
  wire [2:0]  own = {mac_en && mac_owner == 2'd2, mac_en && mac_owner == 2'd1,
                     mac_en && mac_owner == 2'd0};
  wire [2:0]  crdy = ~(own & {3{mac_busy}});
  wire [15:0] cq0 = own[0] ? mac_q : 16'h0000;
  wire [15:0] cq1 = own[1] ? mac_q : 16'h0000;
  wire [15:0] cq2 = own[2] ? mac_q : 16'h0000;
  // the owner's command (one-hot select: at most one engine owns it)
  wire [3:0]  cidx = own[2] ? cidx2 : own[1] ? cidx1 : cidx0;

  pe_mac u_mac (
      .clk       (clk),
      .rst_n     (rst_n),
      .ctrl_we   (`WC(A_MAC_CTRL)),
      .ctrl_wdata(bus_wdata),
      .owner     (mac_owner),
      .en        (mac_en),
      .busy      (mac_busy),
      .cmd_we    ((own[0] && cwe0) || (own[1] && cwe1) || (own[2] && cwe2)),
      .cmd_idx   (cidx),
      .cmd_data  (own[2] ? cwd2 : own[1] ? cwd1 : cwd0),
      .q_idx     (cidx),
      .q         (mac_q),
      .acc_o     (mac_acc),
      .ram_req   (mac_req),
      .ram_we    (mac_we),
      .ram_addr  (mac_addr),
      .ram_wdata (mac_wd),
      .ram_gnt   (mac_gnt),
      .ram_rdata (pram_rdata)
  );

  // v5 S5: one pe_line per engine (receive decoding). With LINECFG.EN its
  // outputs replace the engine's view of pins 12-14 (the host SPI pins,
  // useless to engines). Its registers are the block's offsets 0-3 with
  // BANK.EXT (with BANK.ENG as well: engine 2's).
  wire        lsel  = ext && bus_addr[3:2] == 2'b00;
  // v5-speed: each block's write strobes by offset, BANK applied: an
  // engine's own registers (BANK.EXT clear), its extension registers and
  // its line decoder (BANK.EXT set)
  wire [15:0] hw0  = (bank == 2'b00) ? wlo : 16'h0000;
  wire [15:0] hw1  = (bank == 2'b00) ? whi : 16'h0000;
  wire [15:0] hw2  = (bank == 2'b01) ? wlo : 16'h0000;
  wire [15:0] xw0  = (bank == 2'b10) ? wlo : 16'h0000;
  wire [15:0] xw1  = (bank == 2'b10) ? whi : 16'h0000;
  wire [15:0] xw2  = (bank == 2'b11) ? wlo : 16'h0000;
  // the FIFO port is addressed (reads: with bus_re / bus_rc)
  wire [2:0]  fsel = {bank == 2'b01 && a4f, bank == 2'b00 && a5f, bank == 2'b00 && a4f};
  assign fifo_port = |fsel;
  wire [15:0] lrd0, lrd1, lrd2;
  wire        len0, len1, len2;
  wire [2:0]  lrx0, lrx1, lrx2;
  pe_line u_l0 (.clk(clk), .rst_n(rst_n), .wr(xw0[3:0]),
                .off(bus_addr[1:0]), .wdata(bus_wdata), .rdata(lrd0), .pin_in(pin_in),
                .en(len0), .rx(lrx0));
  pe_line u_l1 (.clk(clk), .rst_n(rst_n), .wr(xw1[3:0]),
                .off(bus_addr[1:0]), .wdata(bus_wdata), .rdata(lrd1), .pin_in(pin_in),
                .en(len1), .rx(lrx1));
  pe_line u_l2 (.clk(clk), .rst_n(rst_n), .wr(xw2[3:0]),
                .off(bus_addr[1:0]), .wdata(bus_wdata), .rdata(lrd2), .pin_in(pin_in),
                .en(len2), .rx(lrx2));
  wire [15:0] pin_e0 = len0 ? {pin_in[15], lrx0, pin_in[11:0]} : pin_in;
  wire [15:0] pin_e1 = len1 ? {pin_in[15], lrx1, pin_in[11:0]} : pin_in;
  wire [15:0] pin_e2 = len2 ? {pin_in[15], lrx2, pin_in[11:0]} : pin_in;
`ifdef FORMAL
  // v5 pipe: each engine's instruction register, for the fetch check below
  wire [15:0] f_iq0, f_iq2;
  wire        f_iv0, f_iv2;
  wire [8:0]  f_pcfa0, f_pcfa2, f_ta0, f_ta2;
  wire [15:0] f_tiq0, f_tiq2;
  wire        f_tv0, f_tv2, f_bv0, f_bv2;
  wire [8:0]  f_ba0, f_ba2;
  wire [15:0] f_biq0, f_biq2;
`endif
  pe_engine u_e0 (
      .clk       (clk),
      .rst_n     (rst_n),
      .en        (ctrl[0]),
      .restart   (restart[0]),
      .step      (step[0]),
      .flush     (flush[0]),
      .freeze    (freeze[0]),
      .ext       (ext),
      .sel       (esel[0]),
      .we        (bus_we),
      .re        (bus_re),
      .rc        (bus_rc),
      .off       (bus_addr[3:0]),
      .hw        (hw0),
      .hwx       ({xw0[8], xw0[7]}),
      .hfsel     (fsel[0]),
      .wdata     (bus_wdata),
      .rdata     (rdata0),
      .fetch_addr(fetch0),
      .pc_out    (pc0),
      .instr     (instr0),
      .pin_in    (pin_e0),
      .flags     (flags),
      .out_mask  (om0),
      .out_val   (ov0),
      .late_val  (lv0),
      .oe_mask   (em0),
      .oe_val    (ev0),
      .flag_set  (fs0),
      .flag_clr  (fc0),
      .dma_pending(dma_pending[0]),
      .dma_push  (dpush0),
      .dma_wdata (dma_rdata),
      .dma_pop   (dpop0),
      .tx_level  (txl0),
      .rx_level  (rxl0),
      .rx_word   (rxw0),
      .cop_we    (cwe0),
      .cop_idx   (cidx0),
      .cop_wdata (cwd0),
      .cop_ready (crdy[0]),
      .cop_q     (cq0)
`ifdef FORMAL
      , .f_iq(f_iq0), .f_iv(f_iv0), .f_pcfa(f_pcfa0),
        .f_trap_iq(f_tiq0), .f_trap_addr(f_ta0), .f_trap_valid(f_tv0),
        .f_bottom_iq(f_biq0), .f_bottom_addr(f_ba0), .f_bottom_valid(f_bv0)
`endif
  );

  pe_engine u_e1 (
      .clk       (clk),
      .rst_n     (rst_n),
      .en        (ctrl[1]),
      .restart   (restart[1]),
      .step      (step[1]),
      .flush     (flush[1]),
      .freeze    (freeze[1]),
      .ext       (ext),
      .sel       (esel[1]),
      .we        (bus_we),
      .re        (bus_re),
      .rc        (bus_rc),
      .off       (bus_addr[3:0]),
      .hw        (hw1),
      .hwx       ({xw1[8], xw1[7]}),
      .hfsel     (fsel[1]),
      .wdata     (bus_wdata),
      .rdata     (rdata1),
      .fetch_addr(fetch1),
      .pc_out    (pc1),
      .instr     (instr1),
      .pin_in    (pin_e1),
      .flags     (flags),
      .out_mask  (om1),
      .out_val   (ov1),
      .late_val  (lv1),
      .oe_mask   (em1),
      .oe_val    (ev1),
      .flag_set  (fs1),
      .flag_clr  (fc1),
      .dma_pending(dma_pending[1]),
      .dma_push  (dpush1),
      .dma_wdata (dma_rdata),
      .dma_pop   (dpop1),
      .tx_level  (txl1),
      .rx_level  (rxl1),
      .rx_word   (rxw1),
      .cop_we    (cwe1),
      .cop_idx   (cidx1),
      .cop_wdata (cwd1),
      .cop_ready (crdy[1]),
      .cop_q     (cq1)
  );

  pe_engine u_e2 (
      .clk       (clk),
      .rst_n     (rst_n),
      .en        (ctrl2),
      .restart   (restart[2]),
      .step      (step[2]),
      .flush     (flush[2]),
      .freeze    (freeze[2]),
      .ext       (ext),
      .sel       (esel[2]),
      .we        (bus_we),
      .re        (bus_re),
      .rc        (bus_rc),
      .off       (bus_addr[3:0]),
      .hw        (hw2),
      .hwx       ({xw2[8], xw2[7]}),
      .hfsel     (fsel[2]),
      .wdata     (bus_wdata),
      .rdata     (rdata2),
      .fetch_addr(fetch2),
      .pc_out    (pc2),
      .instr     (instr2),
      .pin_in    (pin_e2),
      .flags     (flags),
      .out_mask  (om2),
      .out_val   (ov2),
      .late_val  (lv2),
      .oe_mask   (em2),
      .oe_val    (ev2),
      .flag_set  (fs2),
      .flag_clr  (fc2),
      .dma_pending(dma_pending[2]),
      .dma_push  (dpush2),
      .dma_wdata (dma_rdata),
      .dma_pop   (dpop2),
      .tx_level  (txl2),
      .rx_level  (rxl2),
      .rx_word   (rxw2),
      .cop_we    (cwe2),
      .cop_idx   (cidx2),
      .cop_wdata (cwd2),
      .cop_ready (crdy[2]),
      .cop_q     (cq2)
`ifdef FORMAL
      , .f_iq(f_iq2), .f_iv(f_iv2), .f_pcfa(f_pcfa2),
        .f_trap_iq(f_tiq2), .f_trap_addr(f_ta2), .f_trap_valid(f_tv2),
        .f_bottom_iq(f_biq2), .f_bottom_addr(f_ba2), .f_bottom_valid(f_bv2)
`endif
  );

  // ---------------------------------------------------------------------
  // Shared state: engine 0, then engine 1, then engine 2, then the host:
  // the later writer wins.
  //
  // Built as a tree, not a chain (stage 4): the engines' writes arrive late
  // in the clock (instruction memory -> execute), the current register
  // value early. Two engines' writes combine into one (the later one wins
  // where both write), the pairs combine the same way, and only the result
  // meets the register: engine 2's write passes two multiplexer levels,
  // engines 0/1 three (a fourth engine pairs with engine 2 and changes
  // nothing). Combining is associative, so this is exactly the chain
  // "engine 0, then 1, then 2".
  function [15:0] merge(input [15:0] cur, input [15:0] mask, input [15:0] val);
    begin
      merge = (cur & ~mask) | (val & mask);
    end
  endfunction
  function [7:0] flag_merge(input [7:0] cur, input [7:0] clr, input [7:0] set);
    begin
      flag_merge = (cur & ~clr) | set;
    end
  endfunction
  // engines 0 and 1 combined, then with engine 2: masks OR, values merge
  wire [15:0] om01 = om0 | om1,  ov01 = merge(ov0, om1, ov1),  lv01 = merge(lv0, om1, lv1);
  wire [15:0] em01 = em0 | em1,  ev01 = merge(ev0, em1, ev1);
  wire [15:0] om_a = om01 | om2, ov_a = merge(ov01, om2, ov2), lv_a = merge(lv01, om2, lv2);
  wire [15:0] em_a = em01 | em2, ev_a = merge(ev01, em2, ev2);
  // flags: clear then set per engine; combined, a later clear removes an
  // earlier set
  wire [7:0]  fc01 = fc0 | fc1,  fs01 = (fs0 & ~fc1) | fs1;
  wire [7:0]  fc_a = fc01 | fc2, fs_a = (fs01 & ~fc2) | fs2;
  wire [15:0] out_e = merge(pin_out, om_a, ov_a);
  wire [15:0] oe_e  = merge(pin_oe, em_a, ev_a);
  wire [15:0] lt_e  = merge(pin_late, om_a, lv_a);
  wire [7:0]  fl_e  = flag_merge(flags, fc_a, fs_a);

  // Host writes to PIN_OUT (all pins, late flags cleared), PIN_SET / PIN_CLR
  // (the written ones, their late flags cleared), PIN_OE, FLAGS, FLAG_SET,
  // FLAG_CLR. At most one strobe is set in a clock.
  wire        w_pin_out = `WC(A_PIN_OUT), w_pin_set = `WC(A_PIN_SET), w_pin_clr = `WC(A_PIN_CLR);
  wire        w_pin_oe  = `WC(A_PIN_OE);
  wire        w_flags = `WC(A_FLAGS), w_flag_set = `WC(A_FLAG_SET), w_flag_clr = `WC(A_FLAG_CLR);
  wire [15:0] pout_keep  = ~(({16{w_pin_out}}) | ({16{w_pin_clr}} & bus_wdata));
  wire [15:0] pout_set   = {16{w_pin_out || w_pin_set}} & bus_wdata;
  wire [15:0] plate_keep = ~(({16{w_pin_out}}) | ({16{w_pin_set || w_pin_clr}} & bus_wdata));
  wire [7:0]  flag_keep  = ~(({8{w_flags}}) | ({8{w_flag_clr}} & bus_wdata[7:0]));
  wire [7:0]  flag_setm  = {8{w_flags || w_flag_set}} & bus_wdata[7:0];

  wire [15:0] next_out = (out_e & pout_keep) | pout_set;
  wire [15:0] next_late = lt_e & plate_keep;
  wire [15:0] next_oe = w_pin_oe ? bus_wdata : oe_e;
  wire [7:0] releasing = pin_oe[7:0] & ~({8{rst_n}} & next_oe[7:0]);
  always @(posedge clk) begin
    // Seed both phases to zero across reset even at unknown power-up.
    // A driven pin already has valid phases. Keep both rising-edge
    // controls unchanged on its release, including the first reset edge.
    gpio_valid <= {8{rst_n}} | pin_oe[7:0];
    gpio_rise <= (gpio_rise & (releasing | ({8{rst_n && !reset_fall}} & next_late[7:0])))
               | ((next_out[7:0] ^ gpio_fall) & {8{rst_n}} & ~releasing & ~next_late[7:0]);
  end

  always @(posedge clk) begin
    if (!rst_n) begin
      ctrl    <= 3'b000;
      ctrl2   <= 1'b0;
      imem_sel <= 3'b011;
      imem_page <= 3'd0;
      flags   <= 8'h00;
      // Strap (v4): ui_in[7] high during reset starts the dedicated
      // outputs uo_out[6:0] (pins 8-14) high, the idle level of most
      // buses (UART, CAN TXD, chip selects). Low keeps them at 0.
      pin_out <= {1'b0, {7{pins_ext[15]}}, 8'h00};
      pin_oe  <= 16'h0000;
      pin_late <= 16'h0000;
      pad_if_low  <= {1'b0, {7{pins_ext[15]}}};
      pad_if_high <= {1'b0, {7{pins_ext[15]}}};
      sync1   <= 16'h0000;
      sync2   <= 16'h0000;
      ram_addr <= 10'd0;
      bank    <= 2'b00;
    end else begin
      sync1   <= pins_ext;
      sync2   <= sync1;
      // v5-speed: host writes to the pins and flags enter last, as a keep
      // mask and a set mask made from the strobes and the write data alone,
      // so the engines' late result passes one AND-OR, not the decode
      pin_out <= next_out;
      pin_late <= next_late;
      pin_oe  <= next_oe;
      // Parallel to the architectural registers. A host value write is
      // always early, so it replaces both controls with the written bit.
      pad_if_low  <= ((out_e[15:8] & ~lt_e[15:8]) & plate_keep[15:8]) | pout_set[15:8];
      pad_if_high <= ((out_e[15:8] |  lt_e[15:8]) & plate_keep[15:8]) | pout_set[15:8];
      flags   <= (fl_e & flag_keep) | flag_setm;
      if (`WC(A_CTRL))      ctrl <= bus_wdata[2:0];
      if (`WC(A_CTRL2))     ctrl2 <= bus_wdata[0];
      if (`WC(A_IMEM_SEL))  imem_sel <= bus_wdata[2:0];
      if (`WC(A_IMEM_PAGE)) imem_page <= bus_wdata[2:0];
      if (`WC(A_RAM_ADDR))  ram_addr <= bus_wdata[9:0];
      if (`WC(A_RAM_DATA) || (bus_rc && a69)) ram_addr <= ram_addr + 10'd1;
      if (`WC(A_BANK))      bank <= bus_wdata[1:0];
    end
  end

  // Memories (v5): single-port synchronous SRAMs (pe_sram), one access per
  // clock, read data a clock after the address.
  //
  // Instruction memory normally reads ahead of a registered executor.
  // A host write takes the only port. On the following frozen edge the
  // engine starts reloading its two target words and current instruction.
  wire       imem_we = rst_n && wim;
  wire       iwe0    = imem_we && imem_sel[0];
  wire       iwe1    = imem_we && imem_sel[1];
  wire       iwe2    = imem_we && imem_sel[2];
  wire [8:0] iwa     = {imem_page, bus_addr[5:0]};
  reg  [2:0] freeze;
  always @(posedge clk) freeze <= {iwe2, iwe1, iwe0};

`ifdef FORMAL
  wire [8:0]  f_ia0, f_ia2;
  wire [15:0] f_iw0, f_iw2;
`endif
  pe_sram #(.AW(9)) u_imem0 (
      .clk(clk), .we(iwe0), .re(1'b1), .addr(iwe0 ? iwa : fetch0),
      .wdata(bus_wdata), .rdata(instr0)
`ifdef FORMAL
      , .f_addr_o(f_ia0), .f_word_o(f_iw0)
`endif
  );
  pe_sram #(.AW(9)) u_imem1 (
      .clk(clk), .we(iwe1), .re(1'b1), .addr(iwe1 ? iwa : fetch1),
      .wdata(bus_wdata), .rdata(instr1));
  pe_sram #(.AW(9)) u_imem2 (
      .clk(clk), .we(iwe2), .re(1'b1), .addr(iwe2 ? iwa : fetch2),
      .wdata(bus_wdata), .rdata(instr2)
`ifdef FORMAL
      , .f_addr_o(f_ia2), .f_word_o(f_iw2)
`endif
  );

  // Packet RAM: one port, one user per clock, in this priority order:
  //   1. host RAM_DATA write    2. host RAM_DATA pre-read
  //   3. DMA channel 0, then 1, then 2 (pe_dma; it stands aside for 1 and 2)
  //   4. the MAC (pe_mac), last: it has the port only when nobody above
  //      wants it, and nobody above depends on it (pe_dma has no MAC input)
  assign mac_gnt = mac_req && !host_ram_we && !host_ram_pre && !dma_ram_we && !dma_ram_re;
  reg         pram_we, pram_re;
  reg  [9:0]  pram_a;
  reg  [15:0] pram_wd;
  always @(*) begin
    pram_we = 1'b0;
    pram_re = 1'b0;
    pram_a  = dma_addr;
    pram_wd = dma_sel == 2'd0 ? rxw0 : dma_sel == 2'd1 ? rxw1 : rxw2;
    if (host_ram_we) begin
      pram_we = rst_n;
      pram_a  = ram_addr;
      pram_wd = bus_wdata;
    end else if (host_ram_pre) begin
      pram_re = 1'b1;
      pram_a  = ram_addr;
    end else if (dma_ram_we || dma_ram_re) begin
      pram_we = dma_ram_we && rst_n;
      pram_re = dma_ram_re;
    end else if (mac_req) begin
      pram_we = mac_we && rst_n;
      pram_re = !mac_we;
      pram_a  = mac_addr;
      pram_wd = mac_wd;
    end
  end
  pe_sram #(.AW(10)) u_pram (
      .clk(clk), .we(pram_we), .re(pram_re), .addr(pram_a),
      .wdata(pram_wd), .rdata(pram_raw));

`ifdef FORMAL
  // Each SRAM response matches its registered address. A valid executor
  // word and both valid cached target words match the current memory,
  // including when the host rewrites the tracked word.
  // The SRAM's abstract model tracks one arbitrary word f_ia0 exactly; f_fa0
  // is a ghost copy of its address register. Engine 2 (stage 4) is checked
  // the same way; engine 1 is wired exactly like them.
  reg        f_past_valid = 1'b0;
  wire [`HD_W-1:0] f_dec;
  pe_hostdec #(.REG(0)) f_hostdec (.clk(clk), .we(bus_we), .addr(bus_addr), .dec(f_dec));
  reg  [8:0] f_fa0, f_fa2;
  reg  [8:0] f_fetch0, f_fetch2;
  reg  [2:0] f_wr;
  always @(posedge clk) begin
    f_past_valid <= 1'b1;
    f_fa0 <= iwe0 ? iwa : fetch0;
    f_fa2 <= iwe2 ? iwa : fetch2;
    f_fetch0 <= fetch0;
    f_fetch2 <= fetch2;
    f_wr <= {iwe2, iwe1, iwe0};
  end
  // A response crosses one register boundary after the macro. The SPI
  // holder may be refreshed only by a tagged host response.
  always @(posedge clk) if (f_past_valid) begin
    assert (pram_rdata == $past(pram_raw));
    assert (host_pre_q == $past(rst_n && host_ram_pre && !host_ram_we));
    assert (host_return == $past(rst_n && host_pre_q));
    if ($past(host_return)) assert (host_hold == $past(pram_rdata));
    else assert (host_hold == $past(host_hold));
  end
  always @(*) begin
    if (!f_past_valid) assume (!rst_n);
    if (f_past_valid) begin
      assert (pad_if_low == (pin_out[15:8] & ~pin_late[15:8]));
      assert (pad_if_high == (pin_out[15:8] | pin_late[15:8]));
      assert (pin_pad[15:8] == ((pin_late[15:8] & pin_neg[15:8]) | (~pin_late[15:8] & pin_out[15:8])));
    end
    // v5-speed: the decoded bus is the decode of this clock's bus
    assume (bus_dec == f_dec);
    // one bus operation per clock, as pe_spi issues them
    assume ({1'b0, bus_we} + bus_re + bus_rc + bus_pre <= 2'd1);
    if (f_past_valid && rst_n && !f_wr[0]) begin
      assert (f_fa0 == f_fetch0);
      if (f_fa0 == f_ia0) assert (instr0 == f_iw0);
    end
    if (f_past_valid && rst_n && !f_wr[2]) begin
      assert (f_fa2 == f_fetch2);
      if (f_fa2 == f_ia2) assert (instr2 == f_iw2);
    end
    // v5 pipe: the instruction an engine evaluates (its instruction register,
    // full and not frozen) is the word at ORIGIN + PC as the memory holds it
    // now, even if the host rewrote that word after it was prefetched
    if (f_past_valid && rst_n && f_iv0 && !freeze[0] && f_pcfa0 == f_ia0) assert (f_iq0 == f_iw0);
    if (f_past_valid && rst_n && f_tv0 && f_ta0 == f_ia0) assert (f_tiq0 == f_iw0);
    if (f_past_valid && rst_n && f_bv0 && f_ba0 == f_ia0) assert (f_biq0 == f_iw0);
    if (f_past_valid && rst_n && f_iv2 && !freeze[2] && f_pcfa2 == f_ia2) assert (f_iq2 == f_iw2);
    if (f_past_valid && rst_n && f_tv2 && f_ta2 == f_ia2) assert (f_tiq2 == f_iw2);
    if (f_past_valid && rst_n && f_bv2 && f_ba2 == f_ia2) assert (f_biq2 == f_iw2);
    // a written memory freezes its engine the next clock, and that clock has
    // no RESTART or STEP pulse (pe_engine assumes this, and proves that a
    // frozen enabled engine does not tick)
    if (f_past_valid) begin
      assert (freeze == f_wr);
      if (freeze[0]) assert (!restart[0] && !step[0]);
      if (freeze[1]) assert (!restart[1] && !step[1]);
      if (freeze[2]) assert (!restart[2] && !step[2]);
    end
    // the packet RAM: one access per clock, the host first
    assert (!(pram_we && dma_ram_re) && !((host_ram_we || host_ram_pre) && (dma_ram_we || dma_ram_re)));
    // Reset suppresses writes. The SRAM still samples the granted read.
    if (!rst_n)
      assert (!pram_we && pram_re == ((!host_ram_we && host_ram_pre) || dma_ram_re || (mac_gnt && !mac_we)));
    // v5 stage 3: the MAC has the port exactly when it asks and nobody above
    // it does; then the port does exactly the MAC's access
    assert (mac_gnt == (mac_req && !host_ram_we && !host_ram_pre && !dma_ram_we && !dma_ram_re));
    if (mac_gnt) assert (pram_a == mac_addr && pram_we == (mac_we && rst_n) && pram_re == !mac_we);
    // only the owner's commands reach it, and an engine waits only on the
    // MAC it owns
    if (!own[0]) assert (crdy[0] && cq0 == 16'h0);
    if (!own[1]) assert (crdy[1] && cq1 == 16'h0);
    if (!own[2]) assert (crdy[2] && cq2 == 16'h0);
  end
`endif

  // ---------------------------------------------------------------------
  // Host reads

  always @(*) begin
    if (!bus_addr[6]) begin
      bus_rdata = 16'h0000;  // instruction memory is write-only
    end else if (eng_blk) begin
      // with BANK.ENG: engine 2, and 0 for the absent engine 3; with
      // BANK.EXT, offsets 0-3 are the engine's pe_line (v5 S5)
      bus_rdata = bank[0] ? (bus_addr[4] ? 16'h0000 : lsel ? lrd2 : rdata2) :
                  lsel ? (bus_addr[4] ? lrd1 : lrd0) :
                  bus_addr[4] ? rdata1 : rdata0;
    end else begin
      case (bus_addr)
        A_CTRL:    bus_rdata = {13'd0, ctrl};
        A_FLAGS:   bus_rdata = {8'd0, flags};
        A_PIN_IN:  bus_rdata = pin_in;
        A_PIN_OUT: bus_rdata = pin_out;
        A_PIN_OE:  bus_rdata = pin_oe;
        A_ID:      bus_rdata = CHIP_ID;
        A_RAM_ADDR: bus_rdata = {6'd0, ram_addr};
        A_RAM_DATA: bus_rdata = host_rdata;
        A_DMA0:    bus_rdata = dma0;
        A_DMA1:    bus_rdata = dma1;
        A_VERSION: bus_rdata = VERSION;
        A_PIN_LATE: bus_rdata = pin_late;
        A_IMEM_SEL: bus_rdata = {13'd0, imem_sel};
        A_IMEM_PAGE: bus_rdata = {13'd0, imem_page};
        // v5 1b; with BANK.ENG these are engines 2/3 (3 absent: 0)
        A_DMA0_ADDR:  bus_rdata = bank[0] ? dmaa2 : dmaa0;
        A_DMA0_COUNT: bus_rdata = bank[0] ? dmac2 : dmac0;
        A_DMA1_ADDR:  bus_rdata = bank[0] ? 16'h0000 : dmaa1;
        A_DMA1_COUNT: bus_rdata = bank[0] ? 16'h0000 : dmac1;
        A_PC0:      bus_rdata = {7'd0, bank[0] ? pc2 : pc0};
        A_PC1:      bus_rdata = bank[0] ? 16'h0000 : {7'd0, pc1};
        A_BANK:     bus_rdata = {14'd0, bank};
        A_FEATURES: bus_rdata = FEATURES;
        A_CTRL2:    bus_rdata = {15'd0, ctrl2};
        A_MAC_CTRL: bus_rdata = {mac_busy, 12'd0, mac_en, mac_owner};
        A_MAC_ACC0: bus_rdata = mac_acc[15:0];
        A_MAC_ACC1: bus_rdata = mac_acc[31:16];
        default:   bus_rdata = 16'h0000;
      endcase
    end
  end

`undef WC
endmodule

// v5-speed: the host bus write decode. dec = {a69, a5f, a4f, wim, whi[15:0],
// wlo[15:0], wc[31:0]}: wc[k] = a write to 0x60 + k, wlo[k] / whi[k] = to
// 0x40 + k / 0x50 + k, wim = to the instruction memory window (0x00-0x3F);
// a4f, a5f, a69 = the address is 0x4F, 0x5F, 0x69. REG = 0: of we and addr
// as they are. REG = 1 (the chip, src/project.v): we and addr are the values
// the SPI slave's bus_we and bus_addr registers load next (bus_we_d,
// bus_addr_d), registered here, so dec always equals the REG = 0 decode of
// bus_we and bus_addr and every strobe comes straight from a flip-flop
// (formal/hostdec.v proves this). Before v5-speed every block compared
// bus_addr itself: 377 of the 605 paths that failed at the slow corner
// started at bus_addr (docs/v5-layout-notes.md).
module pe_hostdec #(parameter REG = 1) (
    input  wire                clk,
    input  wire                we,
    input  wire [6:0]          addr,
    output wire [`HD_W-1:0]    dec
);
  wire [`HD_W-1:0] d;
  genvar k;
  generate
    for (k = 0; k < 32; k = k + 1) begin : g_wc
      assign d[k] = we && addr == (7'h60 + k);
    end
    for (k = 0; k < 16; k = k + 1) begin : g_wb
      assign d[32 + k] = we && addr == (7'h40 + k);
      assign d[48 + k] = we && addr == (7'h50 + k);
    end
  endgenerate
  assign d[64] = we && !addr[6];
  assign d[65] = addr == 7'h4F;
  assign d[66] = addr == 7'h5F;
  assign d[67] = addr == 7'h69;
  generate
    if (REG) begin : g_reg
      reg [`HD_W-1:0] q;
      always @(posedge clk) q <= d;
      assign dec = q;
    end else begin : g_comb
      assign dec = d;
    end
  endgenerate
endmodule
