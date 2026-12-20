"""Header class: the solver run for jtag, swd, eth_tx and eth_tx_fcs (two whole chips).

    python3 formal/header-class/run.py --note NOTE.md     # the counted run; needs a SEALED note
    python3 formal/header-class/run.py --toy              # harness test on the toys only
    python3 formal/header-class/run.py --manifest         # hash table for the note, no solver
    python3 formal/header-class/run.py --check            # inputs and controls without a solver

The counted run refuses to start unless the note says `STATUS: SEALED`, NOTE.md.sha256 matches
it, every input has the hash the note lists, and the result folder is new.

The harness is pemu.certify's (formal/niall, formal/niall2) with three changes: each program
runs in its shipped EngineConfig (pins, shift directions, divider, timeout, CRC), not on
certify's fixed pin map; the helper h_n2_hdr_trig proves that the header assumption fires only
when chip a really takes a word with that `pull`; and two covers rule out an empty result."""
import argparse
import dataclasses
import hashlib
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FORMAL = os.path.dirname(HERE)
ROOT = os.path.dirname(FORMAL)
sys.path.insert(0, os.path.join(ROOT, "sw"))
from pemu import certify as C, timing as T                      # noqa: E402
from pemu.asm import OP_OUT, OP_PUSHPULL                        # noqa: E402
from pemu.host import EngineConfig                              # noqa: E402

ETH = dict(clkdiv=0, out_base=0, set_base=0, side_base=0, out_count=1, set_count=1, diff=True, out_right=True,
           autopull=True, timeout=0xFFFF)
# name: (program file, header, shipped EngineConfig). X, Y, CRC and CRCPOLY are free in the harness,
# the same in both chips, so the shipped values are among those covered.
PROGRAMS = {
    "jtag": ("sw/programs/jtag.pasm", "0", dict(
        clkdiv=1, out_base=9, out_count=2, side_base=8, in_base=8, out_right=True, in_right=True,
        autopull=True, autopush=True)),
    "swd": ("sw/programs/swd.pasm", "0:7", dict(
        clkdiv=0, out_base=1, set_base=1, in_base=1, set_count=1, side_base=8, out_right=True, in_right=True,
        autopull=True, autopush=True)),
    "eth_tx": ("sw/programs/eth_tx.pasm", "1", dict(ETH, crc_init=11, y=11)),
    "eth_tx_fcs": ("sw/programs/eth_tx_fcs.pasm", "8", dict(
        ETH, y=11, crc_out=True, crc32=True, crc_fcs=True, crc_poly=0x04C1, crc_poly_x=0x1DB7)),
}
TOYS = {
    "toy_count": ("formal/header-class/toys/toy_count.pasm", "0", dict(
        clkdiv=1, out_base=9, out_count=1, set_base=9, set_count=1, out_right=True, autopull=True)),
    "toy_cmd": ("formal/header-class/toys/toy_cmd.pasm", "3:5", dict(
        clkdiv=0, out_base=1, out_count=1, side_base=8, out_right=True, autopull=True, crc_out=True, crc32=True,
        crc_fcs=True, crc_poly=0x04C1, crc_poly_x=0x1DB7)),
}
# each must give a counterexample: (control, program file, header, is the header assumed?)
def controls(name, path, spec):
    folder = "toys" if name.startswith("toy") else "controls"
    out = [("noheader", path, spec, False),                                        # the assumption removed
           ("leak", f"formal/header-class/{folder}/{name}_leak.pasm", spec, True)]  # payload adds a tick
    if ":" in spec:
        pc, n = spec.split(":")
        out.append(("short", path, f"{pc}:{int(n) - 1}", True))                    # one header bit free
    return out


PROOF_MIN, CONTROL_MIN, COVER_CLOCKS = 60, 45, 200
LADDER = (6, 12, 24, 48, 96)
INPUTS = ["src/*.v", "formal/ni_pad.sh", "formal/ni_pad_chip.vh", "formal/ni_pad_lib.v", "formal/counterexample.sh",
          "formal/niall/gen.py", "formal/niall/run.py", "formal/niall/jobs.py", "formal/niall2/gen2.py",
          "formal/niall2/inv.py", "formal/niall2/prove.py", "formal/niall2/build.py", "formal/niall2/extra.py",
          "sw/pemu/asm.py", "sw/pemu/host.py", "sw/pemu/model.py", "sw/pemu/timing.py", "sw/pemu/certify.py",
          "formal/header-class/run.py", "formal/header-class/controls/*.pasm",
          "sw/programs/jtag.pasm", "sw/programs/swd.pasm", "sw/programs/eth_tx.pasm", "sw/programs/eth_tx_fcs.pasm"]


