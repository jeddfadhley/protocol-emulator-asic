/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

`include "ni_pad_chip.vh"

// The reflex theorem: a pin-to-pin latency with an exact clock count, on the
// whole chip, whatever the host and the other two engines do.
//
// One chip (src/ unchanged; formal/lat_reflex.sh builds it as tt_r: tt_x of
// formal/ni_pad.sh plus two exposed pad registers). Engine 0 runs the
// shipped program sw/programs/reflex.pasm, fed from a ROM indexed by the
// instruction memory's real address register, set up by the real host
// script (formal/prog/gen.py: set_base 9, set_count 1, in_base 11):
//
//     loop: set pins, 0 / wait 0 pin 0 / set pins, 1 / wait 1 pin 0 / jmp loop
//
// IN is pin 11 (ui_in[3]), OUT is pin 9 (uo_out[1]): on the Basys 3 build,
// Pmod JC3 and JB2 (docs/reflex-bench.md).
//
// After the script has enabled and restarted engine 0, everything is free:
//   - the host bus (the SPI slave's outputs): any write, read load, read
//     commit or pre-read of any address with any data on any clock, one
//     access per clock (more than SPI allows: it is at most one per 128
//     clocks), except the exclusions below;
//   - engines 1 and 2: any instruction word on every clock (so every
//     program, even one rewritten while it runs) and any configuration the
//     host writes, provided no instruction they evaluate may write OUT
//     (its footprint, ni_pad_lib.v, early or late, excludes pin 9);
//   - every input pin, the packet RAM's read data, the MAC's and the line
//     decoders' outputs (ni_pad_chip.vh).
//
// Excluded host accesses (assumed absent; they are configuration of the
// engine under test, or writes to its output pin):
//   - writes to engine 0's configuration, offsets 0-6 (CLKDIV, PROG,
//     PINMAP, PINCFG, SHIFTCTRL, TIMEOUT, TRAP) while BANK = 0;
//   - CTRL writes that clear EN0, set LOOPBACK or pulse RESTART0;
//   - PIN_OUT writes (they write every pin), and PIN_SET/PIN_CLR writes
//     with OUT's bit set;
//   - (variant A) writes to the instruction-memory window while
//     IMEM_SEL[0] = 1.
// Allowed, among everything else: engine 0's X, Y, CRC, ISR, OSR, STATUS,
// TIME and FIFO registers (and its RX FIFO reads), CTRL2, BANK, IMEM_SEL,
// IMEM_PAGE, FLAGS, DMA, RAM, MAC registers, PIN_OE, STEP0 and FLUSH0 (with
// EN0 kept set), and other engines' registers and programs.
//
// THE CLAIM. Say the input is sampled low by rising edge k (it was high at
// edges k-1 and k-2) while engine 0 is at its `wait 0 pin 0`. Then:
//   A (default, CLKDIV 0): OUT is low until edge k+3 and goes high exactly
//     at edge k+3. Nothing is assumed about the input after edge k: a
//     one-clock low pulse is enough.
//   B (LR_IMEM): IMEM writes to engine 0 are allowed too (the model's
//     program words do not change, so: writes elsewhere, or of the same
//     words). The input is held low until OUT rises. OUT goes high exactly
//     at edge k+3+f, where f is the number of those writes between edge k
//     and the clock before the edge: each delays the edge by one clock.
//   D (LR_DIV, CLKDIV d, any d from 1 to 15, LR_DMAX): the input is held
//     low until OUT rises. OUT goes high exactly at the edge after the
//     engine's second tick counted from the clock after edge k+1, where the
//     engine ticks every d+1 clocks counted from the restart (spec
//     divider below); so at edge k+3+d+phi, phi in [0, d] the divider phase,
//     and always within [k+3+d, k+3+2d] (asserted on its own).
// "Goes high at edge e" is claimed at the pad itself: uo_out[1] is low in
// the clocks before e and high in the clock after it. The pad's late path
// (the falling-edge register) is shown never to act on OUT (its two
// rising-edge pad registers agree), so the pad cannot change mid-clock.
//
// Run by formal/lat_reflex.sh: BMC and k-induction (unbounded), a cover
// that the response is reached, and the checks that must fail.
module lat_reflex (
    input wire        clk_in,
    input wire        bus_we_i,
    input wire        bus_re_i,
    input wire        bus_rc_i,
    input wire        bus_pre_i,
    input wire [6:0]  bus_addr_i,
    input wire [15:0] bus_wdata_i,
    input wire [15:0] instr1,
    input wire [15:0] instr2,
    input wire [7:0]  ui,
    input wire [7:0]  uio,
    input wire [15:0] pram,
    input wire        miso,
    input wire [`NI_XW-1:0] xf
);
  wire clk = clk_in;
