/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// Two DMA channels between the packet RAM and the engines' FIFOs. Channel c
// serves engine c: TX moves RAM words into the TX FIFO, RX moves RX FIFO
// words into the RAM. See docs/isa.md section 3a.
//
// v5: the packet RAM is a single-port SRAM, one access per clock, given to
// the host (a RAM_DATA write, or the read the SPI slave issues the clock
// before a RAM_DATA read), else channel 0, else channel 1. An RX transfer is
// one write. A TX transfer reads the word in clock t and it lands in the TX
// FIFO at the end of t+1 (push0/push1, from the SRAM's output); the room test
// counts the word in flight, so a channel can still move one word per clock.
// A channel also stands aside when the host uses the same FIFO in that clock.
module pe_dma (
    input  wire        clk,
    input  wire        rst_n,

    // FIFO levels at the start of the clock
    input  wire [2:0]  tx_level0,
    input  wire [2:0]  tx_level1,
    input  wire [2:0]  rx_level0,
    input  wire [2:0]  rx_level1,

    // Host activity in this clock
    input  wire        host_push0,    // write to engine 0's FIFO port
    input  wire        host_push1,
    input  wire        host_commit0,  // read commit at engine 0's FIFO port
    input  wire        host_commit1,
    input  wire        host_ram_we,   // write to RAM_DATA
    input  wire        host_ram_pre,  // RAM read for a RAM_DATA load next clock

    // Host writes to the DMA0/DMA1 registers
    input  wire        reg_we0,       // legacy DMA0 (0x6A)
    input  wire        reg_we1,       // legacy DMA1 (0x6B)
    input  wire        addr_we0,      // v5 1b: DMA0_ADDR (0x72)
    input  wire        addr_we1,      // DMA1_ADDR (0x74)
    input  wire        count_we0,     // DMA0_COUNT (0x73)
    input  wire        count_we1,     // DMA1_COUNT (0x75)
    input  wire [15:0] wdata,
    output wire [15:0] dma0,          // legacy views
    output wire [15:0] dma1,
    output wire [15:0] dma_addr0,     // {DIR, 5'b0, ADDR[9:0]}
    output wire [15:0] dma_addr1,
    output wire [15:0] dma_count0,    // {5'b0, COUNT[10:0]}
    output wire [15:0] dma_count1,

    // Transfer for this clock
    output wire [9:0]  ram_addr,      // RAM word read (TX) or written (RX)
    output wire        ram_we,
    output wire        ram_re,        // a TX transfer reads the RAM
    output wire        sel1,          // the transfer belongs to channel 1
    output reg         push0,         // a TX word lands (read last clock)
    output reg         push1,
    output wire        pop0,
    output wire        pop1
);

  // v5 1b: each channel is {LEGACY, DIR, COUNT[10:0], ADDR[9:0]}. COUNT
  // 0x7FF never runs out (ring buffer). A channel set up through its legacy
  // register (LEGACY = 1) keeps v4's 128-word window: ADDR wraps at 128 and
  // COUNT 255 means forever. DMAn_ADDR clears LEGACY.
  localparam [10:0] FOREVER = 11'h7FF;
  reg [22:0] ch0, ch1;
  wire [9:0]  a0 = ch0[9:0],   a1 = ch1[9:0];
  wire [10:0] c0 = ch0[20:10], c1 = ch1[20:10];
  wire        rx0 = ch0[21],   rx1 = ch1[21];
  wire        act0 = c0 != 11'd0;
  wire        act1 = c1 != 11'd0;

  function [15:0] legacy_view(input [22:0] c);
    begin
      legacy_view = {c[21], (c[20:10] == FOREVER) ? 8'd255 :
                            (c[20:10] > 11'd254) ? 8'd254 : c[17:10], c[6:0]};
    end
  endfunction
  assign dma0 = legacy_view(ch0);
  assign dma1 = legacy_view(ch1);
  assign dma_addr0  = {ch0[21], 5'd0, a0};
  assign dma_addr1  = {ch1[21], 5'd0, a1};
  assign dma_count0 = {5'd0, c0};
  assign dma_count1 = {5'd0, c1};

  // ADDR + 1 (mod 128 for a legacy channel, else mod 1,024), COUNT - 1
  // unless forever
  function [22:0] advance(input [22:0] c);
    begin
      advance = {c[22:21], (c[20:10] == FOREVER) ? FOREVER : c[20:10] - 11'd1,
                 c[22] ? {c[9:7], c[6:0] + 7'd1} : c[9:0] + 10'd1};
    end
  endfunction

  // Host writes: legacy word, ADDR (with DIR), or COUNT
  function [22:0] hostw(input [22:0] c, input leg, input aw, input [15:0] w);
    begin
      if (leg) hostw = {1'b1, w[15], (w[14:7] == 8'd255) ? FOREVER : {3'd0, w[14:7]}, 3'd0, w[6:0]};
      else if (aw) hostw = {1'b0, w[15], c[20:10], w[9:0]};
      else hostw = {c[22:21], w[10:0], c[9:0]};
    end
  endfunction

  // Room for one more TX word, counting the one landing in this clock
  wire room0 = push0 ? tx_level0 < 3'd3 : tx_level0 != 3'd4;
  wire room1 = push1 ? tx_level1 < 3'd3 : tx_level1 != 3'd4;
  wire host_ram = host_ram_we || host_ram_pre;

  wire ok0 = act0 && !host_ram && (rx0 ? (rx_level0 != 3'd0 && !host_commit0)
                                       : (room0 && !host_push0));
  wire ok1 = act1 && !host_ram && (rx1 ? (rx_level1 != 3'd0 && !host_commit1)
                                       : (room1 && !host_push1));

  wire go0 = ok0;
  wire go1 = ok1 && !ok0;

  assign sel1     = !ok0;
  assign ram_addr = sel1 ? a1 : a0;
  assign ram_we   = (go0 && rx0) || (go1 && rx1);
  assign ram_re   = (go0 && !rx0) || (go1 && !rx1);
  assign pop0     = go0 && rx0;
  assign pop1     = go1 && rx1;

  always @(posedge clk) begin
    if (!rst_n) begin
      ch0 <= 23'd0;
      ch1 <= 23'd0;
      push0 <= 1'b0;
      push1 <= 1'b0;
    end else begin
      push0 <= go0 && !rx0;
      push1 <= go1 && !rx1;
      // A host write replaces the fields it writes; the others still
      // advance with a transfer in the same clock (a legacy write replaces
      // all of them, as in v4)
      if (reg_we0 || addr_we0 || count_we0) ch0 <= hostw(go0 ? advance(ch0) : ch0, reg_we0, addr_we0, wdata);
      else if (go0) ch0 <= advance(ch0);
      if (reg_we1 || addr_we1 || count_we1) ch1 <= hostw(go1 ? advance(ch1) : ch1, reg_we1, addr_we1, wdata);
      else if (go1) ch1 <= advance(ch1);
    end
  end

`ifdef FORMAL
  wire f_rd0 = go0 && !rx0;  // a TX read
  wire f_rd1 = go1 && !rx1;
  wire f_hw0 = reg_we0 || addr_we0 || count_we0;
  wire f_hw1 = reg_we1 || addr_we1 || count_we1;
  wire [22:0] f_adv0 = advance(ch0);
  wire [22:0] f_adv1 = advance(ch1);
  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) if (!f_past_valid) assume (!rst_n);
  always @(*) begin
    assume (tx_level0 <= 3'd4 && tx_level1 <= 3'd4);
    assume (rx_level0 <= 3'd4 && rx_level1 <= 3'd4);
    assume ({2'd0, reg_we0} + reg_we1 + addr_we0 + addr_we1 + count_we0 + count_we1 <= 3'd1);

    // Never underflow an RX FIFO; never collide with the host there
    assert (!(pop0 && rx_level0 == 3'd0) && !(pop1 && rx_level1 == 3'd0));
    assert (!(pop0 && host_commit0) && !(pop1 && host_commit1));
    // One RAM access per clock: the host's, or one DMA read or write
    assert (!(ram_we && ram_re));
    assert (!((ram_we || ram_re) && host_ram));
    // At most one transfer per clock, and only on an active channel
    assert ({1'b0, f_rd0} + f_rd1 + pop0 + pop1 <= 2'd1);
    if (f_rd0 || pop0) assert (act0 && !sel1);
    if (f_rd1 || pop1) assert (act1 && sel1);
    // A RAM write is exactly an RX transfer, a DMA read a TX transfer
    assert (ram_we == (pop0 || pop1));
    assert (ram_re == (f_rd0 || f_rd1));
    // Channel 0 has priority
    if (ok0) assert (!f_rd1 && !pop1);
  end
  // The TX FIFOs never overflow. Each level grows at most by the word that
  // landed and a host write the engine accepted (pe_engine: not when full,
  // not when a word lands); pops are free. f_* hold last clock's values.
  reg [2:0] f_l0, f_l1;
  reg       f_g0, f_g1, f_r, f_rd0_q, f_rd1_q;
  always @(posedge clk) begin
    f_l0 <= tx_level0;
    f_l1 <= tx_level1;
    f_g0 <= push0 || (host_push0 && tx_level0 != 3'd4);
    f_g1 <= push1 || (host_push1 && tx_level1 != 3'd4);
    f_r  <= rst_n;
    f_rd0_q <= f_rd0;
    f_rd1_q <= f_rd1;
  end
  always @(*) begin
    if (f_past_valid && !f_r) assume (tx_level0 == 3'd0 && tx_level1 == 3'd0);
    if (f_past_valid && f_r && rst_n) begin
      assume ({1'b0, tx_level0} <= {1'b0, f_l0} + f_g0);
      assume ({1'b0, tx_level1} <= {1'b0, f_l1} + f_g1);
      // a word lands exactly one clock after its read
      assert (push0 == f_rd0_q && push1 == f_rd1_q);
      assert (!(push0 && tx_level0 == 3'd4) && !(push1 && tx_level1 == 3'd4));
    end
  end
  always @(posedge clk) begin
    if (f_past_valid && $past(rst_n) && rst_n) begin
      // Each transfer advances its channel by exactly one word
      if (!$past(f_hw0)) begin
        if ($past(f_rd0 || pop0)) assert (ch0 == $past(f_adv0));
        else assert (ch0 == $past(ch0));
      end
      if (!$past(f_hw1)) begin
        if ($past(f_rd1 || pop1)) assert (ch1 == $past(f_adv1));
        else assert (ch1 == $past(ch1));
      end
      // A legacy channel stays inside v4's 128 words
      if (ch0[22]) assert (a0[9:7] == 3'd0);
      if (ch1[22]) assert (a1[9:7] == 3'd0);
    end
  end
`endif

endmodule
