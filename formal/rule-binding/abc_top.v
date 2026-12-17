// The miter for ABC: bad = 1 exactly when rule.vh and obl_word.v disagree.
`default_nettype none
module abc_top (
    input wire [15:0] instr, input wire tx, ty, tcrc, tisr,
    input wire [15:0] envmask, fbmask, r_sc, r_pm, r_pcf,
    output wire bad
);
  wire ok;
  miter m (.instr(instr), .tx(tx), .ty(ty), .tcrc(tcrc), .tisr(tisr), .envmask(envmask),
           .fbmask(fbmask), .r_sc(r_sc), .r_pm(r_pm), .r_pcf(r_pcf), .ok(ok));
  assign bad = !ok;
endmodule
