/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// PEMU on a Radiona ULX3S (Lattice ECP5, LFE5U-12F/25F/45F/85F).
//
// Built in CI with the open-source tools (Yosys, nextpnr-ecp5, ecppack);
// NOT yet tested on a real board. The PC talks to PEMU through the board's
// USB port "US1" (FTDI FT231X serial, 1,000,000 baud 8N1), exactly as on the
// Basys 3; see docs/fpga.md.
//
//   PEMU pin  chip signal   ULX3S (names as in the ULX3S .lpf file)
//   0-7       uio[0..7]     gp[0..7]   (bidirectional, pull-ups)
//   8-14      uo_out[0..6]  gn[0..6]   (outputs)
//   in 8      ui_in[0]      gp[8]      (single-ended: no Ethernet receive)
//   in 9-11   ui_in[1..3]   gp[9], gp[10], gn[8]
//   in 15     ui_in[7]      gn[9]
//   led[6:0]  levels of PEMU pins 0-6, led[7] = UART activity
//   FIRE1     reset (btn[1])
//
// Clock: PEMU runs straight from the 25 MHz oscillator, at HALF its normal
// speed. The ECP5 is too slow for 50 MHz: nextpnr estimates about 31-33 MHz
// for this design on the -6 speed grade the ULX3S uses (about 41 MHz on -8),
// (the Basys 3's Artix-7 has 6-input LUTs and a faster fabric; the ECP5 has
// 4-input LUTs). At 25 MHz every protocol speed is exactly half
// (UART 115200 becomes 57600, and so on); Ethernet, USB, VGA and the music
// pitch do not work. The PC tool reads the clock from the bridge and warns.
// `make PLL50=1` builds the 25 -> 50 MHz PLL version anyway (it fails
// nextpnr's timing check; for a faster ECP5 or for experiments).
module pemu_ulx3s (
    input  wire       clk_25mhz,
    input  wire [1:1] btn,        // FIRE1: reset, active high
    input  wire       ftdi_txd,   // UART from the PC (the FTDI chip's TXD)
    output wire       ftdi_rxd,   // UART to the PC
    inout  wire [7:0] gp,         // gp[7:0]: PEMU pins 0-7
    output wire [6:0] gn,         // gn[6:0]: PEMU pins 8-14
    input  wire [10:8] gp_in,     // gp[8..10] (named gp_in here; see ulx3s.lpf)
    input  wire [9:8]  gn_in,     // gn[8..9]
    output wire [7:0] led
);

`ifdef PEMU_ULX3S_PLL50
  // ---------------- 25 MHz -> 50 MHz (VCO 600 MHz; from ecppll -i 25 -o 50) ----------------
  localparam integer CLK_HZ = 50_000_000;
  wire clk, pll_locked;

  (* FREQUENCY_PIN_CLKI = "25" *)
  (* FREQUENCY_PIN_CLKOP = "50" *)
  (* ICP_CURRENT = "12" *) (* LPF_RESISTOR = "8" *)
  (* MFG_ENABLE_FILTEROPAMP = "1" *) (* MFG_GMCREF_SEL = "2" *)
  EHXPLLL #(
      .PLLRST_ENA      ("DISABLED"),
      .INTFB_WAKE      ("DISABLED"),
      .STDBY_ENABLE    ("DISABLED"),
      .DPHASE_SOURCE   ("DISABLED"),
      .OUTDIVIDER_MUXA ("DIVA"),
      .OUTDIVIDER_MUXB ("DIVB"),
      .OUTDIVIDER_MUXC ("DIVC"),
      .OUTDIVIDER_MUXD ("DIVD"),
      .CLKI_DIV        (1),
      .CLKOP_ENABLE    ("ENABLED"),
      .CLKOP_DIV       (12),
      .CLKOP_CPHASE    (5),
      .CLKOP_FPHASE    (0),
      .FEEDBK_PATH     ("CLKOP"),
      .CLKFB_DIV       (2)
  ) u_pll (
      .RST(1'b0), .STDBY(1'b0), .CLKI(clk_25mhz), .CLKOP(clk), .CLKFB(clk),
      .CLKINTFB(), .PHASESEL0(1'b0), .PHASESEL1(1'b0), .PHASEDIR(1'b1),
      .PHASESTEP(1'b1), .PHASELOADREG(1'b1), .PLLWAKESYNC(1'b0), .ENCLKOP(1'b0),
      .LOCK(pll_locked)
  );
`else
  localparam integer CLK_HZ = 25_000_000;
  wire clk        = clk_25mhz;
  wire pll_locked = 1'b1;
`endif

  // ---------------- PEMU + bridge ----------------
  wire [7:0] uio_out, uio_oe, uo_out;
  wire       uart_activity;

  pemu_fpga_top #(
      .CLK_HZ(CLK_HZ),
      .BAUD  (1_000_000)
  ) u_top (
      .clk          (clk),
      .rst_n_in     (pll_locked & ~btn[1]),
      .uart_rx      (ftdi_txd),
      .uart_tx      (ftdi_rxd),
      .uart_activity(uart_activity),
      .ui_ext       ({gn_in[9], 3'b111, gn_in[8], gp_in[10], gp_in[9], gp_in[8]}),
      .uo_out       (uo_out),
      .uio_in       (gp),
      .uio_out      (uio_out),
      .uio_oe       (uio_oe)
  );

  // Tristate pins: Yosys turns these into ECP5 I/O buffers.
  genvar i;
  generate
    for (i = 0; i < 8; i = i + 1) begin : g_uio
      assign gp[i] = uio_oe[i] ? uio_out[i] : 1'bz;
    end
  endgenerate

  assign gn = uo_out[6:0];

  // ---------------- LEDs ----------------
  reg [20:0] blink = 21'd0;   // ~40 ms after each UART byte
  always @(posedge clk) begin
    if (uart_activity)   blink <= 21'h1FFFFF;
    else if (blink != 0) blink <= blink - 21'd1;
  end

  assign led[6:0] = gp[6:0];
  assign led[7]   = blink != 0;

endmodule