`include "reflex.vh"

`ifdef LR_DIV
`ifndef LR_DMAX
`define LR_DMAX 15
`endif
  (* anyconst *) reg [15:0] D;
  always @(*) assume (D >= 16'd1 && D <= `LR_DMAX);
`else
  wire [15:0] D = 16'd0;
`endif

  // ---- the host script (the real one), then free traffic
  reg [5:0] cyc = 6'd0;
  always @(posedge clk) if (cyc != 6'd63) cyc <= cyc + 6'd1;
  wire rst_n   = cyc != 6'd0;
  wire in_cfg  = cyc >= 6'd1 && cyc <= CFG_N;
  wire [19:0] cw = cfg(cyc[4:0] - 5'd1);
  wire go      = cyc == CFG_N + 1;              // CTRL: EN0 | RESTART0
  wire started = cyc > CFG_N + 1;
  wire post    = cyc > CFG_N + 2;               // the restart has happened

  wire        bus_we   = in_cfg || go || (started && bus_we_i);
  wire        bus_re   = started && bus_re_i;
  wire        bus_rc   = started && bus_rc_i;
  wire        bus_pre  = started && bus_pre_i;
  wire [6:0]  bus_addr = in_cfg ? {3'b100, cw[19:16]} : go ? 7'h60 : bus_addr_i;
  wire [15:0] bus_wdata = in_cfg ? (cw[19:16] == 4'h0 ? D : cw[15:0]) :
                          go ? 16'h0011 : bus_wdata_i;

  // The instruction memory's address register (pe_sram): it takes the
  // engine's fetch address every clock, except a clock in which the host
  // writes the memory, when it keeps its value (a write reads nothing).
  wire       iwe0 = rst_n && bus_we && !bus_addr[6] && a_imem_sel[0];
  reg  [8:0] fq = 9'd0;
  always @(posedge clk) if (!iwe0) fq <= a_fetch0;

  // tt_r's two extra ports: OUT's pad registers (rising edge)
  wire [15:0] a_pil, a_pih;
`undef NI_TT
`define NI_TT tt_r
`undef NI_TT_PH
`define NI_TT_PH .c_pad_if_low(a_pil), .c_pad_if_high(a_pih),
  `NI_CHIP(a, bus_wdata, ui, uio, pram, miso, rom(fq), instr1, instr2, xf)

  localparam OUT = 9;
  wire out_pad = a_pad[OUT];   // uo_out[1]

  // ---- the environment
  always @(*) begin
    if (started) begin
      // the bus carries one access per clock
      assume ((bus_we_i + bus_re_i + bus_rc_i + bus_pre_i) <= 3'd1);
      if (bus_we_i) begin
        // engine 0's configuration (BANK = 0 puts engine 0 at 0x40-0x4F)
        assume (!(a_bank == 2'b00 && bus_addr_i[6:4] == 3'b100 && bus_addr_i[3:0] <= 4'h6));
        // CTRL: EN0 stays set; no LOOPBACK, no RESTART0
        if (bus_addr_i == 7'h60) assume (bus_wdata_i[0] && !bus_wdata_i[2] && !bus_wdata_i[4]);
        // OUT itself
        assume (bus_addr_i != 7'h63);
        if (bus_addr_i == 7'h66 || bus_addr_i == 7'h67) assume (!bus_wdata_i[OUT]);
`ifndef LR_IMEM
        // engine 0's program
        if (!bus_addr_i[6]) assume (!a_imem_sel[0]);
`endif
      end
    end
    // engines 1 and 2 never write OUT (their footprints: early, late, and
    // direction, though pin 9 has no direction)
    assume (!a_fe1[OUT] && !a_fl1[OUT] && !a_fe2[OUT] && !a_fl2[OUT]);
  end

  // ---- the specification's clock: a write to engine 0's instruction
  // memory freezes the engine for the next clock (isa.md: no tick, the
  // divider holds); otherwise it ticks every D+1 clocks counted from the
  // restart.
  reg        hfz = 1'b0;
  reg [15:0] hc = 16'd0;
  wire       htick = post && hc == D && !hfz;
  always @(posedge clk) begin
    hfz <= iwe0;
    if (!post) hc <= 16'd0;
    else hc <= htick ? 16'd0 : hfz ? hc : hc + 16'd1;
  end

  // ---- the monitor
  localparam IN = 11;
  wire in_pin = ui[IN - 8];    // ui_in[3]
  reg u1 = 1'b0, u2 = 1'b0;    // the input in the last two clocks
  always @(posedge clk) begin u1 <= in_pin; u2 <= u1; end
  // A trigger in clock s: engine 0 is at its WAIT, the input was high in
  // clocks s-2 and s-1 and is low in clock s, so edge k = the end of
  // clock s samples it low.
  reg [1:0] mph = 2'd0;  // 0 idle, 1 the clock after the trigger, 2 counting ticks, 3 OUT must be high
  reg       nt  = 1'b0;  // ticks counted (the WAIT's)
  reg [5:0] age = 6'd0;  // clocks since the trigger
  reg       anyfz = 1'b0;
  wire trig = post && mph == 2'd0 && a_e0_pc == 9'd1 && u2 && u1 && !in_pin;
  always @(posedge clk) begin
    case (mph)
      2'd0: if (trig) begin mph <= 2'd1; age <= 6'd1; anyfz <= 1'b0; end
      2'd1: begin mph <= 2'd2; nt <= 1'b0; end
      2'd2: if (htick) begin if (nt) mph <= 2'd3; nt <= 1'b1; end
      default: mph <= 2'd0;
    endcase
    if (mph != 2'd0 && age != 6'd63) age <= age + 6'd1;
    if (mph != 2'd0 && hfz) anyfz <= 1'b1;
  end

`ifdef LR_HOLD
  // (variants B and D) the input stays low until OUT rises
  always @(*) if (mph != 2'd0) assume (!in_pin);
`endif

  // ---- THE CLAIM
  always @(*) begin
    if (trig) assert (!out_pad);
    if (mph == 2'd1 || mph == 2'd2) assert (!out_pad);
    if (mph == 2'd3) begin
      assert (out_pad);
      // edge k+3+d .. k+3+2d when nothing froze the engine (k+3 at CLKDIV 0)
      if (!anyfz) assert (age >= D + 16'd4 && age <= 16'd2 * D + 16'd4);
    end
  end

  // ---- the invariants the induction needs (asserted, never assumed;
  // the checks that must fail leave them out, LR_NOINV, so that their
  // counterexamples are against THE CLAIM)
  wire [19:0] c1 = cfg(5'd1), c2 = cfg(5'd2), c3 = cfg(5'd3), c4 = cfg(5'd4);
  wire [19:0] c5 = cfg(5'd5), c6 = cfg(5'd6);
`ifndef LR_NOINV
  always @(*) begin
    if (post) begin
      assert (a_ctrl[0] && !a_ctrl[2] && !a_restart[0]);
      assert (a_e0_clkdiv == D && a_e0_prog == c1[15:0] && a_e0_pinmap == c2[15:0]);
      assert (a_e0_pincfg == (c3[15:0] & 16'hF7FF) && a_e0_shiftcfg == c4[15:0]);
      assert (a_e0_timeout == c5[15:0] && a_e0_trap == c6[14:0]);
      // the input synchroniser: the engine sees the input of two clocks ago
      assert (a_pin_in[IN] == u2);
      assert (a_e0_pc <= 9'd4 && a_e0_delay == 5'd0 && !a_e0_annul);
      assert (a_e0_wake == 6'd0 && a_e0_page == 4'd0 && !a_e0_armed);
      assert (a_freeze[0] == hfz);
      if (!hfz) assert (fq == a_e0_pc);
      assert (hc <= D && a_e0_divcnt == hc && a_e0_div_hit == (hc == D));
      assert (a_e0_tick == htick);
      // OUT follows the program counter; its late flag is clear and both
      // pad registers hold PIN_OUT
      if (a_e0_pc == 9'd1 || a_e0_pc == 9'd2) assert (!a_pin_out[OUT]);
      if (a_e0_pc == 9'd3 || a_e0_pc == 9'd4) assert (a_pin_out[OUT]);
      assert (!a_pin_late[OUT] && a_pil[OUT] == a_pin_out[OUT] && a_pih[OUT] == a_pin_out[OUT]);
      // the monitor: where the engine is while it counts
      if (mph == 2'd1) assert (a_e0_pc == 9'd1 && !u1);
      if (mph == 2'd2 && !nt) assert (a_e0_pc == 9'd1 && !u2);
      if (mph == 2'd2 && nt) assert (a_e0_pc == 9'd2);
      if (mph == 2'd3) assert (a_e0_pc == 9'd3);
      if (mph != 2'd0) assert (age <= 2 * D + 16'd4 + (anyfz ? 16'd63 : 16'd0));
      // the clocks counted so far, against the divider (ticks D+1 apart)
      if (mph == 2'd1) assert (age == 6'd1);
      if (mph == 2'd2 && !anyfz) begin
        if (!nt) assert (age >= 6'd2 && age <= hc + 16'd2);
        else assert (age >= hc + 16'd3 && age <= hc + D + 16'd3);
      end
    end else begin
      assert (mph == 2'd0);
    end
  end
`endif

  // not vacuous: the response is reached after host traffic
  reg busy = 1'b0;
  always @(posedge clk) if (started && bus_we_i) busy <= 1'b1;
  always @(*) cover (busy && mph == 2'd3);
endmodule
