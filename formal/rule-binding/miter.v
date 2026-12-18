/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// Step B4, the SAT half. For EVERY value of every input of the proved rule
// (formal/oblivious-all/rule.vh, through formal/oblivious-chip/ni_rule.v,
// both unchanged): the word, the taint set, envmask, fbmask and all 48 bits
// of SHIFT, PINMAP and PINCFG,
//
//   rule_ok == !mac && closed && !flag
//              && (!is_wait || wait pin in envmask)
//              && (fed & envmask & fbmask) == 0
//
// where the right-hand side is obl_word.v (oblivious.py per word) with the
// configuration fields read from the same registers the rule reads:
// crc_in = SHIFT[12], crc_out = SHIFT[13], out_base = PINMAP[3:0],
// in_base = PINMAP[15:12], out_count = PINCFG[3:0], diff = PINCFG[10].
// `ok` must be 1 for every input (yosys sat -prove; ABC iprove).
module miter (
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
    output wire        ok
);
  wire rule_ok, wake_ok_unused;
  ni_rule u_rule (
      .instr(instr), .tx(tx), .ty(ty), .tcrc(tcrc), .tisr(tisr),
      .envmask(envmask), .fbmask(fbmask), .r_sc(r_sc), .r_pm(r_pm), .r_pcf(r_pcf),
      .wk(4'd0), .ok(rule_ok), .wake_ok(wake_ok_unused));

  wire closed, flag, mac, is_wait;
  wire [15:0] wreads, fed;
  obl_word u_obl (
      .w(instr), .tx(tx), .ty(ty), .tcrc(tcrc), .tisr(tisr),
      .ci(r_sc[12]), .co(r_sc[13]), .ib(r_pm[15:12]), .ob(r_pm[3:0]),
      .oc(r_pcf[3:0]), .diff(r_pcf[10]),
      .closed(closed), .flag(flag), .mac(mac), .is_wait(is_wait),
      .wreads(wreads), .fed(fed));

  wire spec = !mac && closed && !flag
              && (!is_wait || (wreads & ~envmask) == 16'h0000)
              && ((fed & envmask & fbmask) == 16'h0000);
  assign ok = (rule_ok == spec);
endmodule
