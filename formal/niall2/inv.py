"""The added helper invariants, per job. Each is (name, condition, guard or None);
names start h_n2_. They are asserted in the harness, never assumed, so each is
part of what a PASS proves, and one that is false from reset shows as a base-case
failure (run.py then drops it and lists it).

  h_n2_e<E>_pop_armed   the RX FIFO's read-snapshot flag agrees (programs that use the RX FIFO)
  h_n2_idle             no engine is enabled before the host script's last write (the start)
  h_n2_e<E>_idle_pc     and until then an engine that will run has PC 0
  h_n2_e<E>_cfg_<reg>   once the script has written a configuration register it holds that value
  h_n2_e<E>_no_page, _no_wake, _no_wait   a program with no `page` / `wake` / `wait` instruction never arms one
  h_n2_e<E>_annul_pc    the cancel flag is set only while the PC is at the word after a `skip`
  h_n2_e<E>_pc_reach    the PC is one the timing tool's reachable set contains

NIALL2_SET (comma list of pop,idle,cfg,unused,annul,pc; default all) selects the groups."""
import os
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "niall"))
import gen                                                      # noqa: E402
from pemu.model import engine_base                              # noqa: E402
from pemu.asm import OP_SET, OP_WAIT, SET_PAGE, SET_SKIP, SET_WAKE    # noqa: E402
from pemu import model as M                                     # noqa: E402

GROUPS = set(filter(None, os.environ.get("NIALL2_SET", "pop,idle,cfg,unused,annul,pc").split(",")))
# register offset, harness name, width, stored mask (src/pe_engine.v)
CFG = [(M.R_CLKDIV, "clkdiv", 16, 0xFFFF), (M.R_PROG, "prog", 16, 0xFFFF), (M.R_PINMAP, "pinmap", 16, 0xFFFF),
       (M.R_PINCFG, "pincfg", 16, 0xF7FF), (M.R_SHIFT, "shiftcfg", 16, 0xFFFF),
       (M.R_TIMEOUT, "timeout", 16, 0xFFFF), (M.R_TRAP, "trap", 15, 0x7FFF)]


def invariants(job, meta):
    decl, out = [], []
    rx = meta["features"]["rx"]
    J = gen.get_job(job)
    if "idle" in GROUPS:
        out.append(("h_n2_idle", "a_ctrl == 3'd0 && !a_ctrl2 && b_ctrl == 3'd0 && !b_ctrl2", "cyc <= SCR_N"))
        for e, *_ in J["engines"]:
            out.append((f"h_n2_e{e}_idle_pc", f"a_e{e}_pc == 9'd0 && b_e{e}_pc == 9'd0", "cyc <= SCR_N"))
    for e, name, kw, data in J["engines"]:
        if "pop" in GROUPS and (rx.get(e) or rx.get(str(e))):
            out.append((f"h_n2_e{e}_pop_armed", f"a_e{e}_pop_armed == b_e{e}_pop_armed", None))
        if "cfg" in GROUPS:
            last = {}
            bank = 0
            for i, (a, v, tag) in enumerate(meta["script"]):
                if a == M.A_BANK:
                    bank = v
                elif bank == 0:
                    last[a] = (v, tag, i)
            for off, reg, wd, mask in CFG:
                v, tag, i = last[engine_base(e) + off]
                assert tag is None
                # script entry i is on the bus in clock cyc = i + 1; the register holds it from the next clock on
                out.append((f"h_n2_e{e}_cfg_{reg}", f"a_e{e}_{reg} == {wd}'h{v & mask:x} && b_e{e}_{reg} == {wd}'h{v & mask:x}",
                            f"cyc > 7'd{i + 1}"))
        prog = gen.load(name)
        if "unused" in GROUPS:
            ops = {(w_ >> 13, (w_ >> 5) & 7) for w_ in prog.code}
            if (OP_SET, SET_PAGE) not in ops:
                out.append((f"h_n2_e{e}_no_page", f"a_e{e}_page == 4'd0 && b_e{e}_page == 4'd0", None))
            if (OP_SET, SET_WAKE) not in ops:
                out.append((f"h_n2_e{e}_no_wake", f"a_e{e}_wake == 6'd0 && b_e{e}_wake == 6'd0", None))
            if not any(o == OP_WAIT for o, _ in ops):
                out.append((f"h_n2_e{e}_no_wait", f"!a_e{e}_armed && !b_e{e}_armed", None))
        if "annul" in GROUPS:
            skips = sorted({(i + 1) for i, w_ in enumerate(prog.code) if (w_ >> 13, (w_ >> 5) & 7) == (OP_SET, SET_SKIP)})
            assert all(p < len(prog.code) for p in skips)
            cond = " || ".join(f"a_e{e}_pc == 9'd{p}" for p in skips) or "1'b0"
            out.append((f"h_n2_e{e}_annul_pc", cond, f"a_e{e}_annul"))
        if "pc" in GROUPS:
            seen, _ = gen.reachable(prog, gen.tool_cfg(kw, data))
            pcs = sorted({s[0] for s in seen})
            if set(pcs) != set(range(512)):
                cond = " || ".join(f"a_e{e}_pc == 9'd{p}" for p in pcs)
                out.append((f"h_n2_e{e}_pc_reach", cond, None))
    return decl, out
