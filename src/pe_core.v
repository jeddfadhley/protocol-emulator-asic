/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// PEMU core: two engines, each with its own instruction memory, pin
// registers, event flags, the packet RAM with its DMA channels and the host
// register bus. v5: the memories are SRAM macros (pe_sram): 512 words per
// engine (page 0, the first 64, is the v4 memory) and a 1,024-word packet
// RAM (the first 128 words are the v4 RAM).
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
    // (rc) or pre-read (pre: the clock before a load) per clock
    input  wire        bus_we,
    input  wire        bus_re,
    input  wire        bus_pre,
    input  wire        bus_rc,
    input  wire [6:0]  bus_addr,
    input  wire [15:0] bus_wdata,
    output reg  [15:0] bus_rdata
);

  localparam A_CTRL = 7'h60, A_FLAGS = 7'h61, A_PIN_IN = 7'h62, A_PIN_OUT = 7'h63,
             A_PIN_OE = 7'h64, A_ID = 7'h65, A_PIN_SET = 7'h66, A_PIN_CLR = 7'h67,
             A_RAM_ADDR = 7'h68, A_RAM_DATA = 7'h69, A_DMA0 = 7'h6A, A_DMA1 = 7'h6B,
             A_FLAG_SET = 7'h6C, A_FLAG_CLR = 7'h6D, A_VERSION = 7'h6E, A_PIN_LATE = 7'h6F,
             A_IMEM_SEL = 7'h70, A_IMEM_PAGE = 7'h71,
             // v5 1b
             A_DMA0_ADDR = 7'h72, A_DMA0_COUNT = 7'h73, A_DMA1_ADDR = 7'h74, A_DMA1_COUNT = 7'h75,
             A_PC0 = 7'h76, A_PC1 = 7'h77, A_BANK = 7'h78, A_FEATURES = 7'h7D,
             // v5 stage 3
             A_MAC_CTRL = 7'h7A, A_MAC_ACC0 = 7'h7B, A_MAC_ACC1 = 7'h7C;
  localparam [15:0] CHIP_ID = 16'h5045, VERSION = 16'h0005;
  // FEATURES: [0] CRC32, [1] MAC, [2] LINE, [5:3] engines, [7:6] RAM size
  // (0 = 1,024 words). Each stage sets its bit. HOOK:S2 HOOK:S3 HOOK:S4 HOOK:S5
  localparam [15:0] FEATURES = {8'd0, 2'd0, 3'd2, 1'b0, 1'b1, 1'b0};  // S3: MAC

  // One instruction memory per engine, each read only by its engine's fetch.
  // The host writes them through the 0x00-0x3F window (IMEM_SEL picks which)
  // and cannot read them back: a host read port would be a third
  // 64-to-1 multiplexer, and on this process wiring is the scarce resource.
  // The memories themselves are at the end of this module.
  wire [15:0] instr0, instr1;  // each engine's fetched instruction
  reg [9:0]  ram_addr;     // host port address (v5 1b: 10 bits)
  reg [1:0]  bank;         // v5 1b BANK: [0] ENG (engines 2/3), [1] EXT (extension registers)
  reg [2:0]  ctrl;  // [1:0] engine enables, [2] loopback
  reg [1:0]  imem_sel;  // which memories a host write reaches: [0] engine 0, [1] engine 1
  reg [2:0]  imem_page; // v5: which 64-word page of them the 0x00-0x3F window writes
  reg [7:0]  flags;
  reg [15:0] sync1, sync2;
  reg [15:0] pin_late;  // pins whose last write was "late"
  reg [15:0] pin_neg;   // PIN_OUT captured on the falling clock edge

  // Half-clock pin timing: a pin written late shows its new value from the
  // falling edge after the write. The switch between pin_out and pin_neg
  // happens when both hold the same value, so it never glitches.
  always @(negedge clk) pin_neg <= pin_out;
  assign pin_pad = (pin_late & pin_neg) | (~pin_late & pin_out);

  wire loopback = ctrl[2];

  // What the engines see on their inputs
  wire [7:0]  lb_low = (pin_out[7:0] & pin_oe[7:0]) | ~pin_oe[7:0];
  wire [15:0] pin_in = loopback ? {pin_out[15:8], lb_low} : sync2;

  // Control pulses from a CTRL write act on the next clock. Registering
  // them keeps the host bus decode out of the engines' timing paths.
  wire       ctrl_w  = bus_we && bus_addr == A_CTRL;
  reg  [1:0] restart, step, flush;
  always @(posedge clk) begin
    if (!rst_n) begin
      restart <= 2'b00;
      step    <= 2'b00;
      flush   <= 2'b00;
    end else begin
      restart <= ctrl_w ? bus_wdata[5:4] : 2'b00;
      step    <= ctrl_w ? bus_wdata[7:6] : 2'b00;
      flush   <= ctrl_w ? bus_wdata[9:8] : 2'b00;
    end
  end

  // ---------------------------------------------------------------------
  // Engines

  wire        eng_blk = bus_addr[6:5] == 2'b10;  // 0x40-0x5F
  // BANK.ENG = 1 addresses engines 2/3 there (HOOK:S4); none exist yet
  wire [1:0]  esel = {eng_blk && !bank[0] && bus_addr[4], eng_blk && !bank[0] && !bus_addr[4]};
  wire        ext  = bank[1];

  wire [8:0]  fetch0, fetch1, pc0, pc1;
  wire [15:0] rdata0, rdata1;
  wire [15:0] om0, ov0, em0, ev0, om1, ov1, em1, ev1, lv0, lv1;
  wire [7:0]  fs0, fc0, fs1, fc1;
  wire [2:0]  txl0, txl1, rxl0, rxl1;
  wire [15:0] rxw0, rxw1;

  // ---------------------------------------------------------------------
  // DMA

  // the FIFO ports, unless BANK points the block elsewhere (v5 1b)
  wire        hfifo        = bank == 2'b00;
  wire        host_push0   = hfifo && bus_we && bus_addr == 7'h4F;
  wire        host_push1   = hfifo && bus_we && bus_addr == 7'h5F;
  wire        host_commit0 = hfifo && bus_rc && bus_addr == 7'h4F;
  wire        host_commit1 = hfifo && bus_rc && bus_addr == 7'h5F;
  wire        host_ram_we  = bus_we && bus_addr == A_RAM_DATA;
  wire [15:0] dma0, dma1;
  wire [9:0]  dma_addr;
  wire [15:0] dmaa0, dmaa1, dmac0, dmac1;
  wire        dreg = bus_we && !bank[0];  // v5 1b registers of channels 0/1 (HOOK:S4: 2/3)
  wire        dma_ram_we, dma_ram_re, dma_sel1, dpush0, dpush1, dpop0, dpop1;
  // v5: the packet RAM has one port for both directions. The host takes it
  // for a RAM_DATA write, and for the read the SPI slave issues the clock
  // before a RAM_DATA read loads (bus_pre); the DMA has it otherwise.
  wire        host_ram_pre = bus_pre && bus_addr == A_RAM_DATA;
  wire [15:0] pram_rdata;
  wire [15:0] dma_rdata    = pram_rdata;

  pe_dma u_dma (
      .clk         (clk),
      .rst_n       (rst_n),
      .tx_level0   (txl0),
      .tx_level1   (txl1),
      .rx_level0   (rxl0),
      .rx_level1   (rxl1),
      .host_push0  (host_push0),
      .host_push1  (host_push1),
      .host_commit0(host_commit0),
      .host_commit1(host_commit1),
      .host_ram_we (host_ram_we),
      .host_ram_pre(host_ram_pre),
      .reg_we0     (bus_we && bus_addr == A_DMA0),
      .reg_we1     (bus_we && bus_addr == A_DMA1),
      .addr_we0    (dreg && bus_addr == A_DMA0_ADDR),
      .addr_we1    (dreg && bus_addr == A_DMA1_ADDR),
      .count_we0   (dreg && bus_addr == A_DMA0_COUNT),
      .count_we1   (dreg && bus_addr == A_DMA1_COUNT),
      .wdata       (bus_wdata),
      .dma0        (dma0),
      .dma1        (dma1),
      .dma_addr0   (dmaa0),
      .dma_addr1   (dmaa1),
      .dma_count0  (dmac0),
      .dma_count1  (dmac1),
      .ram_addr    (dma_addr),
      .ram_we      (dma_ram_we),
      .ram_re      (dma_ram_re),
      .sel1        (dma_sel1),
      .push0       (dpush0),
      .push1       (dpush1),
      .pop0        (dpop0),
      .pop1        (dpop1)
  );

  // ---------------------------------------------------------------------
  // v5 stage 3: the shared MAC (pe_mac), owned by one engine at a time
  // (MAC_CTRL.OWNER, static). The owner's mput/mget reach it; every other
  // engine's complete at once and do nothing (mget reads 0), so no engine's
  // timing depends on another's use of the MAC.
  wire        cwe0, cwe1;
  wire [3:0]  cidx0, cidx1;
  wire [15:0] cwd0, cwd1;
  wire [1:0]  mac_owner;
  wire        mac_en, mac_busy;
  wire [15:0] mac_q;
  wire [39:0] mac_acc;
  wire        mac_req, mac_we, mac_gnt;
  wire [9:0]  mac_addr;
  wire [15:0] mac_wd;
  wire [1:0]  own = {mac_en && mac_owner == 2'd1, mac_en && mac_owner == 2'd0};  // HOOK:S4 owners 2, 3
  wire [1:0]  crdy = ~(own & {2{mac_busy}});
  wire [15:0] cq0 = own[0] ? mac_q : 16'h0000;
  wire [15:0] cq1 = own[1] ? mac_q : 16'h0000;

  pe_mac u_mac (
      .clk       (clk),
      .rst_n     (rst_n),
      .ctrl_we   (bus_we && bus_addr == A_MAC_CTRL),
      .ctrl_wdata(bus_wdata),
      .owner     (mac_owner),
      .en        (mac_en),
      .busy      (mac_busy),
      .cmd_we    ((own[0] && cwe0) || (own[1] && cwe1)),
      .cmd_idx   (own[1] ? cidx1 : cidx0),
      .cmd_data  (own[1] ? cwd1 : cwd0),
      .q_idx     (own[1] ? cidx1 : cidx0),
      .q         (mac_q),
      .acc_o     (mac_acc),
      .ram_req   (mac_req),
      .ram_we    (mac_we),
      .ram_addr  (mac_addr),
      .ram_wdata (mac_wd),
      .ram_gnt   (mac_gnt),
      .ram_rdata (pram_rdata)
  );

  // HOOK:S5 one pe_line per engine (receive decoding), its outputs into the
  // engine's pin view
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
      .wdata     (bus_wdata),
      .rdata     (rdata0),
      .fetch_addr(fetch0),
      .pc_out    (pc0),
      .instr     (instr0),
      .pin_in    (pin_in),
      .flags     (flags),
      .out_mask  (om0),
      .out_val   (ov0),
      .late_val  (lv0),
      .oe_mask   (em0),
      .oe_val    (ev0),
      .flag_set  (fs0),
      .flag_clr  (fc0),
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
      .wdata     (bus_wdata),
      .rdata     (rdata1),
      .fetch_addr(fetch1),
      .pc_out    (pc1),
      .instr     (instr1),
      .pin_in    (pin_in),
      .flags     (flags),
      .out_mask  (om1),
      .out_val   (ov1),
      .late_val  (lv1),
      .oe_mask   (em1),
      .oe_val    (ev1),
      .flag_set  (fs1),
      .flag_clr  (fc1),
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

  // ---------------------------------------------------------------------
  // Shared state: engine 0, then engine 1, then the host

  // Each engine's writes in turn (v5 1b: as functions, so HOOK:S4 adds a
  // step per engine): bits in the mask take the engine's value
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
  wire [15:0] out_e0 = merge(pin_out, om0, ov0);
  wire [15:0] out_e1 = merge(out_e0, om1, ov1);    // HOOK:S4 out_e2, out_e3
  wire [15:0] oe_e0  = merge(pin_oe, em0, ev0);
  wire [15:0] oe_e1  = merge(oe_e0, em1, ev1);
  wire [15:0] lt_e0  = merge(pin_late, om0, lv0);
  wire [15:0] lt_e1  = merge(lt_e0, om1, lv1);
  wire [7:0]  fl_e0  = flag_merge(flags, fc0, fs0);
  wire [7:0]  fl_e1  = flag_merge(fl_e0, fc1, fs1);

  always @(posedge clk) begin
    if (!rst_n) begin
      ctrl    <= 3'b000;
      imem_sel <= 2'b11;
      imem_page <= 3'd0;
      flags   <= 8'h00;
      // Strap (v4): ui_in[7] high during reset starts the dedicated
      // outputs uo_out[6:0] (pins 8-14) high, the idle level of most
      // buses (UART, CAN TXD, chip selects). Low keeps them at 0.
      pin_out <= {1'b0, {7{pins_ext[15]}}, 8'h00};
      pin_oe  <= 16'h0000;
      pin_late <= 16'h0000;
      sync1   <= 16'h0000;
      sync2   <= 16'h0000;
      ram_addr <= 10'd0;
      bank    <= 2'b00;
    end else begin
      sync1   <= pins_ext;
      sync2   <= sync1;
      pin_out <= out_e1;
      pin_late <= lt_e1;
      pin_oe  <= oe_e1;
      flags   <= fl_e1;
      if (bus_we) begin
        case (bus_addr)
          A_CTRL:    ctrl <= bus_wdata[2:0];
          A_IMEM_SEL: imem_sel <= bus_wdata[1:0];
          A_IMEM_PAGE: imem_page <= bus_wdata[2:0];
          A_FLAGS:   flags <= bus_wdata[7:0];
          A_PIN_OUT: begin
            pin_out  <= bus_wdata;
            pin_late <= 16'h0000;
          end
          A_PIN_OE:  pin_oe <= bus_wdata;
          A_PIN_SET: begin
            pin_out  <= out_e1 | bus_wdata;
            pin_late <= lt_e1 & ~bus_wdata;
          end
          A_PIN_CLR: begin
            pin_out  <= out_e1 & ~bus_wdata;
            pin_late <= lt_e1 & ~bus_wdata;
          end
          A_FLAG_SET: flags <= fl_e1 | bus_wdata[7:0];
          A_FLAG_CLR: flags <= fl_e1 & ~bus_wdata[7:0];
          A_RAM_ADDR: ram_addr <= bus_wdata[9:0];
          A_RAM_DATA: ram_addr <= ram_addr + 10'd1;
          A_BANK:     bank <= bus_wdata[1:0];
          default: ;
        endcase
      end
      if (bus_rc && bus_addr == A_RAM_DATA) ram_addr <= ram_addr + 10'd1;
    end
  end

  // Memories (v5): single-port synchronous SRAMs (pe_sram), one access per
  // clock, read data a clock after the address.
  //
  // Instruction memories: each engine presents the address of its next
  // instruction (fetch0/1) every clock, so the SRAM's address register takes
  // the place of v4's fetch register and the engines run clock for clock as
  // in v4. A host write takes the port for one clock instead: the word fetched
  // for the next clock is then missing, so an enabled engine whose memory was
  // written stands still for that clock (freeze; no tick, divider held).
  // Loading a disabled engine, as host software does, costs nothing.
  wire       imem_we = rst_n && bus_we && !bus_addr[6];
  wire       iwe0    = imem_we && imem_sel[0];
  wire       iwe1    = imem_we && imem_sel[1];
  wire [8:0] iwa     = {imem_page, bus_addr[5:0]};
  reg  [1:0] freeze;
  always @(posedge clk) freeze <= {iwe1, iwe0};

