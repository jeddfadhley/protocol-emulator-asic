/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// DMA channels between the packet RAM and the engines' FIFOs, one per engine
// (N, v5 stage 4: three). Channel c serves engine c: TX moves RAM words into
// the TX FIFO, RX moves RX FIFO words into the RAM. See docs/isa.md section 3a.
//
// v5: the packet RAM is a single-port SRAM, one access per clock, given to
// the host (a RAM_DATA write, or the SPI slave's RAM_DATA pre-read), else the lowest-numbered channel that can move a
// word (0 > 1 > 2). An RX transfer is one write. A TX transfer reads the word
// in clock t and it lands in the TX FIFO at the end of t+2 (push[c], from the
// registered response); the room test counts both words in flight, so a channel can
// still move one word per clock. A channel also stands aside when the host
// uses the same FIFO in that clock. Every per-channel bus below is channel c
// at bits [W*c +: W].
module pe_dma #(
    parameter N = 3              // channels (2..4)
) (
    input  wire          clk,
    input  wire          rst_n,

    // FIFO levels at the start of the clock
    input  wire [3*N-1:0] tx_level,
    input  wire [3*N-1:0] rx_level,

    // Host activity in this clock
    input  wire [N-1:0]  host_push,     // write to engine c's FIFO port
    input  wire [N-1:0]  host_commit,   // read commit at engine c's FIFO port
    input  wire          host_ram_we,   // write to RAM_DATA
    input  wire          host_ram_pre,  // RAM read for a RAM_DATA load

    // Host writes to the channel registers
    input  wire [1:0]    reg_we,        // legacy DMA0/DMA1 (0x6A/0x6B): channels 0, 1 only
    input  wire [N-1:0]  addr_we,       // v5 1b: DMAn_ADDR (0x72/0x74, BANK.ENG: 2, 3)
    input  wire [N-1:0]  count_we,      // DMAn_COUNT (0x73/0x75)
    input  wire [15:0]   wdata,
    output wire [15:0]   dma0,          // legacy views
    output wire [15:0]   dma1,
    output wire [16*N-1:0] dma_addr,    // {DIR, 5'b0, ADDR[9:0]}
    output wire [16*N-1:0] dma_count,   // {5'b0, COUNT[10:0]}
    output wire [23*N-1:0] chs,         // every channel's state (testbench and proofs)

    // Transfer for this clock
    output wire [9:0]    ram_addr,      // RAM word read (TX) or written (RX)
    output wire          ram_we,
    output wire          ram_re,        // a TX transfer reads the RAM
    output wire [1:0]    sel,           // the channel the transfer belongs to
    output reg  [N-1:0]  pending,       // a TX response is entering the output register
    output reg  [N-1:0]  push,          // a TX word lands (read two clocks ago)
    output wire [N-1:0]  pop
);

  // v5 1b: each channel is {LEGACY, DIR, COUNT[10:0], ADDR[9:0]}. COUNT
  // 0x7FF never runs out (ring buffer). A channel set up through its legacy
  // register (LEGACY = 1) keeps v4's 128-word window: ADDR wraps at 128 and
  // COUNT 255 means forever. DMAn_ADDR clears LEGACY.
  localparam [10:0] FOREVER = 11'h7FF;

  function [15:0] legacy_view(input [22:0] c);
    begin
      legacy_view = {c[21], (c[20:10] == FOREVER) ? 8'd255 :
                            (c[20:10] > 11'd254) ? 8'd254 : c[17:10], c[6:0]};
    end
  endfunction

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

  wire         host_ram = host_ram_we || host_ram_pre;
  wire [N-1:0] leg_we = {{(N - 2){1'b0}}, reg_we};
  wire [N-1:0] rxd, ok, go;
  wire [10*N-1:0] addrs;

  genvar g;
  generate
    for (g = 0; g < N; g = g + 1) begin : g_ch
      reg  [22:0] ch;
      wire [2:0]  txl = tx_level[3*g +: 3];
      wire [2:0]  rxl = rx_level[3*g +: 3];
      wire        act = ch[20:10] != 11'd0;
      // A DMA issue reserves a FIFO slot through both response stages.
      wire        room = (txl < 3'd2) || ((txl == 3'd2) && !(pending[g] && push[g]))
                         || ((txl == 3'd3) && !(pending[g] || push[g]));
      wire        hw = leg_we[g] || addr_we[g] || count_we[g];
      assign rxd[g] = ch[21];
      assign ok[g]  = act && !host_ram && (ch[21] ? (rxl != 3'd0 && !host_commit[g])
                                                  : (room && !host_push[g]));
      if (g == 0) begin : g_first
        assign go[g] = ok[g];
      end else begin : g_rest
        assign go[g] = ok[g] && ok[g-1:0] == {g{1'b0}};
      end
      assign addrs[10*g +: 10]    = ch[9:0];
      assign chs[23*g +: 23]      = ch;
      assign dma_addr[16*g +: 16]  = {ch[21], 5'd0, ch[9:0]};
      assign dma_count[16*g +: 16] = {5'd0, ch[20:10]};

      always @(posedge clk) begin
        if (!rst_n) begin
          ch <= 23'd0;
          pending[g] <= 1'b0;
          push[g] <= 1'b0;
        end else begin
          pending[g] <= go[g] && !ch[21];
          push[g] <= pending[g];
          // A host write replaces the fields it writes; the others still
          // advance with a transfer in the same clock (a legacy write
          // replaces all of them, as in v4)
          if (hw) ch <= hostw(go[g] ? advance(ch) : ch, leg_we[g], addr_we[g], wdata);
          else if (go[g]) ch <= advance(ch);
        end
      end
    end
  endgenerate

  assign dma0 = legacy_view(chs[22:0]);
  assign dma1 = legacy_view(chs[45:23]);

  // The first channel that can move a word (a priority encoder: a 2-bit
  // select for up to four channels)
  function [1:0] first(input [3:0] v);
    begin
      first = v[0] ? 2'd0 : v[1] ? 2'd1 : v[2] ? 2'd2 : 2'd3;
    end
  endfunction
  wire [3:0] ok4 = {{(4 - N){1'b0}}, ok};
  assign sel      = first(ok4);
  wire [39:0] addrs4 = {{(40 - 10 * N){1'b0}}, addrs};
  assign ram_addr = addrs4[10*sel +: 10];
  assign ram_we   = (go & rxd) != {N{1'b0}};
  assign ram_re   = (go & ~rxd) != {N{1'b0}};
  assign pop      = go & rxd;

`ifdef FORMAL
  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) if (!f_past_valid) assume (!rst_n);
  // Count of set bits
  function [2:0] ones(input [N-1:0] v);
    integer k;
    begin
      ones = 3'd0;
      for (k = 0; k < N; k = k + 1) ones = ones + v[k];
    end
  endfunction
  wire [N-1:0] f_rd = go & ~rxd;          // TX reads
  always @(*) begin
    // at most one register write per clock (the host bus)
    assume (ones(leg_we) + ones(addr_we) + ones(count_we) <= 3'd1);
    // One RAM access per clock: the host's, or one DMA read or write
    assert (!(ram_we && ram_re));
    assert (!((ram_we || ram_re) && host_ram));
    // At most one transfer per clock, and only on an active channel
    assert (ones(go) <= 3'd1);
    // A RAM write is exactly an RX transfer, a DMA read a TX transfer
    assert (ram_we == (pop != {N{1'b0}}));
    assert (ram_re == (f_rd != {N{1'b0}}));
  end
  // The TX FIFOs never overflow. Each level grows at most by the word that
  // landed and a host write the engine accepted (pe_engine: not when full,
  // not when a word lands); pops are free. f_* hold last clock's values.
  reg [3*N-1:0] f_l;
  reg [N-1:0]   f_g, f_rd_q, f_pending;
  reg           f_r;
  always @(posedge clk) begin
    f_l <= tx_level;
    f_r <= rst_n;
    f_rd_q <= f_rd;
    f_pending <= pending;
  end
  generate
    for (g = 0; g < N; g = g + 1) begin : g_f
      wire [22:0] ch = chs[23*g +: 23];
      wire [22:0] adv = advance(ch);
      wire [2:0]  txl = tx_level[3*g +: 3];
      wire [2:0]  rxl = rx_level[3*g +: 3];
      wire        hw = leg_we[g] || addr_we[g] || count_we[g];
      wire host_room = txl < 3'd3 || (txl == 3'd3 && !pending[g]);
      always @(posedge clk) f_g[g] <= push[g] || (host_push[g] && host_room);
      always @(*) begin
        assume (txl <= 3'd4 && rxl <= 3'd4);
        // Never underflow an RX FIFO; never collide with the host there
        assert (!(pop[g] && rxl == 3'd0));
        assert (!(pop[g] && host_commit[g]));
        // a transfer only on an active channel, and the select names it
        if (go[g]) assert (ch[20:10] != 11'd0 && sel == g);
        // priority: no lower-priority channel moves while this one can
        if (ok[g]) assert (go[N-1:g] >> 1 == {N{1'b0}});
        if (f_past_valid && !f_r) assume (txl == 3'd0);
        if (f_past_valid && f_r && rst_n) begin
          assume ({1'b0, txl} <= {1'b0, f_l[3*g +: 3]} + f_g[g]);
          // Exact read-to-FIFO latency, including consecutive grants.
          assert (pending[g] == f_rd_q[g]);
          assert (push[g] == f_pending[g]);
          assert ({1'b0, txl} + pending[g] + push[g] <= 4'd4);
          assert (!(push[g] && txl == 3'd4));
        end
      end
      always @(posedge clk) begin
        if (f_past_valid && $past(rst_n) && rst_n) begin
          // Each transfer advances its channel by exactly one word
          if (!$past(hw)) begin
            if ($past(go[g])) assert (ch == $past(adv));
            else assert (ch == $past(ch));
          end
          // A legacy channel stays inside v4's 128 words
          if (ch[22]) assert (ch[9:7] == 3'd0);
        end
      end
    end
  endgenerate
`endif

endmodule