def manifest():
    import glob
    files = sorted({os.path.relpath(f, ROOT) for p in INPUTS for f in glob.glob(os.path.join(ROOT, p))})
    return {f: hashlib.sha256(open(os.path.join(ROOT, f), "rb").read()).hexdigest() for f in files}


def shipped_configs():
    """The EngineConfigs the repository's own scenarios set up, to compare with PROGRAMS."""
    import asyncio
    from pemu import scenarios, scenarios_ext, scenarios_v5
    from pemu.more import jtag
    got = {}

    class Bench:
        def gpio(self, x): return x
        async def setup(self, e, prog, origin, cfg): got["swd"] = cfg
        async def start(self, m): pass
    asyncio.run(scenarios_ext.swd_setup(Bench()))
    return dict(got, jtag=jtag.config(), eth_tx=scenarios.eth_tx_cfg(), eth_tx_fcs=scenarios_v5.eth_tx_fcs_cfg())


def load(path, spec, kw):
    prog = T.load_shipped(os.path.join(ROOT, path))
    e = EngineConfig(**kw)
    pins = dict(in_base=e.in_base, out_base=e.out_base, out_count=e.out_count, jmp_pin=e.jmp_pin, diff=e.diff)
    cfg = T.Cfg(autopull=e.autopull, autopush=e.autopush, pull_thresh=e.pull_thresh, push_thresh=e.push_thresh,
                crc_in=e.crc_in, crc_out=e.crc_out, crc_fcs=e.crc_fcs, **pins)
    cfg = T.parse_header(prog, cfg, spec)
    assert all(prog.code[pc] >> 13 == OP_PUSHPULL and v is None for pc, _, v in cfg.header), "headers here are pulls"
    if any(w >> 13 == 1 and (w >> 5) & 3 != 2 for w in prog.code) or any(w >> 13 == OP_PUSHPULL and w & 16 for w in prog.code):
        raise SystemExit(f"{path}: a wait on a pin, or the MAC: this harness does not model it")
    return prog, cfg


def take(prog, pcs):
    """Chip a takes a TX word at one of these program words, on this clock."""
    c = []
    for pc in pcs:
        full = "" if prog.code[pc] >> 13 == OP_PUSHPULL else \
            " && a_e0_osr_cnt >= ((a_e0_shiftcfg[11:8] == 4'd0) ? 5'd16 : {1'b0, a_e0_shiftcfg[11:8]})"
        c.append(f"(a_e0_pc == 9'd{pc}{full})")
    return ("started && a_e0_tick && a_e0_delay == 5'd0 && !a_e0_annul && a_e0_tx_count != 3'd0 && ("
            + (" || ".join(c) or "1'b0") + ")")