`ifdef FORMAL
  wire [8:0]  f_ia0;
  wire [15:0] f_iw0;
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

  // Packet RAM: one port, one user per clock, in this priority order:
  //   1. host RAM_DATA write    2. host pre-read (a RAM_DATA load next clock)
  //   3. DMA channel 0, then 1 (pe_dma; it stands aside for 1 and 2)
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
    pram_wd = dma_sel1 ? rxw1 : rxw0;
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
      .wdata(pram_wd), .rdata(pram_rdata));

`ifdef FORMAL
  // Every instruction engine 0 executes is the word at the address its fetch
  // presented a clock earlier (pe_engine proves that address is ORIGIN + PC),
  // and no engine ever executes the clock after its memory was written.
  // The SRAM's abstract model tracks one arbitrary word f_ia0 exactly; f_fa0
  // is a ghost copy of its address register. Engine 1 is wired the same way.
  reg        f_past_valid = 1'b0;
  reg  [8:0] f_fa0;
  reg  [8:0] f_fetch0;
  reg  [1:0] f_wr;
  always @(posedge clk) begin
    f_past_valid <= 1'b1;
    f_fa0 <= iwe0 ? iwa : fetch0;
    f_fetch0 <= fetch0;
    f_wr <= {iwe1, iwe0};
  end
  always @(*) begin
    if (!f_past_valid) assume (!rst_n);
    // one bus operation per clock, as pe_spi issues them
    assume ({1'b0, bus_we} + bus_re + bus_rc + bus_pre <= 2'd1);
    if (f_past_valid && rst_n && !f_wr[0]) begin
      assert (f_fa0 == f_fetch0);
      if (f_fa0 == f_ia0) assert (instr0 == f_iw0);
    end
    // a written memory freezes its engine the next clock, and that clock has
    // no RESTART or STEP pulse (pe_engine assumes this, and proves that a
    // frozen enabled engine does not tick)
    if (f_past_valid) begin
      assert (freeze == f_wr);
      if (freeze[0]) assert (!restart[0] && !step[0]);
      if (freeze[1]) assert (!restart[1] && !step[1]);
    end
    // the packet RAM: one access per clock, the host first
    assert (!(pram_we && dma_ram_re) && !((host_ram_we || host_ram_pre) && (dma_ram_we || dma_ram_re)));
    // v5 stage 3: the MAC has the port exactly when it asks and nobody above
    // it does; then the port does exactly the MAC's access
    assert (mac_gnt == (mac_req && !host_ram_we && !host_ram_pre && !dma_ram_we && !dma_ram_re));
    if (mac_gnt) assert (pram_a == mac_addr && pram_we == (mac_we && rst_n) && pram_re == !mac_we);
    // only the owner's commands reach it, and an engine waits only on the
    // MAC it owns
    if (!own[0]) assert (crdy[0] && cq0 == 16'h0);
    if (!own[1]) assert (crdy[1] && cq1 == 16'h0);
  end
`endif

  // ---------------------------------------------------------------------
  // Host reads

  always @(*) begin
    if (!bus_addr[6]) begin
      bus_rdata = 16'h0000;  // instruction memory is write-only
    end else if (eng_blk) begin
      bus_rdata = bank[0] ? 16'h0000 : bus_addr[4] ? rdata1 : rdata0;  // HOOK:S4 engines 2/3
    end else begin
      case (bus_addr)
        A_CTRL:    bus_rdata = {13'd0, ctrl};
        A_FLAGS:   bus_rdata = {8'd0, flags};
        A_PIN_IN:  bus_rdata = pin_in;
        A_PIN_OUT: bus_rdata = pin_out;
        A_PIN_OE:  bus_rdata = pin_oe;
        A_ID:      bus_rdata = CHIP_ID;
        A_RAM_ADDR: bus_rdata = {6'd0, ram_addr};
        A_RAM_DATA: bus_rdata = pram_rdata;
        A_DMA0:    bus_rdata = dma0;
        A_DMA1:    bus_rdata = dma1;
        A_VERSION: bus_rdata = VERSION;
        A_PIN_LATE: bus_rdata = pin_late;
        A_IMEM_SEL: bus_rdata = {14'd0, imem_sel};
        A_IMEM_PAGE: bus_rdata = {13'd0, imem_page};
        // v5 1b; with BANK.ENG these are engines 2/3 (HOOK:S4), absent: 0
        A_DMA0_ADDR:  bus_rdata = bank[0] ? 16'h0000 : dmaa0;
        A_DMA0_COUNT: bus_rdata = bank[0] ? 16'h0000 : dmac0;
        A_DMA1_ADDR:  bus_rdata = bank[0] ? 16'h0000 : dmaa1;
        A_DMA1_COUNT: bus_rdata = bank[0] ? 16'h0000 : dmac1;
        A_PC0:      bus_rdata = bank[0] ? 16'h0000 : {7'd0, pc0};
        A_PC1:      bus_rdata = bank[0] ? 16'h0000 : {7'd0, pc1};
        A_BANK:     bus_rdata = {14'd0, bank};
        A_FEATURES: bus_rdata = FEATURES;
        A_MAC_CTRL: bus_rdata = {mac_busy, 12'd0, mac_en, mac_owner};
        A_MAC_ACC0: bus_rdata = mac_acc[15:0];
        A_MAC_ACC1: bus_rdata = mac_acc[31:16];
        default:   bus_rdata = 16'h0000;
      endcase
    end
  end

endmodule
