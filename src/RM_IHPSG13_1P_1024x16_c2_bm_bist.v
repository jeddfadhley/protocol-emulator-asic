/*
 * Port-only blackbox for the IHP 1024x16 SRAM macro (v5).
 * SPDX-License-Identifier: Apache-2.0
 *
 * Synthesis and lint read this declaration; the macro itself comes from
 * macro/RM_IHPSG13_1P_1024x16_c2_bm_bist/ through the MACROS block of
 * src/config.json, and simulation uses the vendored model there (test/Makefile,
 * gate level). The ports are those of that model. No body: with one, synthesis
 * would build the memory out of flip-flops.
 */

`default_nettype none

/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off UNDRIVEN */
(* blackbox *)
module RM_IHPSG13_1P_1024x16_c2_bm_bist (
    input  wire        A_CLK,
    input  wire        A_MEN,
    input  wire        A_WEN,
    input  wire        A_REN,
    input  wire [9:0]  A_ADDR,
    input  wire [15:0] A_DIN,
    input  wire        A_DLY,
    output wire [15:0] A_DOUT,
    input  wire [15:0] A_BM,
    input  wire        A_BIST_CLK,
    input  wire        A_BIST_EN,
    input  wire        A_BIST_MEN,
    input  wire        A_BIST_WEN,
    input  wire        A_BIST_REN,
    input  wire [9:0]  A_BIST_ADDR,
    input  wire [15:0] A_BIST_DIN,
    input  wire [15:0] A_BIST_BM
);
endmodule
/* verilator lint_on UNDRIVEN */
/* verilator lint_on UNUSEDSIGNAL */