class Harness(C._Ctx):
    """certify's wiring, with the assumption optional, the trigger helper and the covers."""

    def __init__(self, name, prog, cfg, kw, assumed, break_cover=False):
        job = dict(engines=[(0, name, dict(kw), C.EQUAL_FREE)], pre=[], post=[], env_pins=[], data_pins=[],
                   data_out=True, witness=False)
        super().__init__(name, prog, job, cfg, dict(per_chip=[]))
        self.job, self.hdr, self.break_cover = job, cfg.header, break_cover
        if not assumed:
            self.header = ()
        inner, (pc, _, _) = self.gen2.inv.invariants, cfg.header[0]
        assert len(cfg.header) == 1

        def invariants(j, meta):
            decl, out = inner(j, meta)
            if j != name:
                return decl, out
            return decl + ["  reg hdr_trig_q = 1'b0; reg [15:0] hdr_head_q = 16'h0;",
                           f"  `NI_POSEDGE begin hdr_trig_q <= {take(prog, [pc])}; hdr_head_q <= a_e0_tx_head; end"], \
                out + [("h_n2_hdr_trig", "a_e0_osr == hdr_head_q && a_e0_osr_cnt == 5'd0", "hdr_trig_q")]
        self.gen2.inv.invariants = invariants

    def build(self, job, drop=()):
        text, meta = super().build(job, drop)
        pc, n, _ = self.hdr[0]
        m = f"16'h{C._first_out(n, self.out_right):04x}"
        pay = [i for i, w in enumerate(self.prog.code) if i != pc and (w >> 13 == OP_OUT or w >> 13 == OP_PUSHPULL
                                                                      and w & 0x90 == 0x80)]
        cov = ["`ifdef NI_COVER",
               "  // the result is not empty: equal headers, different payloads, and both chips change pads",
               f"  wire c_hdr = {take(self.prog, [pc])};",
               f"  wire c_pay = {take(self.prog, pay)};",
               "  reg c_one = 1'b0, c_two = 1'b0, c_eq = 1'b1, c_chg = 1'b0, c_diff = 1'b0;",
               "  reg [15:0] c_last = 16'h0; reg [14:0] c_pa = 15'h0, c_pb = 15'h0;",
               "  `NI_POSEDGE begin",
               "    c_pa <= a_pad; c_pb <= b_pad;",
               f"    if (c_hdr) begin c_one <= 1'b1; c_two <= c_one; c_diff <= 1'b0; c_last <= a_e0_tx_head & {m};",
               f"      c_eq <= c_eq && ((a_e0_tx_head ^ b_e0_tx_head) & {m}) == 16'h0;",
               f"      c_chg <= c_one && c_last != (a_e0_tx_head & {m}); end",
               "    if (c_pay && a_e0_tx_head != b_e0_tx_head) c_diff <= 1'b1;",
               "  end",
               "  wire c_both = a_pad != c_pa && b_pad != c_pb && a_pad != b_pad;",
               "  always @(*) cover (started && c_one && c_eq && c_diff && c_both);           // in one message",
               "  always @(*) cover (started && c_two && c_chg && c_eq && c_diff && c_both);  // in a later message with another header",
               "`endif"]
        if self.break_cover:
            cov.append("  always @(*) assume (d_a == d_b);  // self-test: with no payload difference at all, the covers must fail")
        lines = text.split("\n")
        end = len(lines) - 1 - lines[::-1].index("endmodule")
        lines[end:end] = cov
        return "\n".join(lines), meta


def prove(name, path, spec, kw, out, witness=False, assumed=True, break_cover=False):
    prog, cfg = load(path, spec, kw)
    h = Harness(name, prog, cfg, kw, assumed, break_cover)
    h.job["witness"] = witness
    R = h.prove.R
    R.LADDER, R.WITNESS_MIN = LADDER, CONTROL_MIN
    r = h.prove.Runner2(name, out, PROOF_MIN)
    h.runner = r
    t0 = time.monotonic()
    try:
        res = r.run()
    except Exception as e:                                      # noqa: BLE001
        res = dict(verdict="ERROR", why=str(e), steps=r.steps, dropped_helpers=r.drop)
    res.update(name=name, program=path, header=spec, header_assumed=assumed, engine_config=kw,
               wall_seconds=round(time.monotonic() - t0, 1))
    if witness:
        res["ok"] = res["verdict"] == "WITNESS"
    else:
        why = [w for w, bad in (("no proof", res["verdict"] != "PASS"), ("a cover was not reached", res.get("cover") != "PASSED"),
                                ("the trigger helper was dropped", "h_n2_hdr_trig" in r.drop)) if bad]
        res["ok"], res["not_ok_because"] = not why, why
    for f in os.listdir(r.dir):
        if f.endswith(".smt2"):
            os.remove(os.path.join(r.dir, f))
    with open(os.path.join(out, f"{name}.json"), "w") as f:
        json.dump(res, f, indent=1, default=str)
    print(f"== {name}: {'ok' if res['ok'] else 'NOT OK'} ({res['verdict']}, {res.get('why', '')}; "
          f"cover {res.get('cover')}; {res['wall_seconds']} s)", flush=True)
    return res


def run(programs, out):
    """Controls first. If one does not give a counterexample, stop before any proof."""
    C.netlists()
    ctl, pos = [], []
    for name, (path, spec, kw) in programs.items():
        for what, p, s, assumed in controls(name, path, spec):
            ctl.append(prove(f"{name}__{what}", p, s, kw, out, witness=True, assumed=assumed))
    if not all(r["ok"] for r in ctl):
        return "HARNESS FAULT: a control did not give a counterexample; no proof was started", ctl, pos
    for name, (path, spec, kw) in programs.items():
        pos.append(prove(name, path, spec, kw, out))
    good = sum(r["ok"] for r in pos)
    return (f"PASS: {good} of {good} programs" if good == len(pos) else f"NOT PASSED: {good} of {len(pos)} programs"), ctl, pos


