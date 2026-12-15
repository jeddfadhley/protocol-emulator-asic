"""Generate the two-chip timing harness for one program (formal/niall/RULES.md).

    python3 formal/niall/gen.py <job> <out.v> [--drop name,name,...] [--meta out.json]

The harness is formal/ni_uart.v made generic: two whole chips (tt_x/tt_xh,
built by formal/ni_pad.sh), the program's real words (sw/programs) and the
real host configuration writes (pemu.host.config_writes), then a free host
that, on the same clocks in both chips, pushes TX words (each chip its own
value), reads the RX FIFO, or sets/clears flags (the same value). Input
pins are free per chip, except the pins the program's waits read (the same
in both: the timing tool's environment). Nothing about the program's
decisions is assumed.

Assertions are of two kinds, each on its own line and named:
  claim_*  THE CLAIM: both chips have the same pin opportunities on every
           clock, and (with NI_HALF) every pad and output enable of either
           chip changes only in a half clock and on a pin in that one set.
  h_*      helper invariants that make k-induction converge: the state the
           timing depends on agrees. They are proved too (never assumed);
           one that is false from reset is dropped (--drop) and the proof
           retried without it (run.py).
"""
import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "sw"))
sys.path.insert(0, HERE)
from pemu import timing as T                                    # noqa: E402
from pemu.host import EngineConfig, config_writes, ctrl         # noqa: E402
from pemu.model import A_CTRL, R_CRC, R_X, R_Y, engine_base     # noqa: E402
from jobs import job as get_job, load                            # noqa: E402

VARIANT = set(filter(None, os.environ.get("NIALL_VARIANT", "").split(",")))
DATA_REG = {"x": R_X, "y": R_Y, "crc": R_CRC}
TOOL_STATE_IDX = {"x": 1, "y": 2, "crc": 3, "isr": 8}


def tool_cfg(kw, data):
    """The timing tool's Cfg for this exact configuration; data registers are D."""
    e = EngineConfig(**kw)
    c = T.Cfg(autopull=e.autopull, autopush=e.autopush, pull_thresh=e.pull_thresh or 16,
              push_thresh=e.push_thresh or 16, crc_in=e.crc_in, crc_out=e.crc_out, crc_fcs=e.crc_fcs,
              x=e.x, y=e.y, crc=e.crc_init, in_base=e.in_base, out_base=e.out_base,
              out_count=e.out_count, jmp_pin=e.jmp_pin, diff=e.diff, line_en=False)
    for r in data:
        object.__setattr__(c, {"crc": "crc"}.get(r, r), T.D)
    return c


def reachable(prog, cfg):
    """The timing tool's phase-1 state set (timing.analyse), rebuilt here."""
    s0 = T.initial_state(cfg)
    seen, todo, succ = {s0}, [s0], {}
    while todo:
        s = todo.pop()
        inf = T.step_info(prog, cfg, s)
        nxt = [] if inf.kind == "off" else list(inf.succs) + ([inf.trap] if inf.trap else [])
        succ[s] = nxt
        for t in nxt:
            if t not in seen:
                seen.add(t)
                todo.append(t)
    return seen, succ


def clean_pcs(prog, cfg, reg):
    """PCs at which `reg` holds no data in every reachable state, before and
    after the instruction there (so whichever way the RTL's PC register
    lines up with an instruction's delay ticks, the value is data-free)."""
    i = TOOL_STATE_IDX[reg]
    # the tool tracks a register only where a decision can read it
    # (timing._needs); elsewhere it holds a placeholder, so no helper
    live = dict(zip(("crc", "x", "y", "isr"), T._needs(prog, cfg)[2:]))
    if not live[reg]:
        return []
    seen, succ = reachable(prog, cfg)
    bad, pcs = set(), set()
    for s in seen:
        pcs.add(s[0])
        for t in [s] + succ[s]:
            if t[i] == T.D or (isinstance(t[i], str) and "D" in t[i]):
                bad.add(s[0])
    return sorted(p for p in pcs - bad if p < len(prog.code))


