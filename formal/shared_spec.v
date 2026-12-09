/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The shared units of the chip, written from docs/isa.md only (sections 1,
// 2.1 "Enable, restart and step" and "Instruction-memory writes", 3 "Pin
// writes" and "Event flags", 3a, 4 "Register map", 8.1), before the RTL of
// pe_core, pe_dma or pe_mac was read. It is a reference model of everything
// between the host bus, the three engines' ports, the packet RAM and the MAC's
// ports. formal/shared_check.v compares src/pe_core.v with it on every clock.
//
// Inputs are documented events: host bus operations (at most one per clock:
// a write, a read load, a read commit or a RAM pre-read), the engines' port
// requests (pins, flags, FIFO levels and RX head word), the MAC's RAM
// requests, and the external pins. State is the architectural registers of
// the shared units. One packet-RAM word, at address fa (free, fixed), is
// tracked: fw is what the spec says that word holds.
//
// Where the docs leave a value open the spec says so (SPEC_OPEN below) and
// the check does not compare it.
module shared_spec (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        bus_we, bus_re, bus_pre, bus_rc,
    input  wire [6:0]  bus_addr,
    input  wire [15:0] bus_wdata,
    input  wire [15:0] pins_ext,
    // engine e's requests in this clock (its port outputs)
    input  wire [47:0] out_mask, out_val, late_val, oe_mask, oe_val,
    input  wire [23:0] flag_set, flag_clr,
    input  wire [8:0]  tx_level, rx_level,    // FIFO levels at the start of the clock
    input  wire [47:0] rx_word,               // RX FIFO head
    // the MAC's packet-RAM request (lowest priority, section 8)
    input  wire        mac_req, mac_we,
    input  wire [9:0]  mac_addr,
    input  wire [15:0] mac_wd,
    input  wire [9:0]  fa,                    // the tracked RAM address
    // ---- state ----
    output reg  [15:0] pin_out, pin_oe, pin_late,
    output reg  [7:0]  flags,
    output reg  [2:0]  en,                    // EN0..EN2
    output reg         loopback,
    output reg  [1:0]  bank,                  // [0] ENG, [1] EXT
    output reg  [2:0]  imem_sel,
    output reg  [2:0]  imem_page,
    output reg  [2:0]  restart, step, flush,  // CTRL/CTRL2 pulses, acting this clock
    output reg  [2:0]  freeze,                // IMEM written last clock (2.1)
    output reg  [9:0]  ram_addr,
    output reg  [29:0] ch_addr,               // channel c: [10c+9:10c]
    output reg  [2:0]  ch_dir, ch_win,
    output reg  [32:0] ch_count,
    output reg  [15:0] fw,                    // the tracked word...
    output reg         fw_known = 1'b0,       // ...once written (power-up contents are undefined; reset keeps them)
    output reg  [15:0] sync1, sync2,          // input synchroniser
    output reg  [2:0]  land,                  // a TX word lands in engine c's FIFO this clock
    output reg         land_known,            // ...and it was read from fa
    output reg  [15:0] land_word,             // ...so it is this
    output reg         pre_known,             // last clock pre-read fa
    output reg  [15:0] pre_word,
    output reg         mrd_known,             // last clock the MAC read fa
    output reg  [15:0] mrd_word,
    // ---- this clock's decisions (combinational) ----
    output wire        host_ram,              // the host takes the RAM port
    output wire [2:0]  xfer,                  // channel c transfers
    output wire        mac_gnt,
    output wire [2:0]  host_push, host_commit,
    output wire [2:0]  eng_sel,               // engine e's block is addressed
    output wire        eng_any,
    output wire [15:0] pin_view               // what the engines see (before line decoders)
);
  localparam A_CTRL = 7'h60, A_FLAGS = 7'h61, A_PIN_OUT = 7'h63, A_PIN_OE = 7'h64,
             A_PIN_SET = 7'h66, A_PIN_CLR = 7'h67, A_RAM_ADDR = 7'h68, A_RAM_DATA = 7'h69,
             A_DMA0 = 7'h6A, A_DMA1 = 7'h6B, A_FLAG_SET = 7'h6C, A_FLAG_CLR = 7'h6D,
             A_IMEM_SEL = 7'h70, A_IMEM_PAGE = 7'h71, A_BANK = 7'h78, A_CTRL2 = 7'h79;

  wire wr = rst_n && bus_we;
  function wr_at(input [6:0] a); wr_at = wr && bus_addr == a; endfunction

  // ---- engine blocks (Register map: 0x40 + 16e; BANK.ENG puts engine 2 at
  // 0x40 and nothing at 0x50) ----
  wire blk40 = bus_addr[6:4] == 3'd4, blk50 = bus_addr[6:4] == 3'd5;
  assign eng_sel = {bank[0] && blk40, !bank[0] && blk50, !bank[0] && blk40};
  assign eng_any = |eng_sel;
  wire fifo_off = bus_addr[3:0] == 4'hF && !bank[1];
  assign host_push   = {3{rst_n && bus_we && fifo_off}} & eng_sel;
  assign host_commit = {3{rst_n && bus_rc && fifo_off}} & eng_sel;

  // ---- packet RAM port (3a "One port") ----
  assign host_ram = rst_n && bus_addr == A_RAM_DATA && (bus_we || bus_pre);
  // DMA channels (3a): banked register addresses
  wire [2:0] wr_dma_short = {1'b0, wr_at(A_DMA1), wr_at(A_DMA0)};
  wire [2:0] wr_dma_addr  = {bank[0] && wr_at(7'h72), !bank[0] && wr_at(7'h74), !bank[0] && wr_at(7'h72)};
  wire [2:0] wr_dma_count = {bank[0] && wr_at(7'h73), !bank[0] && wr_at(7'h75), !bank[0] && wr_at(7'h73)};

  wire [2:0] can;
  genvar c;
  generate for (c = 0; c < 3; c = c + 1) begin : g_can
    wire [10:0] cnt = ch_count[11*c +: 11];
`ifdef SPEC_MUT_LAND      // wrong reading: the landing word is not counted
    wire [3:0]  txl = {1'b0, tx_level[3*c +: 3]};
`else
    wire [3:0]  txl = {1'b0, tx_level[3*c +: 3]} + {3'b0, land[c]};
`endif
    assign can[c] = rst_n && cnt != 11'd0 &&
                    (ch_dir[c] ? (rx_level[3*c +: 3] != 3'd0 && !host_commit[c])
                               : (txl < 4'd4 && !host_push[c]));
  end endgenerate
`ifdef SPEC_MUT_DMAPRIO   // wrong reading: channel 2 first
  assign xfer = host_ram ? 3'b000 :
                can[2] ? 3'b100 : can[1] ? 3'b010 : can[0] ? 3'b001 : 3'b000;
`elsif SPEC_MUT_PRE       // wrong reading: the pre-read does not take the port
  assign xfer = (rst_n && bus_we && bus_addr == A_RAM_DATA) ? 3'b000 :
                can[0] ? 3'b001 : can[1] ? 3'b010 : can[2] ? 3'b100 : 3'b000;
`else
  assign xfer = host_ram ? 3'b000 :
                can[0] ? 3'b001 : can[1] ? 3'b010 : can[2] ? 3'b100 : 3'b000;
`endif
  assign mac_gnt = rst_n && mac_req && !host_ram && xfer == 3'b000;

  // ---- pins (1; 3 "Pin writes") ----
  assign pin_view = loopback ? {pin_out[15:8], (pin_oe[7:0] & pin_out[7:0]) | ~pin_oe[7:0]} : sync2;

  reg [15:0] n_out, n_oe, n_late;
  reg [7:0]  n_flags;
  integer e;
  always @(*) begin
    n_out = pin_out; n_oe = pin_oe; n_late = pin_late; n_flags = flags;
`ifdef SPEC_MUT_PINPRIO   // wrong reading: engine 0 wins
    for (e = 2; e >= 0; e = e - 1) begin
`else
    for (e = 0; e < 3; e = e + 1) begin   // engine 2 last: it wins
`endif
      n_out  = (n_out  & ~out_mask[16*e +: 16]) | (out_val[16*e +: 16]  & out_mask[16*e +: 16]);
      n_late = (n_late & ~out_mask[16*e +: 16]) | (late_val[16*e +: 16] & out_mask[16*e +: 16]);
      n_oe   = (n_oe   & ~oe_mask[16*e +: 16])  | (oe_val[16*e +: 16]   & oe_mask[16*e +: 16]);
      n_flags = (n_flags | flag_set[8*e +: 8]) & ~flag_clr[8*e +: 8];
    end
    if (wr_at(A_PIN_OUT)) begin n_out = bus_wdata; n_late = 16'h0; end
    if (wr_at(A_PIN_SET)) begin n_out = n_out | bus_wdata; n_late = n_late & ~bus_wdata; end
    if (wr_at(A_PIN_CLR)) begin n_out = n_out & ~bus_wdata; n_late = n_late & ~bus_wdata; end
    if (wr_at(A_PIN_OE)) n_oe = bus_wdata;
`ifdef SPEC_MUT_FLAGHOST  // wrong reading: engines apply after the host
    if (wr_at(A_FLAGS)) n_flags = bus_wdata[7:0] | (flag_set[7:0] & ~flags);
`else
    if (wr_at(A_FLAGS)) n_flags = bus_wdata[7:0];
`endif
    if (wr_at(A_FLAG_SET)) n_flags = n_flags | bus_wdata[7:0];
    if (wr_at(A_FLAG_CLR)) n_flags = n_flags & ~bus_wdata[7:0];
  end

  // ---- DMA channel next state (3a) ----
  reg [29:0] n_addr; reg [32:0] n_count; reg [2:0] n_dir, n_win;
  integer k;
  always @(*) begin
    n_addr = ch_addr; n_count = ch_count; n_dir = ch_dir; n_win = ch_win;
    for (k = 0; k < 3; k = k + 1) begin
      if (xfer[k]) begin
`ifdef SPEC_MUT_WIN       // wrong reading: the short form does not keep words 0-127
        n_addr[10*k +: 10] = ch_addr[10*k +: 10] + 10'd1;
`else
        n_addr[10*k +: 10] = ch_win[k] ? {3'b0, ch_addr[10*k +: 7] + 7'd1} : ch_addr[10*k +: 10] + 10'd1;
`endif
        if (ch_count[11*k +: 11] != 11'h7FF) n_count[11*k +: 11] = ch_count[11*k +: 11] - 11'd1;
      end
      if (wr_dma_addr[k]) begin
        n_addr[10*k +: 10] = bus_wdata[9:0]; n_dir[k] = bus_wdata[15]; n_win[k] = 1'b0;
      end
      if (wr_dma_count[k]) n_count[11*k +: 11] = bus_wdata[10:0];
      if (wr_dma_short[k]) begin
        n_addr[10*k +: 10] = {3'b0, bus_wdata[6:0]}; n_dir[k] = bus_wdata[15]; n_win[k] = 1'b1;
        n_count[11*k +: 11] = bus_wdata[14:7] == 8'hFF ? 11'h7FF : {3'b0, bus_wdata[14:7]};
      end
    end
  end

  // the channel that transfers, and its address
  wire [1:0] xs = xfer[0] ? 2'd0 : xfer[1] ? 2'd1 : 2'd2;
  wire [9:0] xaddr = ch_addr[10*xs +: 10];
  wire       x_rx = |xfer && ch_dir[xs];
  wire       x_tx = |xfer && !ch_dir[xs];

  always @(posedge clk) begin
    sync1 <= pins_ext; sync2 <= sync1;
    // the tracked word: one writer per clock at most (one port)
    if (wr_at(A_RAM_DATA) && ram_addr == fa) begin fw <= bus_wdata; fw_known <= 1'b1; end
    if (x_rx && xaddr == fa) begin fw <= rx_word[16*xs +: 16]; fw_known <= 1'b1; end
    if (mac_gnt && mac_we && mac_addr == fa) begin fw <= mac_wd; fw_known <= 1'b1; end
    land       <= x_tx ? xfer : 3'b000;
    land_known <= x_tx && xaddr == fa && fw_known;
    land_word  <= fw;
    pre_known  <= rst_n && bus_pre && bus_addr == A_RAM_DATA && ram_addr == fa && fw_known;
    pre_word   <= fw;
    mrd_known  <= mac_gnt && !mac_we && mac_addr == fa && fw_known;
    mrd_word   <= fw;
    if (!rst_n) begin
      pin_out <= {1'b0, {7{pins_ext[15]}}, 8'h00};   // reset strap (1)
      pin_oe <= 16'h0; pin_late <= 16'h0;            // SPEC_OPEN: PIN_LATE reset not stated
      flags <= 8'h0;                                  // SPEC_OPEN: FLAGS reset not stated
      en <= 3'b0; loopback <= 1'b0; bank <= 2'b0;
      imem_sel <= 3'd3; imem_page <= 3'd0;
      restart <= 3'b0; step <= 3'b0; flush <= 3'b0; freeze <= 3'b0;
      ram_addr <= 10'd0;                              // SPEC_OPEN: RAM_ADDR reset not stated
      ch_addr <= 30'd0; ch_count <= 33'd0; ch_dir <= 3'd0; ch_win <= 3'd0;
      land <= 3'b0; land_known <= 1'b0; pre_known <= 1'b0; mrd_known <= 1'b0;
    end else begin
      pin_out <= n_out; pin_oe <= n_oe; pin_late <= n_late; flags <= n_flags;
      ch_addr <= n_addr; ch_count <= n_count; ch_dir <= n_dir; ch_win <= n_win;
      restart <= 3'b0; step <= 3'b0; flush <= 3'b0;
      if (wr_at(A_CTRL)) begin
        en[1:0] <= bus_wdata[1:0]; loopback <= bus_wdata[2];
        restart <= {bus_wdata[10], bus_wdata[5:4]};
        step <= {1'b0, bus_wdata[7:6]}; flush <= {1'b0, bus_wdata[9:8]};
      end
      if (wr_at(A_CTRL2)) begin
        en[2] <= bus_wdata[0];
        restart <= {bus_wdata[4], 2'b00}; step <= {bus_wdata[6], 2'b00}; flush <= {bus_wdata[8], 2'b00};
      end
      if (wr_at(A_BANK)) bank <= bus_wdata[1:0];
      if (wr_at(A_IMEM_SEL)) imem_sel <= bus_wdata[2:0];
      if (wr_at(A_IMEM_PAGE)) imem_page <= bus_wdata[2:0];
      freeze <= (wr && bus_addr[6] == 1'b0) ? imem_sel : 3'b000;
      if (wr_at(A_RAM_ADDR)) ram_addr <= bus_wdata[9:0];
`ifdef SPEC_MUT_RAMRD     // wrong reading: a read advances RAM_ADDR at the load
      if ((wr_at(A_RAM_DATA)) || (bus_re && bus_addr == A_RAM_DATA)) ram_addr <= ram_addr + 10'd1;
`else
      if ((wr_at(A_RAM_DATA)) || (bus_rc && bus_addr == A_RAM_DATA)) ram_addr <= ram_addr + 10'd1;
`endif
    end
  end

endmodule
