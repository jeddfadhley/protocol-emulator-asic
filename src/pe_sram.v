/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// v5: one single-port synchronous memory of 2^AW 16-bit words (AW = 9 or 10;
// 6 on the ENGINE-LITE trial branch: RM_IHPSG13_1P_64x16_c2).
//
// One access per clock. In clock t, with `we` the word at `addr` is written
// at the clock edge that ends t; with `re` (and no `we`) it is read, and
// `rdata` shows it from the start of clock t+1 until the next read. A write
// does not change `rdata`. With neither, nothing happens. Contents are not
// reset: they are undefined at power-up until the host writes them.
//
// Four builds of the same behaviour:
//   chip (SYNTHESIS)  an IHP SRAM macro, RM_IHPSG13_1P_512x16_c2_bm_bist or
//                     RM_IHPSG13_1P_1024x16_c2_bm_bist (macro/README.md),
//                     instance `sram` (the name src/config.json places);
//   FPGA (PEMU_LUTRAM) an array with a registered read, which infers block RAM;
//   simulation (none of these) the same array: `mem` is what the testbenches
//                     clear and inspect (test/rtl_bench.py, test_cosim.py).
//                     PEMU_SRAM_CLEAR starts it at zero instead of X;
//   FORMAL            an abstract memory that tracks one arbitrary word
//                     (formal/run.sh): any other read returns any value.
module pe_sram #(
    parameter AW = 9
) (
    input  wire          clk,
    input  wire          we,
    input  wire          re,
    input  wire [AW-1:0] addr,
    input  wire [15:0]   wdata,
    output wire [15:0]   rdata
`ifdef FORMAL
    ,
    output wire [AW-1:0] f_addr_o,  // the tracked word's address...
    output wire [15:0]   f_word_o   // ...and its value
`endif
);

`ifdef FORMAL
  // The word at f_addr is tracked exactly; reads elsewhere return anything.
  (* anyconst *) reg [AW-1:0] f_addr;
  (* anyseq *)   reg [15:0]   f_any;
  reg [15:0] f_word;
  reg [15:0] q;
  always @(posedge clk) begin
    if (we && addr == f_addr) f_word <= wdata;
    if (!we && re) q <= (addr == f_addr) ? f_word : f_any;
  end
  assign rdata = q;
  assign f_addr_o = f_addr;
  assign f_word_o = f_word;
`elsif PEMU_LUTRAM
  // An FPGA bitstream starts the array at zero, as v4's FPGA builds did
  reg [15:0] mem[0:(1 << AW) - 1];
  reg [15:0] q;
  integer k;
  initial begin
    for (k = 0; k < (1 << AW); k = k + 1) mem[k] = 16'h0000;
    q = 16'h0000;
  end
  always @(posedge clk) begin
    if (we) mem[addr] <= wdata;
    else if (re) q <= mem[addr];
  end
  assign rdata = q;
`elsif SYNTHESIS
  // Tie-offs as in tt_um_loom (src/loom_imem_macro.v): A_DLY must be 1, the
  // bit mask all ones, BIST off. A_REN = re && !we: with both enables high
  // the macro writes through and returns the written data, which is never
  // wanted here. A_MEN is tied high so the read of word 0 during reset is
  // ready when reset ends.
  generate
    if (AW == 10) begin : g1024
      RM_IHPSG13_1P_1024x16_c2_bm_bist sram (
          .A_CLK(clk), .A_MEN(1'b1), .A_WEN(we), .A_REN(re && !we), .A_ADDR(addr),
          .A_DIN(wdata), .A_DLY(1'b1), .A_DOUT(rdata), .A_BM(16'hFFFF),
          .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0), .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0),
          .A_BIST_REN(1'b0), .A_BIST_ADDR(10'd0), .A_BIST_DIN(16'h0000), .A_BIST_BM(16'h0000));
    end
    if (AW == 6) begin : g64
      // ENGINE-LITE: the 64x16 has no bit mask and no BIST pins
      RM_IHPSG13_1P_64x16_c2 sram (
          .A_CLK(clk), .A_MEN(1'b1), .A_WEN(we), .A_REN(re && !we), .A_ADDR(addr),
          .A_DIN(wdata), .A_DLY(1'b1), .A_DOUT(rdata));
    end
    if (AW != 10 && AW != 6) begin : g512
      RM_IHPSG13_1P_512x16_c2_bm_bist sram (
          .A_CLK(clk), .A_MEN(1'b1), .A_WEN(we), .A_REN(re && !we), .A_ADDR(addr),
          .A_DIN(wdata), .A_DLY(1'b1), .A_DOUT(rdata), .A_BM(16'hFFFF),
          .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0), .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0),
          .A_BIST_REN(1'b0), .A_BIST_ADDR(9'd0), .A_BIST_DIN(16'h0000), .A_BIST_BM(16'h0000));
    end
  endgenerate
`else
  // Plain synchronous array (Icarus and Verilator): `mem` is what the
  // testbenches clear and read. Under Verilator, unwritten words read 0.
  //
  // Power-up test modes (simulation only; without them nothing changes):
  //   +pemu_meminit=<seed>  every word, and the output register, start with
  //                         pseudo-random contents made from <seed> and the
  //                         instance's name, as real SRAM powers up. The
  //                         generator is written out here, so both Icarus
  //                         and Verilator fill the same words.
  //   +pemu_meminit_x       every word starts X (Icarus; Verilator has no X).
  // The cocotb benches do the same at every reset from PEMU_MEMINIT
  // (test/rtl_bench.py fill_srams), at gate level too.
  reg [15:0] mem[0:(1 << AW) - 1];
  reg [15:0] q;
`ifdef VERILATOR
`define PEMU_SRAM_CLEAR
`endif
  integer k, n_seed;
  reg [31:0] h;
  reg [8*96-1:0] me;
  initial begin
`ifdef PEMU_SRAM_CLEAR
    for (k = 0; k < (1 << AW); k = k + 1) mem[k] = 16'h0000;
    q = 16'h0000;
`endif
    if ($value$plusargs("pemu_meminit=%d", n_seed)) begin
      // FNV-1a over the instance name, then one xorshift32 step per word
      $sformat(me, "%m");
      h = 32'h811C9DC5 ^ n_seed;
      for (k = 0; k < 96; k = k + 1)
        if (me[8*k +: 8] != 8'd0) h = (h ^ {24'd0, me[8*k +: 8]}) * 32'h01000193;
      if (h == 32'd0) h = 32'd1;
      for (k = 0; k <= (1 << AW); k = k + 1) begin
        h = h ^ (h << 13);
        h = h ^ (h >> 17);
        h = h ^ (h << 5);
        if (k < (1 << AW)) mem[k] = h[31:16];
        else q = h[31:16];
      end
    end else if ($test$plusargs("pemu_meminit_x")) begin
      for (k = 0; k < (1 << AW); k = k + 1) mem[k] = 16'hxxxx;
      q = 16'hxxxx;
    end
  end
  always @(posedge clk) begin
    if (we) mem[addr] <= wdata;
    else if (re) q <= mem[addr];
  end
  assign rdata = q;
`endif

endmodule
