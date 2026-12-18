/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The taint rule of Theorem T (formal/oblivious-all/rule.vh, included
// unchanged) as a module, so the chip-level harness (ni_chip.v) can apply it
// to each of the three engines with that engine's own taint set and
// configuration. rule.vh reads the names below from its enclosing scope.
//   rule_ok  the word passes the rule (rule.vh)
//   wake_ok  an armed WAKE condition code wk[3:0] reads no data and no
//            register in T (rule.vh's tcc; a helper invariant, asserted)
module ni_rule (
    input  wire [15:0] instr,
    input  wire        tx,
    input  wire        ty,
    input  wire        tcrc,
    input  wire        tisr,
    input  wire [15:0] envmask,
    input  wire [15:0] fbmask,
    input  wire [15:0] r_sc,
    input  wire [15:0] r_pm,
    input  wire [15:0] r_pcf,
    input  wire [3:0]  wk,
    output wire        ok,
    output wire        wake_ok
);
`include "rule.vh"
  assign ok = rule_ok;
  assign wake_ok = !tcc(wk);
endmodule
