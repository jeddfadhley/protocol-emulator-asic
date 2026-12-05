/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// PEMU on a Sipeed Tang Nano 20K (Gowin GW2AR-LV18QN88C8/I7).
//
// Built in CI with the open-source tools (Yosys, nextpnr-himbaechel,
// Apicula's gowin_pack); NOT yet tested on a real board. The PC talks to
// PEMU through the board's USB-C port (the BL616 chip's serial channel,
// 1,000,000 baud 8N1); see docs/fpga.md.
//
//   PEMU pin  chip signal   Tang Nano 20K header pin (= FPGA pin number)
//   0-7       uio[0..7]     27 28 29 30 31 73 74 75 (bidirectional, pull-ups)
//   8-14      uo_out[0..6]  41 42 48 49 51 54 55    (outputs)
//   in 8-11   ui_in[0..3]   56 71 72 76
//   in 15     ui_in[7]      77
//   LED0-4    levels of PEMU pins 0-4 (lit = high), LED5 = UART activity
//   S1        reset (pin 88)
//
// Clock: the board has a 27 MHz oscillator, and 50 MHz is not reachable
// exactly from it (27 MHz x 50 / 27 would put 1 MHz into the PLL's phase
// detector, below its 3 MHz minimum). The PLL makes 27 x 13 / 7 = 50.14 MHz instead: 0.29 % fast,
// fine for UART, I2C, SPI, USB, VGA and music, but outside 10BASE-T's
// 0.01 % (many Ethernet receivers accept it anyway). nextpnr's estimate is
// 49-53 MHz depending on the placement seed, so timing at 50.14 MHz is met
// with little margin (see the Makefile). Build with
// `make NO_PLL=1` to run PEMU straight from 27 MHz instead (every protocol
// then runs at 0.54 times its speed; the PC tool warns).
module pemu_tangnano20k (
    input  wire       clk,        // 27 MHz, pin 4
    input  wire       s1,         // button S1: reset, active high
    input  wire       uart_rx,    // from the PC (BL616), pin 70
    output wire       uart_tx,    // to the PC, pin 69
    inout  wire [7:0] uio,
    output wire [6:0] uo,
    input  wire [4:0] ui,         // ui_in[0..3], ui_in[7]
    output wire [5:0] led_n       // active low
);

`ifdef PEMU_NO_PLL
  localparam integer CLK_HZ = 27_000_000;
  wire pemu_clk   = clk;
  wire pll_locked = 1'b1;
`else
  localparam integer CLK_HZ = 50_142_857;   // 27 MHz x 13 / 7 (VCO 802 MHz)
  wire pemu_clk, pll_locked;

  rPLL #(
      .DEVICE   ("GW2AR-18C"),
      .FCLKIN   ("27"),
      .IDIV_SEL (6),     // / 7  -> 3.86 MHz into the phase detector
      .FBDIV_SEL(12),    // x 13 -> 50.14 MHz
      .ODIV_SEL (16)     // VCO = 50.14 x 16 = 802 MHz
  ) u_pll (
      .CLKIN(clk), .CLKFB(1'b0), .RESET(1'b0), .RESET_P(1'b0),
      .FBDSEL(6'd0), .IDSEL(6'd0), .ODSEL(6'd0), .PSDA(4'd0), .DUTYDA(4'd0), .FDLY(4'd0),
      .CLKOUT(pemu_clk), .LOCK(pll_locked), .CLKOUTP(), .CLKOUTD(), .CLKOUTD3()
  );
`endif

  // ---------------- PEMU + bridge ----------------
  wire [7:0] uio_out, uio_oe, uo_out;
  wire       uart_activity;

  pemu_fpga_top #(
      .CLK_HZ(CLK_HZ),
      .BAUD  (1_000_000)
  ) u_top (
      .clk          (pemu_clk),
      .rst_n_in     (pll_locked & ~s1),
      .uart_rx      (uart_rx),
      .uart_tx      (uart_tx),
      .uart_activity(uart_activity),
      .ui_ext       ({ui[4], 3'b111, ui[3:0]}),
      .uo_out       (uo_out),
      .uio_in       (uio),
      .uio_out      (uio_out),
      .uio_oe       (uio_oe)
  );

  // Tristate pins: Yosys turns these into Gowin I/O buffers.
  genvar i;
  generate
    for (i = 0; i < 8; i = i + 1) begin : g_uio
      assign uio[i] = uio_oe[i] ? uio_out[i] : 1'bz;
    end
  endgenerate

  assign uo = uo_out[6:0];

  // ---------------- LEDs ----------------
  reg [20:0] blink = 21'd0;   // ~40 ms after each UART byte
  always @(posedge pemu_clk) begin
    if (uart_activity)   blink <= 21'h1FFFFF;
    else if (blink != 0) blink <= blink - 21'd1;
  end

  assign led_n[4:0] = ~uio[4:0];    // LED lit = pin high, as on the Basys 3
  assign led_n[5]   = ~(blink != 0);

endmodule
