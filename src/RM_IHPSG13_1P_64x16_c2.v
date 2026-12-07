/*
 * Port-only blackbox for the IHP 64x16 SRAM macro (ENGINE-LITE trial).
 * SPDX-License-Identifier: Apache-2.0
 *
 * As src/RM_IHPSG13_1P_512x16_c2_bm_bist.v: synthesis and lint read this
 * declaration; the macro comes from macro/RM_IHPSG13_1P_64x16_c2/ through the
 * MACROS block of src/config.json. No bit mask, no BIST pins.
 */

`default_nettype none

/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off UNDRIVEN */
(* blackbox *)
module RM_IHPSG13_1P_64x16_c2 (
    input  wire        A_CLK,
    input  wire        A_MEN,
    input  wire        A_WEN,
    input  wire        A_REN,
    input  wire [5:0]  A_ADDR,
    input  wire [15:0] A_DIN,
    input  wire        A_DLY,
    output wire [15:0] A_DOUT
);
endmodule
/* verilator lint_on UNDRIVEN */
/* verilator lint_on UNUSEDSIGNAL */
