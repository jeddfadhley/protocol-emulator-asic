/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// PEMU: a programmable protocol emulator. Two engines run firmware that
// drives and samples pins with cycle-exact timing. A host loads programs
// and moves data over SPI. See docs/isa.md.
//
// Pins:
//   uio[7:0]   engine pins 0-7 (bidirectional)
//   uo_out[6:0] engine pins 8-14 (outputs)
//   ui_in[7:0]  engine pins 8-15 (inputs)
//   ui_in[4] host CS_N, ui_in[5] host SCK, ui_in[6] host MOSI, uo_out[7] host MISO
// Chip art: four Metal4 picture panels (an emu; art/emu.py, macros/).
// They have no pins and no circuit: they only reserve their place.
(* blackbox *) (* keep *) module pemu_art_0 (); endmodule
(* blackbox *) (* keep *) module pemu_art_1 (); endmodule
(* blackbox *) (* keep *) module pemu_art_2 (); endmodule
(* blackbox *) (* keep *) module pemu_art_3 (); endmodule

module tt_um_jeddfadhley_protocol_emu (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
    input  wire       ena,      // always 1 when the design is powered, so you can ignore it
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

  wire        bus_we, bus_re, bus_rc, bus_pre, bus_we_d;
  wire [6:0]  bus_addr, bus_addr_d;
  wire [67:0] bus_dec;  // `HD_W (src/pe_core.v)
  wire [15:0] bus_wdata, bus_rdata;
  wire [15:0] pin_out, pin_pad, pin_oe;
  wire        miso;

  pe_spi u_spi (
      .clk      (clk),
      .rst_n    (rst_n),
      .cs_n_in  (ui_in[4]),
      .sck_in   (ui_in[5]),
      .mosi_in  (ui_in[6]),
      .miso     (miso),
      .bus_we   (bus_we),
      .bus_re   (bus_re),
      .bus_pre  (bus_pre),
      .bus_rc   (bus_rc),
      .bus_addr (bus_addr),
      .bus_wdata(bus_wdata),
      .bus_rdata(bus_rdata),
      .bus_we_d (bus_we_d),
      .bus_addr_d(bus_addr_d)
  );

  // v5-speed: the host bus decode, registered in step with bus_we/bus_addr
  // (equal to their decode in every clock: formal/hostdec.v). The pad-level
  // proofs (formal/ni_pad.sh) cut the bus at the SPI slave's outputs and
  // define PEMU_HOSTDEC_COMB, which decodes those outputs directly instead.
`ifdef PEMU_HOSTDEC_COMB
  pe_hostdec #(.REG(0)) u_dec (.clk(clk), .we(bus_we), .addr(bus_addr), .dec(bus_dec));
  wire _unused_d = &{1'b0, bus_we_d, bus_addr_d};
`else
  pe_hostdec #(.REG(1)) u_dec (.clk(clk), .we(bus_we_d), .addr(bus_addr_d), .dec(bus_dec));
`endif

  pe_core u_core (
      .clk      (clk),
      .rst_n    (rst_n),
      .pins_ext ({ui_in, uio_in}),
      .pin_out  (pin_out),
      .pin_pad  (pin_pad),
      .pin_oe   (pin_oe),
      .bus_we   (bus_we),
      .bus_re   (bus_re),
      .bus_pre  (bus_pre),
      .bus_rc   (bus_rc),
      .bus_addr (bus_addr),
      .bus_wdata(bus_wdata),
      .bus_rdata(bus_rdata),
      .bus_dec  (bus_dec)
  );

  assign uo_out  = {miso, pin_pad[14:8]};
  assign uio_out = pin_pad[7:0];
  assign uio_oe  = pin_oe[7:0];

  wire _unused = &{ena, pin_out, pin_pad[15], pin_oe[15:8], 1'b0};

  // the art panels (see top of file); not on the FPGA board, which has no layout
`ifndef PEMU_LUTRAM
  (* keep *) pemu_art_0 art0 ();
  (* keep *) pemu_art_1 art1 ();
  (* keep *) pemu_art_2 art2 ();
  (* keep *) pemu_art_3 art3 ();
`endif

endmodule