def build(job, drop=()):
    J = get_job(job)
    drop = set(drop)
    engines = J["engines"]
    active = [e for e, *_ in engines]
    progs = {e: load(name) for e, name, _, _ in engines}

    # ---- the host script: (addr, value, data tag or None)
    script = list((a, v, None) for a, v in J["pre"])
    for e, name, kw, data in engines:
        base = engine_base(e)
        datareg = {base + DATA_REG[r]: r for r in data}
        for a, v in config_writes(e, progs[e], 0, EngineConfig(**kw)):
            script.append((a, v, f"e{e}.{datareg[a]}" if a in datareg else None))
    script += [(a, v, None) for a, v in J["post"]]
    mask = sum(1 << e for e in active)
    script.append((A_CTRL, ctrl(enable=mask, restart=mask), None))
    n = len(script)
    assert n < 120, n

    env_mask = 0
    for p in J["env_pins"]:
        env_mask |= 1 << p
    # a wait on pins 12-14 reads the line decoders (cut, free per chip): tie their outputs
    tie_line = bool(env_mask & 0x7000)
    ui_env, uio_env = env_mask >> 8 & 0xFF, env_mask & 0xFF

    meta = {"job": job, "engines": [], "script": [[a, v, t] for a, v, t in script], "env_mask": env_mask,
            "data_out": J["data_out"], "dropped": sorted(drop),
            "witness": bool(J.get("witness")), "env_pins": J["env_pins"]}
    for e, name, kw, data in engines:
        c = tool_cfg(kw, data)
        r = T.analyse(progs[e], c)
        meta["engines"].append({"engine": e, "program": name, "config": kw, "data_regs": list(data),
                                "tool_cfg": c.text(), "tool_flagged": r.flagged,
                                "tool_flags": [f.get("why", "") for f in r.flags], "words": len(progs[e].code)})

    # what the programs use (decides the host operations and the helpers)
    def feats(p):
        rx = wait = flag = False
        for w_ in p.code:
            op, dst = w_ >> 13, (w_ >> 5) & 7
            if op == 2 or (op == 4 and not w_ & 0x90):          # IN, PUSH
                rx = True
            if op == 1:                                          # WAIT
                wait = True
                flag |= (w_ >> 5) & 3 == 2
            if op == 7 and dst in (5, 6) and w_ & 8:             # WAKE / SKIP on a flag
                flag = True
            if op == 7 and dst == 3:                             # flag set/clr
                flag = True
        return rx, wait, flag
    F = {e: feats(progs[e]) for e in active}
    uses_rx = {e: F[e][0] for e in active}
    uses_wait = {e: F[e][1] for e in active}
    uses_flags = len(active) > 1 or any(f[2] for f in F.values())
    meta["features"] = {"rx": uses_rx, "wait": uses_wait, "flags": uses_flags}

    L = []          # lines of the module body
    names = {}      # line number (1-based, in the whole file) -> assertion name
    head = []

    def w(s=""):
        L.append(s)

    asserts = []    # (name, verilog statement)

    def A(name, cond, guard=None):
        if name in drop:
            return
        stmt = f"assert ({cond});" if guard is None else f"if ({guard}) assert ({cond});"
        asserts.append((name, stmt))

    # ---- ROMs
    for e in active:
        p = progs[e]
        w(f"function [15:0] rom{e}(input [8:0] a);")
        w("  case (a)")
        for i, word in enumerate(p.code):
            w(f"    9'd{i}: rom{e} = 16'h{word:04x};")
        w(f"    default: rom{e} = 16'he0e0;")
        w("  endcase")
        w("endfunction")
    w(f"localparam SCR_N = {n};")
    w("function [23:0] scr(input [6:0] i);  // {data, addr[6:0], value}")
    w("  case (i)")
    for i, (a, v, t) in enumerate(script):
        w(f"    7'd{i}: scr = {{1'b{int(t is not None)}, 7'h{a:02x}, 16'h{v:04x}}};  // {t or ''}")
    w("    default: scr = 24'h0;")
    w("  endcase")
    w("endfunction")

    # ---- host
    w("  reg [6:0] cyc = 7'd0;")
    w("  `NI_POSEDGE if (cyc != 7'd127) cyc <= cyc + 7'd1;")
    w("  wire rst_n   = cyc != 7'd0;")
    w("  wire in_scr  = cyc >= 7'd1 && cyc <= SCR_N;")
    w("  wire [23:0] sw = scr(cyc - 7'd1);")
    w("  wire started = cyc > SCR_N;")
    w("  wire op_push = started && " + ("hop[0];" if "pushreq" in VARIANT else "hop == 3'd1;"))
    # host operations beyond pushes only where a program reads that state
    rxo = "started" if any(uses_rx.values()) else "1'b0"
    flo = "started" if uses_flags else "1'b0"
    w(f"  wire op_re   = {rxo} && hop == 3'd2;")
    w(f"  wire op_rc   = {rxo} && hop == 3'd3;")
    w(f"  wire op_fset = {flo} && hop == 3'd4;")
    w(f"  wire op_fclr = {flo} && hop == 3'd5;")
    fifo1 = 1 in active
    w("  wire [6:0] fifo_addr = " + ("hsel ? 7'h5F : 7'h4F;" if fifo1 else "7'h4F;"))
    w("  wire        bus_we   = in_scr || op_push || op_fset || op_fclr;")
    w("  wire        bus_re   = op_re;")
    w("  wire        bus_rc   = op_rc;")
    w("  wire        bus_pre  = 1'b0;")
    w("  wire [6:0]  bus_addr = in_scr ? sw[22:16] : op_fset ? 7'h6C : op_fclr ? 7'h6D : fifo_addr;")
    w("  wire        dnow     = (in_scr && sw[23]) || op_push;")
    w("  wire [15:0] wfix     = in_scr ? sw[15:0] : " + ("16'h0011;" if "fix11" in VARIANT else "{8'h00, hval};"))
    if "byte" in VARIANT:   # diagnostic: ni_uart.v's pushes carry a byte, {8'h00, byte}
        w("  wire [15:0] wdata_a  = dnow ? {8'h00, d_a[7:0]} : wfix;")
        w("  wire [15:0] wdata_b  = dnow ? {8'h00, d_b[7:0]} : wfix;")
    else:
        w("  wire [15:0] wdata_a  = dnow ? d_a : wfix;")
        w("  wire [15:0] wdata_b  = dnow ? d_b : wfix;")
    w("  // the pins the program's waits read: the same level in both chips")
    if "noassume" not in VARIANT or env_mask:
      w(f"  always @(*) assume (((ui_a_i ^ ui_b_i) & 8'h{ui_env:02x}) == 8'h00 && ((uio_a_i ^ uio_b_i) & 8'h{uio_env:02x}) == 8'h00);")
    if tie_line:
        w("  always @(*) assume (xf_a_i[147:88] == xf_b_i[147:88]);")
    for e in ([0] if "nofq1" in VARIANT and 1 not in active else range(2)):
        w(f"  reg [8:0] fq{e}_a = 9'd0, fq{e}_b = 9'd0;")
        w(f"  `NI_POSEDGE begin fq{e}_a <= a_fetch{e}; fq{e}_b <= b_fetch{e}; end")
    i1a = "rom1(fq1_a)" if fifo1 else "16'h0000"
    i1b = "rom1(fq1_b)" if fifo1 else "16'h0000"
    w(f"  `NI_CHIP(a, wdata_a, ui_a, uio_a, pram_a, miso_a, rom0(fq0_a), {i1a}, 16'h0000, xf_a)")
    w(f"  `NI_CHIP(b, wdata_b, ui_b, uio_b, pram_b, miso_b, rom0(fq0_b), {i1b}, 16'h0000, xf_b)")

    # ---- the claim
    A("claim_opp_pos", "a_opp_pos == b_opp_pos")
    A("claim_opp_neg", "a_opp_neg == b_opp_neg")
    A("claim_opp_oe", "a_opp_oe == b_opp_oe")
    # ---- helpers. The core is exactly formal/ni_uart.v's set (the proof known to
    # close at k = 6); a program that uses the RX FIFO, waits or flags adds the
    # state those read. Extra state that is not inductive makes induction fail
    # (smoke run 48849550139: PIN_LATE, an idle engine's FIFO level).
    A("h_ctrl", "a_ctrl == b_ctrl && a_restart == b_restart && a_step == b_step")
    A("h_no_e2", "!a_ctrl2 && a_step[2] == 1'b0 && a_bank == 2'b00"
      + ("" if 1 in active else " && !a_ctrl[1] && a_step[1] == 1'b0"))
    A("h_ctrl2", "a_ctrl2 == b_ctrl2 && a_bank == b_bank && a_imem_sel == b_imem_sel && a_freeze == b_freeze")
    A("h_dma", "a_dma0 == 16'h0 && b_dma0 == 16'h0 && a_dma1 == 16'h0 && b_dma1 == 16'h0")
    if uses_flags:
        A("h_flags", "a_flags == b_flags")
    if env_mask:
        A("h_env_pins", f"((a_pin_in ^ b_pin_in) & 16'h{env_mask:04x}) == 16'h0")
        if "fu2" in VARIANT:
            # follow-up 2: the stages in front of pin_in on the environment pins (the
            # harness's input register and the core's first synchronizer flop)
            A("h_env_in", f"((ui_a ^ ui_b) & 8'h{ui_env:02x}) == 8'h00 && ((uio_a ^ uio_b) & 8'h{uio_env:02x}) == 8'h00")
            A("h_env_sync1", f"((a_sync1 ^ b_sync1) & 16'h{env_mask:04x}) == 16'h0")
    A("h_pages", "a_e0_page == b_e0_page && a_e1_page == b_e1_page && a_e2_page == b_e2_page")
    ACT = ("clkdiv prog pinmap pincfg shiftcfg timeout fetch pc delay tick divcnt div_hit time_cnt to_cnt "
           "stalled wake annul trap done jump osr_cnt tx_count out_mask oe_mask").split()
    IDLE = "tick delay pc clkdiv divcnt div_hit pincfg pinmap prog annul wake shiftcfg".split()
    for e in range(3):
        if e in active:
            names_ = ACT + (["rx_count", "isr_cnt"] if uses_rx[e] else []) + \
                (["armed", "edge_lvl", "edge_sel"] if uses_wait[e] else [])
            for s in names_:
                if s == "fetch":
                    A(f"h_e{e}_fetch", f"a_fetch{e} == b_fetch{e} && fq{e}_a == fq{e}_b")
                else:
                    A(f"h_e{e}_{s}", f"a_e{e}_{s} == b_e{e}_{s}")
            A(f"h_e{e}_jump_addr", f"a_e{e}_jump_addr == b_e{e}_jump_addr", f"a_e{e}_jump")
            A(f"h_ev{e}", f"a_ev{e} == b_ev{e}")
            A(f"h_cn{e}", f"a_e{e}_annul == a_cn{e} && b_e{e}_annul == b_cn{e}")
            if "fu2" in VARIANT and uses_rx[e]:
                # follow-up 2: the RX snapshot flag (pe_engine pop_armed). A host commit pops
                # the RX FIFO only where it is set, so without it rx_count is not inductive.
                A(f"h_e{e}_pop_armed", f"a_e{e}_pop_armed == b_e{e}_pop_armed")
        else:
            for s in IDLE:
                A(f"h_e{e}_{s}", f"a_e{e}_{s} == b_e{e}_{s}")
    clean = {}
    for e, name, kw, data in engines:
        c = tool_cfg(kw, data)
        live = dict(zip(("crc", "x", "y", "isr"), T._needs(progs[e], c)[2:]))
        for reg in ("x", "y", "crc", "isr"):
            if "fu2" in VARIANT and reg != "isr" and reg not in data and not live[reg]:
                # follow-up 2: a register no decision reads directly can still reach one
                # through a move (vga_sync: mov y, crc; jmp y--). Not data by the
                # configuration, so assert it equal everywhere (dropped if false).
                A(f"h_e{e}_{reg}_eq", f"a_e{e}_{reg} == b_e{e}_{reg}")
            pcs = clean_pcs(progs[e], c, reg)
            clean[f"e{e}.{reg}"] = pcs
            if pcs and set(pcs) >= set(range(len(progs[e].code))):
                # data-free at every word: one unconditional equality, as ni_uart.v's X
                A(f"h_e{e}_{reg}", f"a_e{e}_{reg} == b_e{e}_{reg}")
                continue
            for p in pcs:
                A(f"h_e{e}_{reg}_pc{p}", f"a_e{e}_{reg} == b_e{e}_{reg}", f"a_e{e}_pc == 9'd{p}")
    meta["clean_pcs"] = clean

    # ---- the file
    out = []
    out.append("// GENERATED by formal/niall/gen.py: do not edit. See formal/niall/RULES.md.")
    out.append(f"// job {job}: " + ", ".join(f"engine {e} {nm}" for e, nm, _, _ in engines))
    out.append("`default_nettype none")
    if "fu2" in VARIANT:
        out.append("`define NI_FU2")
    out.append('`include "ni_pad_chip.vh"')
    out.append("module ni_prog (")
    out.append("    input wire        clk_in,")
    out.append("    input wire [2:0]  hop_i,    // host op this clock, same in both: 1 push, 2 RX read, 3 RX commit, 4/5 flag set/clr")
    out.append("    input wire        hsel_i,   // which engine's FIFO port (engine 1 when 1, if it runs)")
    out.append("    input wire [7:0]  hval_i,   // flag set/clr value, same in both")
    out.append("    input wire [15:0] d_a_i,    // data: TX words and data registers, per chip")
    out.append("    input wire [15:0] d_b_i,")
    out.append("    input wire [7:0]  ui_a_i, ui_b_i, uio_a_i, uio_b_i,")
    out.append("    input wire [15:0] pram_a_i, pram_b_i,")
    out.append("    input wire        miso_a_i, miso_b_i,")
    out.append("    input wire [`NI_XW-1:0] xf_a_i, xf_b_i")
    out.append(");")
    out.append("`ifdef NI_HALF")
    out.append("  reg clk = 1'b0;")
    out.append("  always @($global_clock) clk <= !clk;")
    out.append("`define NI_IN(N, W) reg [W-1:0] N; always @($global_clock) if (!clk) N <= N``_i;")
    out.append("`else")
    out.append("  wire clk = clk_in;")
    out.append("`define NI_IN(N, W) wire [W-1:0] N = N``_i;")
    out.append("`endif")
    for nm, wd in [("hop", 3), ("hsel", 1), ("hval", 8), ("d_a", 16), ("d_b", 16), ("ui_a", 8), ("ui_b", 8),
                   ("uio_a", 8), ("uio_b", 8), ("pram_a", 16), ("pram_b", 16), ("miso_a", 1), ("miso_b", 1),
                   ("xf_a", "`NI_XW"), ("xf_b", "`NI_XW")]:
        out.append(f"  `NI_IN({nm}, {wd})")
    out += L
    out.append("  always @(*) begin")
    out.append("    if (rst_n) begin")
    for name, stmt in asserts:
        names[len(out) + 1] = name
        out.append(f"      {stmt}  // {name}")
    out.append("    end")
    out.append("  end")
    # the pad claim (ni_pad_chip.vh NI_PAD_CLAIM, one named assertion per line)
    out.append("`ifdef NI_HALF")
    out.append("  reg [15:0] opp_pos_q, opp_neg_q, opp_oe_q;")
    out.append("  `NI_POSEDGE begin opp_pos_q <= a_opp_pos; opp_neg_q <= a_opp_neg; opp_oe_q <= a_opp_oe; end")
    out.append("  reg [14:0] pad_a_q, pad_b_q;")
    out.append("  reg [7:0]  oe_a_q, oe_b_q;")
    out.append("  reg [1:0]  f_half = 2'd0;")
    out.append("  always @($global_clock) begin")
    out.append("    pad_a_q <= a_pad; pad_b_q <= b_pad; oe_a_q <= a_uoe; oe_b_q <= b_uoe;")
    out.append("    if (f_half != 2'd3) f_half <= f_half + 2'd1;")
    out.append("  end")
    out.append("  wire [14:0] chg_a  = (a_pad ^ pad_a_q) & {7'h7f, a_uoe & oe_a_q};")
    out.append("  wire [14:0] chg_b  = (b_pad ^ pad_b_q) & {7'h7f, b_uoe & oe_b_q};")
    out.append("  wire [7:0]  chg_oe = (a_uoe ^ oe_a_q) | (b_uoe ^ oe_b_q);")
    out.append("  always @(*) begin")
    out.append("    if (f_half >= 2'd2) begin")
    out.append("      if (clk) begin")
    pad = [("claim_pad_rise", "((chg_a | chg_b) & ~opp_pos_q[14:0]) == 15'h0"),
           ("claim_oe_rise", "(chg_oe & ~opp_oe_q[7:0]) == 8'h0")]
    pad2 = [("claim_pad_fall", "((chg_a | chg_b) & ~opp_neg_q[14:0]) == 15'h0"),
            ("claim_oe_fall", "chg_oe == 8'h0"),
            ("h_pin_neg", "a_pin_neg == a_pin_out && b_pin_neg == b_pin_out")]
    for name, c in pad:
        if name not in drop:
            names[len(out) + 1] = name
            out.append(f"        assert ({c});  // {name}")
    out.append("      end else begin")
    for name, c in pad2:
        if name not in drop:
            names[len(out) + 1] = name
            out.append(f"        assert ({c});  // {name}")
    out.append("      end")
    out.append("    end")
    out.append("  end")
    out.append("`endif")
    # reachability covers (one step per clock), not part of the verdict
    out.append("`ifdef NI_COVER")
    out.append("  reg [14:0] pq_a = 15'h0;")
    out.append("  reg st_q = 1'b0;")
    out.append("  `NI_POSEDGE begin pq_a <= a_pad; st_q <= started; end")
    out.append("  always @(*) cover (st_q && a_pad != pq_a);   // the program moves a pad")
    if J["data_out"]:
        out.append("  always @(*) cover (started && a_pad != b_pad); // data reaches a pad")
    out.append("`endif")
    out.append("endmodule")
    meta["assert_lines"] = names
    return "\n".join(out) + "\n", meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("out")
    ap.add_argument("--drop", default="")
    ap.add_argument("--meta")
    a = ap.parse_args()
    text, meta = build(a.job, [d for d in a.drop.split(",") if d])
    with open(a.out, "w") as f:
        f.write(text)
    meta["sha256"] = hashlib.sha256(text.encode()).hexdigest()
    if a.meta:
        with open(a.meta, "w") as f:
            json.dump(meta, f, indent=1)
    helpers = sum(1 for v in meta["assert_lines"].values() if v.startswith("h_"))
    print(f"{a.job}: {len(meta['script'])} host writes, {helpers} helper and "
          f"{len(meta['assert_lines']) - helpers} claim assertions, tool: "
          + "; ".join(f"{x['program']} {'FLAGGED' if x['tool_flagged'] else 'not flagged'}" for x in meta["engines"])
          + f" -> {a.out} (sha256 {meta['sha256'][:12]})")


if __name__ == "__main__":
    main()
