/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// Step B4: each output of obl_word.v depends only on the inputs enumerate.py
// varies for it (SAT, every input). Two copies share the word; the inputs
// in the "used" list of an output are shared, every other input is free in
// each copy separately.
//   closed            w, T, crc_in, crc_out
//   flag              w, T
//   mac, is_wait      w
//   wreads            w, in_base
//   fed               w, T, out_base, out_count, diff
module indep (
    input  wire [15:0] w,
    input  wire [3:0]  ta, tb,                 // {tisr, tcrc, ty, tx}
    input  wire        cia, cib, coa, cob, da, db,
    input  wire [3:0]  iba, ibb, oba, obb, oca, ocb,
    output wire        ok
);
  wire ca, cb, fa, fb, ma, mb, wa, wb;
  wire [15:0] ra, rb, ea, eb;
  obl_word a (.w(w), .tx(ta[0]), .ty(ta[1]), .tcrc(ta[2]), .tisr(ta[3]), .ci(cia), .co(coa),
              .ib(iba), .ob(oba), .oc(oca), .diff(da),
              .closed(ca), .flag(fa), .mac(ma), .is_wait(wa), .wreads(ra), .fed(ea));
  obl_word b (.w(w), .tx(tb[0]), .ty(tb[1]), .tcrc(tb[2]), .tisr(tb[3]), .ci(cib), .co(cob),
              .ib(ibb), .ob(obb), .oc(ocb), .diff(db),
              .closed(cb), .flag(fb), .mac(mb), .is_wait(wb), .wreads(rb), .fed(eb));
  wire sT = (ta == tb), sC = (cia == cib) && (coa == cob), sI = (iba == ibb),
       sP = (oba == obb) && (oca == ocb) && (da == db);
  assign ok = (!(sT && sC) || ca == cb)
           && (!sT || fa == fb)
           && (ma == mb) && (wa == wb)
           && (!sI || ra == rb)
           && (!(sT && sP) || ea == eb);
endmodule
