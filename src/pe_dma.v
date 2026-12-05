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
    input  wire        reg_we0,
    input  wire        reg_we1,
    input  wire [15:0] wdata,
    output reg  [15:0] dma0,
    output reg  [15:0] dma1,

    // Transfer for this clock
    output wire [6:0]  ram_addr,      // RAM word read (TX) or written (RX)
    output wire        ram_we,
    output wire        ram_re,        // a TX transfer reads the RAM
    output wire        sel1,          // the transfer belongs to channel 1
    output reg         push0,         // a TX word lands (read last clock)
    output reg         push1,
    output wire        pop0,
    output wire        pop1
);

  wire       act0 = dma0[14:7] != 8'd0;
  wire       act1 = dma1[14:7] != 8'd0;
  wire       rx0  = dma0[15];
  wire       rx1  = dma1[15];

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
  assign ram_addr = sel1 ? dma1[6:0] : dma0[6:0];
  assign ram_we   = (go0 && rx0) || (go1 && rx1);
  assign ram_re   = (go0 && !rx0) || (go1 && !rx1);
  assign pop0     = go0 && rx0;
  assign pop1     = go1 && rx1;

  // ADDR + 1 (mod 128), COUNT - 1 unless it is 255 (ring buffer), DIR kept
  function [15:0] advance(input [15:0] d);
    begin
      advance = {d[15], (d[14:7] == 8'd255) ? 8'd255 : d[14:7] - 8'd1, d[6:0] + 7'd1};
    end
  endfunction

  always @(posedge clk) begin
    if (!rst_n) begin
      dma0 <= 16'h0000;
      dma1 <= 16'h0000;
      push0 <= 1'b0;
      push1 <= 1'b0;
    end else begin
      push0 <= go0 && !rx0;
      push1 <= go1 && !rx1;
      if (reg_we0) dma0 <= wdata;
      else if (go0) dma0 <= advance(dma0);
      if (reg_we1) dma1 <= wdata;
      else if (go1) dma1 <= advance(dma1);
    end
  end

`ifdef FORMAL
  wire f_rd0 = go0 && !rx0;  // a TX read
  wire f_rd1 = go1 && !rx1;
  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) if (!f_past_valid) assume (!rst_n);
  always @(*) begin
    assume (tx_level0 <= 3'd4 && tx_level1 <= 3'd4);
    assume (rx_level0 <= 3'd4 && rx_level1 <= 3'd4);
    assume (!(reg_we0 && reg_we1));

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
      if (!$past(reg_we0)) begin
        if ($past(f_rd0 || pop0)) begin
          assert (dma0[14:7] == $past(dma0[14:7]) - {7'd0, $past(dma0[14:7]) != 8'd255});
          assert (dma0[6:0] == $past(dma0[6:0]) + 7'd1);
        end else begin
          assert (dma0 == $past(dma0));
        end
        assert (dma0[15] == $past(dma0[15]));
      end
      if (!$past(reg_we1)) begin
        if ($past(f_rd1 || pop1)) begin
          assert (dma1[14:7] == $past(dma1[14:7]) - {7'd0, $past(dma1[14:7]) != 8'd255});
          assert (dma1[6:0] == $past(dma1[6:0]) + 7'd1);
        end else begin
          assert (dma1 == $past(dma1));
        end
        assert (dma1[15] == $past(dma1[15]));
      end
    end
  end
`endif

endmodule
