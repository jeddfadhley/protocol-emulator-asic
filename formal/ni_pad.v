/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// v5 1b: SCAFFOLD of the pad-level timing non-interference miter (two copies
// of the whole chip, tt_um_jeddfadhley_protocol_emu, in lockstep).
//
// The theorem to prove here (docs/v5-plan.md, Proofs): with the same host
// SPI traffic (so the same instruction memories and configuration) and the
// same reset, the dedicated outputs uo_out[6:0], uio_out and uio_oe have the
// same timing whatever the data: packet RAM contents, FIFO contents and the
// data pins are free per copy. A pin-level proof for v4 is being finished
// on main (formal/ni_pad*.v); when it lands it replaces the body below and
// keeps this interface. Until then this file only has to elaborate
// (formal/ni_pad.sh) so later stages keep the top-level ports stable.
//
// With FORMAL, pe_sram is the abstract one-word memory, which already
// returns free data per copy for every word it does not track.
module ni_pad (
    input wire       clk,
    input wire       rst_n,
    input wire [2:0] spi,       // ui_in[6:4]: CS_N, SCK, MOSI, shared
    input wire       strap,     // ui_in[7] during reset, shared
    input wire [3:0] in_a,      // ui_in[3:0], free per copy
    input wire [3:0] in_b,
    input wire [7:0] uio_a,     // uio_in, free per copy
    input wire [7:0] uio_b
);

  wire [7:0] uo_a, uo_b, uio_out_a, uio_out_b, uio_oe_a, uio_oe_b;

  tt_um_jeddfadhley_protocol_emu u_a (
      .ui_in({strap, spi, in_a}), .uo_out(uo_a), .uio_in(uio_a), .uio_out(uio_out_a),
      .uio_oe(uio_oe_a), .ena(1'b1), .clk(clk), .rst_n(rst_n));
  tt_um_jeddfadhley_protocol_emu u_b (
      .ui_in({strap, spi, in_b}), .uo_out(uo_b), .uio_in(uio_b), .uio_out(uio_out_b),
      .uio_oe(uio_oe_b), .ena(1'b1), .clk(clk), .rst_n(rst_n));

  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) if (!f_past_valid) assume (!rst_n);

`ifdef NI_PAD_PROOF
  // TODO(port from main): program class assumptions (straight-line, no
  // WAIT on data pins), IMEM equality between the copies, then:
  always @(*) if (f_past_valid && rst_n) begin
    assert (uio_oe_a == uio_oe_b);
  end
`endif

endmodule