def check():
    """No solver: the shipped configurations, and that tool and model agree the leak controls leak."""
    bad = []
    if set(PROGRAMS) != {"jtag", "swd", "eth_tx", "eth_tx_fcs"}:
        bad.append("program list")
    for n, cfg in shipped_configs().items():
        if dataclasses.asdict(cfg) != dataclasses.asdict(EngineConfig(**PROGRAMS[n][2])):
            bad.append(f"{n}: not the shipped configuration")
    for n, (path, spec, kw) in {**PROGRAMS, **TOYS}.items():
        prog, cfg = load(path, spec, kw)
        if T.analyse(prog, cfg).flagged:
            bad.append(f"{n}: the tool flags it")
        for what, p, s, assumed in controls(n, path, spec):
            prog, cfg = load(p, s, kw)
            if not assumed:
                cfg = dataclasses.replace(cfg, header=())
            if not T.analyse(prog, cfg).flagged:
                bad.append(f"{n} {what}: the tool does not flag this control")
    return bad


def refuse(why):
    raise SystemExit(f"REFUSED: {why}. The counted run was not started.")


def check_note(path):
    if not path or not os.path.exists(path):
        refuse("no pre-registration note")
    raw = open(path, "rb").read()
    text = raw.decode()
    if not re.search(r"^STATUS: SEALED \d{4}-\d\d-\d\d", text, re.M) or re.search(r"^STATUS: DRAFT", text, re.M):
        refuse("the note is not sealed (`STATUS: SEALED <date>`)")
    side = path + ".sha256"
    if not os.path.exists(side) or open(side).read().split()[:1] != [hashlib.sha256(raw).hexdigest()]:
        refuse("NOTE.md.sha256 is missing or does not match, so the note may have changed since it was sealed")
    listed = dict(re.findall(r"^\| `([^`]+)` \| ([0-9a-f]{64}) \|", text, re.M))
    now = manifest()
    diff = sorted(f for f in set(listed) | set(now) if listed.get(f) != now.get(f))
    if diff:
        refuse("inputs differ from the note: " + ", ".join(diff[:6]))
    bad = check()
    if bad:
        refuse("; ".join(bad))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--note")
    ap.add_argument("--toy", action="store_true")
    ap.add_argument("--manifest", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.manifest:
        print("| File | sha256 |\n|---|---|\n" + "\n".join(f"| `{f}` | {h} |" for f, h in manifest().items()))
        return 0
    if a.check:
        bad = check()
        print("\n".join(bad) or "check: ok")
        return bool(bad)
    if not a.toy:
        check_note(a.note)
    out = os.path.join(ROOT, "build", "header-class", "toy" if a.toy else "counted")
    if not a.toy and os.path.exists(out):
        refuse(f"{out} exists: a counted run happens once")
    os.makedirs(out, exist_ok=a.toy)
    tools = {t: subprocess.run([t, f], capture_output=True, text=True).stdout.split("\n")[0]
             for t, f in (("yosys", "-V"), ("yices", "--version"))}
    print(("TOY TEST, not a result" if a.toy else "COUNTED RUN"), tools, flush=True)
    verdict, ctl, pos = run(TOYS if a.toy else PROGRAMS, out)
    if a.toy:
        path, spec, kw = TOYS["toy_count"]
        r = prove("toy_count__empty", path, spec, kw, out, break_cover=True)
        verdict += "; empty harness " + ("ACCEPTED: FAULT" if r["ok"] else "rejected, as it must be")
    with open(os.path.join(out, "summary.json"), "w") as f:
        json.dump(dict(verdict=verdict, tools=tools, inputs=manifest(), toy=a.toy, controls=[r["name"] for r in ctl if r["ok"]],
                       proved=[r["name"] for r in pos if r["ok"]], finished=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
                  f, indent=1)
    print("==", verdict)
    return 0 if verdict.startswith("PASS") else 1


if __name__ == "__main__":
    sys.exit(main())
