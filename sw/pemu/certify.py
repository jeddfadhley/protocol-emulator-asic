"""Certify a timing pass: a per-program solver proof for every program the
timing tool accepts (formal/certify/RULES.md).

    python3 -m pemu.certify prog.pasm [--config TEXT] [--data x,y,crc] [--out DIR]
    python3 -m pemu.certify prog.pasm --derive      # print the derived job only, no solver
    python3 -m pemu.certify --list [FILES...]       # every accepted (file, config) in the repo

The timing tool (`pemu.timing`) accepts a program when it writes pins, the
analysis completes and no data decision can move a pin write. That pass is
not trusted on its own. For an accepted program this module

1. derives the proof job automatically: the tool's own configuration (the
   one `python3 -m pemu.timing prog.pasm` uses), a fixed pin map
   (`PIN_MAP` below), the pins the program's waits read as the only pins the
   same in both chips, and X, Y, CRC and CRCPOLY that the configuration
   leaves unset as free values, the same in both chips (the tool's own
   environment); no hand-written entry;
2. refuses the job when the harness cannot model it soundly: a wait that
   reads a pin the chip itself can drive (pin feedback), the MAC (`mput`,
   `mget`, cut in the harness), or a host script too long for the harness;
3. runs the solver proof of formal/niall2 (two whole chips at the pads,
   formal/niall/gen.py's harness with formal/niall2/inv.py's helper
   invariants, formal/niall/run.py's rule: BMC from reset, k-induction,
   claim-only search, cover), unchanged;
4. returns CERTIFIED only for a PASS whose reachability cover is reached.
   Everything else (FAIL, UNKNOWN, ERROR, refused, cover not reached) is
   NOT CERTIFIED. Exit status 0 means certified.

Needs Yosys, yosys-smtbmc and Yices on PATH and a repository checkout
(formal/ beside sw/)."""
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
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
FORMAL = os.path.join(ROOT, "formal")

from . import timing as T                                       # noqa: E402
from .asm import OP_PUSHPULL, OP_SET, OP_WAIT, AsmError          # noqa: E402
from .host import EngineConfig                                  # noqa: E402

# The fixed pin map of every derived job (RULES.md, "The derived job").
# Outputs on the bidirectional pads (chip pins 0-7: uio, PIN_OE set to 0xFF
# before the start, so every pad and output enable change is visible to the
# claim); inputs on the input-only pads (pins 8-15: ui_in), which the chip
# never drives. Fields the tool's configuration gives concretely are kept.
PIN_MAP = dict(out_base=0, out_count=8, set_base=0, in_base=8, jmp_pin=8)
SET_COUNT = 5            # SET writes a 5-bit value
INPUT_ONLY = set(range(8, 16))
EQUAL_FREE = ("x", "y", "crc")   # host-set registers: free, the same in both chips, unless the config sets them
MAX_SCRIPT = 119         # formal/niall/gen.py: assert n < 120


class Refused(Exception):
    """The harness cannot certify this program soundly: never a pass."""


def configs(path, prog):
    """The configurations the tool is asked about: `python3 -m pemu.timing`'s own
    (the shipped configuration for the program's name, else all off), plus the one
    a `; timing-config:` line in the file declares, if any."""
    cfgs = list(T.shipped_cfgs(prog.name))
    for ln in open(path):
        if ln.startswith("; timing-config:"):
            try:
                c = T.parse_cfg(ln.split(":", 1)[1])
            except ValueError:
                break
            if c not in cfgs:
                cfgs.append(c)
            break
    return cfgs


def accepted(prog, cfg):
    r = T.analyse(prog, cfg)
    return r.writes_pins and not r.flagged, r


def concrete_cfg(prog, cfg, per_chip=()):
    """The tool's Cfg with the fixed pin map filled in (fields it gives are kept),
    the line decoder off (LINECFG is not written) and per-chip data registers as D."""
    kw = {f: (getattr(cfg, f) if getattr(cfg, f) is not None else PIN_MAP[f])
          for f in ("in_base", "out_base", "out_count", "jmp_pin")}
    c = dataclasses.replace(cfg, diff=bool(cfg.diff), line_en=False, **kw)
    for r in per_chip:
        object.__setattr__(c, r, T.D)
    return c


def engine_kw(prog, c):
    """EngineConfig keyword arguments for the concrete Cfg `c`."""
    uses_set = any((w >> 13) == OP_SET and (w >> 5) & 7 in (0, 4) for w in prog.code)
    side_n = prog.side_count or 0
    kw = dict(out_base=c.out_base, out_count=c.out_count & 15, set_base=PIN_MAP["set_base"],
              set_count=SET_COUNT if uses_set else 0, side_base=(8 - side_n) & 15,
              in_base=c.in_base, jmp_pin=c.jmp_pin, diff=bool(c.diff),
              autopull=c.autopull, autopush=c.autopush, pull_thresh=c.pull_thresh & 15,
              push_thresh=c.push_thresh & 15, crc_in=c.crc_in, crc_out=c.crc_out, crc_fcs=c.crc_fcs)
    for r, f in (("x", "x"), ("y", "y"), ("crc", "crc_init")):
        v = getattr(c, r)
        kw[f] = v if isinstance(v, int) else 0
    return kw


def pins_of(base, n):
    return {(base + i) & 15 for i in range(n)}


def written_pins(prog, kw):
    """Every chip pin the program can drive (value or direction), on the concrete map."""
    out = set()
    for w in prog.code:
        for g in T.own_groups(w):
            base, _, n = g
            if base == "out":
                out |= pins_of(kw["out_base"], n if isinstance(n, int) else (kw["out_count"] or 16))
            elif base == "set":
                out |= pins_of(kw["set_base"], kw["set_count"])
    if prog.side_count:
        out |= pins_of(kw["side_base"], prog.side_count)
    if kw["diff"]:
        out |= {(kw["out_base"] + 1) & 15}
    return out


def env_pins(prog, c):
    """The pins the program's waits (and a wake on the JMP pin) read: the timing
    tool's environment, the same in both chips (formal/niall/jobs.py flagged_job)."""
    env = set()
    for w in prog.code:
        if w >> 13 == OP_WAIT:
            env |= T.wait_pins(w, 0, c)
        if w >> 13 == OP_SET and (w >> 5) & 7 == 5 and w & 15 == 6:     # wake on the JMP pin
            env.add(c.jmp_pin)
    return env


def derive(prog, cfg, per_chip=(), force=False):
    """The proof job for an accepted program, or Refused. Returns (job dict, info dict)."""
    per_chip = tuple(r for r in EQUAL_FREE if r in per_chip)
    c = concrete_cfg(prog, cfg, per_chip)
    kw = engine_kw(prog, c)
    info = {"tool_cfg": cfg.text(), "concrete_cfg": c.text(), "engine_config": kw}
    if any(w >> 13 == OP_PUSHPULL and w & 16 for w in prog.code):
        raise Refused("the program uses the MAC (mput/mget), which the harness cuts")
    env = env_pins(prog, c)
    wr = written_pins(prog, kw)
    info["env_pins"], info["written_pins"] = sorted(env), sorted(wr)
    fb = sorted(env & (wr | (set(range(16)) - INPUT_ONLY)))
    if fb:
        raise Refused(f"pin feedback: a wait reads pin(s) {fb}, which the chip can drive "
                      f"(the program writes {sorted(wr)}; pins 0-7 are outputs in the harness). The "
                      f"harness assumes waited pins are the same in both chips, so it would assume the "
                      f"feedback away")
    # the concrete map is one of the maps the tool's pass covered; check it still passes
    if T.analyse(prog, c).flagged and not force:      # force: negative controls only
        raise Refused(f"the timing tool flags the program on the concrete pin map ({c.text()})")
    unset = tuple(r for r in EQUAL_FREE if getattr(cfg, r) is None and r not in per_chip)
    data = per_chip + unset
    data_out = bool(T.data_pins(prog, c))
    job = dict(engines=[(0, "__certify__", kw, data)], pre=[(_a_pin_oe(), 0xFF)], post=[],
               env_pins=sorted(env), data_pins=[], data_out=data_out)
    info.update(per_chip=list(per_chip), equal_free=list(unset) + ["crcpoly"], data_out=data_out)
    return job, info


def _a_pin_oe():
    from .model import A_PIN_OE
    return A_PIN_OE


# ---- the solver run: formal/niall2's prover on the derived job ----

class _Ctx:
    """Wires the derived job into formal/niall's modules for one process (the
    pattern of formal/niall2/control.py: the counted-run files are not edited)."""

    def __init__(self, name, prog, job, cfg, info):
        for p in (os.path.join(FORMAL, "niall2"), os.path.join(FORMAL, "niall")):
            if p not in sys.path:
                sys.path.insert(0, p)
        import gen, jobs, gen2, prove                           # noqa: E401
        self.gen, self.gen2, self.prove = gen, gen2, prove
        self.name, self.prog = name, prog
        job["engines"] = [(0, name, *job["engines"][0][2:])]
        jobs.JOBS[name] = job
        orig_load = gen.load
        gen.load = jobs.load = lambda n: prog if n == name else orig_load(n)
        unset = [r for r in job["engines"][0][3] if r not in info["per_chip"]]
        tc = concrete_cfg(prog, cfg, info["per_chip"])
        orig_cfg = gen.tool_cfg
        # the helper candidates come from the tool's own analysis of this configuration:
        # per-chip registers are data, equal-free ones are the tool's host symbols
        gen.tool_cfg = lambda kw, data: tc if kw is job["engines"][0][2] else orig_cfg(kw, data)
        self.unset = unset
        prove.R.gen = self                                      # Runner.harness calls gen.build
        self.header = tc.header                                 # EXPLORATORY (--same): empty by default
        self.out_right = EngineConfig(**job["engines"][0][2]).out_right
        if tc.header:
            inv = gen2.inv
            orig_inv = getattr(inv, "_orig_invariants", None) or inv.invariants
            inv._orig_invariants = orig_inv

            def invariants(j, meta):
                decl, out = orig_inv(j, meta)
                return decl, out + (header_helpers(gen, prog, tc, self.out_right) if j == name else [])
            inv.invariants = invariants

    runner = None

    def build(self, job, drop=()):
        # run.py builds the cover harness dropping only the assertions still kept, so
        # helpers dropped earlier would come back as assertions in a cover run; every
        # build here also drops those (a no-op for every other harness run.py builds)
        drop = sorted(set(drop) | set(self.runner.drop if self.runner else ()))
        text, meta = self.gen2.build(job, drop)
        text, meta = equal_free_patch(text, meta, self.unset)
        return (header_patch(text, meta, self.prog, self.header, self.out_right) if self.header else (text, meta))


# ---- EXPLORATORY: the header class (--same; pemu.header_class). Off unless asked for. ----

def _first_out(n, right):
    """The mask of the first n bits that leave the OSR."""
    return (1 << n) - 1 if right else 0xFFFF & ~((1 << (16 - n)) - 1)


def header_patch(text, meta, prog, header, right):
    """Assume that the TX words chip a takes at a declared instruction agree with chip b's on the
    declared bits. This restricts the host's data, and nothing about the program's decisions."""
    ins = ["  // EXPLORATORY header class: the declared host words are the same in both chips"]
    for pc, n, v in header:
        take = f"started && a_e0_tick && a_e0_delay == 5'd0 && !a_e0_annul && a_e0_pc == 9'd{pc} && a_e0_tx_count != 3'd0"
        if prog.code[pc] >> 13 != OP_PUSHPULL:      # an `out` takes a word only when it autopulls
            take += " && a_e0_osr_cnt >= ((a_e0_shiftcfg[11:8] == 4'd0) ? 5'd16 : {1'b0, a_e0_shiftcfg[11:8]})"
        same = f"((a_e0_tx_head ^ b_e0_tx_head) & 16'h{_first_out(n, right):04x}) == 16'h0"
        if v is not None:
            same = f"a_e0_tx_head == 16'h{v:04x} && b_e0_tx_head == 16'h{v:04x}"
        ins.append(f"  always @(*) if ({take}) assume ({same});")
    lines = text.split("\n")
    end = len(lines) - 1 - lines[::-1].index("endmodule")
    lines[end:end] = ins                             # after every assertion: line numbers do not move
    meta["header"] = [list(h) for h in header]
    return "\n".join(lines), meta


def header_helpers(gen, prog, cfg, right):
    """Helpers (asserted, never assumed): at each program word where the tool knows header bits are
    still in the OSR, they agree in both chips, and the bit count is one the tool can reach."""
    seen, _ = gen.reachable(prog, cfg)
    out = []
    for pc in range(len(prog.code)):
        here = [s for s in seen if s[0] == pc]
        eq = min((s[10] for s in here), default=0)
        if eq:
            out.append((f"h_n2_hdr_osr_pc{pc}", f"((a_e0_osr ^ b_e0_osr) & 16'h{_first_out(eq, right):04x}) == 16'h0",
                        f"a_e0_pc == 9'd{pc}"))
        counts = sorted({s[4] for s in here})
        if here and len(counts) < 17:
            out.append((f"h_n2_hdr_cnt_pc{pc}", " || ".join(f"a_e0_osr_cnt == 5'd{c}" for c in counts),
                        f"a_e0_pc == 9'd{pc}"))
    return out


def equal_free_patch(text, meta, unset):
    """Make CRCPOLY a free value like X, Y, CRC, and assume every equal-free host
    write carries the same value in both chips. The assumptions go before
    `endmodule`, after every assertion, so assertion line numbers do not move."""
    lines = text.split("\n")
    from .model import R_CRCPOLY, engine_base
    poly = engine_base(0) + R_CRCPOLY
    idx = []
    for i, (a, v, tag) in enumerate(meta["script"]):
        if a == poly and tag is None:
            old = f"    7'd{i}: scr = {{1'b0, 7'h{a:02x}, 16'h{v:04x}}};  // "
            k = lines.index(old)
            lines[k] = f"    7'd{i}: scr = {{1'b1, 7'h{a:02x}, 16'h{v:04x}}};  // e0.crcpoly"
            meta["script"][i] = [a, v, "e0.crcpoly"]
            idx.append(i)
        elif tag and tag.split(".")[1] in unset:
            idx.append(i)
    end = len(lines) - 1 - lines[::-1].index("endmodule")
    ins = ["  // pemu.certify: host-set values the configuration leaves unset are free but the same in both chips"]
    for i in idx:
        ins.append(f"  always @(*) if (cyc == 7'd{i + 1}) assume (d_a == d_b);  // {meta['script'][i][2]}")
    lines[end:end] = ins
    meta["equal_free_writes"] = idx
    return "\n".join(lines), meta


def netlists():
    """formal/niall2/build.py's netlists, rebuilt when src/ or the recipe changed."""
    srcs = sorted(os.path.join(ROOT, "src", f) for f in os.listdir(os.path.join(ROOT, "src")) if f.endswith(".v"))
    srcs += [os.path.join(FORMAL, f) for f in ("ni_pad.sh", "ni_pad_chip.vh", "ni_pad_lib.v")]
    srcs += [os.path.join(FORMAL, "niall2", f) for f in ("build.py", "extra.py")]
    h = hashlib.sha256()
    for f in srcs:
        h.update(open(f, "rb").read())
    stamp = os.path.join(FORMAL, "build", "n2", "certify.stamp")
    want = h.hexdigest()
    have = open(stamp).read().strip() if os.path.exists(stamp) else ""
    if have != want or not all(os.path.exists(os.path.join(FORMAL, "build", "n2", f))
                               for f in ("tt_x.v", "tt_xh.v", "ni_pad_chip2.vh")):
        subprocess.run([sys.executable, os.path.join("niall2", "build.py")], cwd=FORMAL, check=True,
                       stdout=subprocess.DEVNULL)
        with open(stamp, "w") as f:
            f.write(want + "\n")
    return want


def _ver(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True).stdout.strip().split("\n")[0]
    except OSError:
        return "?"


def slug(path, i=0, n=1):
    rel = os.path.relpath(os.path.abspath(path), ROOT)
    s = re.sub(r"[^A-Za-z0-9]+", "_", rel[:-5] if rel.endswith(".pasm") else rel).strip("_")
    return s + (f"_cfg{i}" if n > 1 else "")


def certify(path, cfg=None, per_chip=(), out=None, budget_min=60, force=False, cfg_index=0, n_cfgs=1):
    """Certify one (program, configuration). Returns the result dict."""
    t0 = time.monotonic()
    prog = T.load_shipped(path)
    cfg = cfg or T.shipped_cfgs(prog.name)[0]
    name = slug(path, cfg_index, n_cfgs)
    res = {"program": os.path.relpath(os.path.abspath(path), ROOT), "name": prog.name, "job": name,
           "words": len(prog.code), "code_sha256": hashlib.sha256(" ".join(f"{w:04x}" for w in prog.code).encode()).hexdigest(),
           "tool_cfg": cfg.text()}
    ok, r = accepted(prog, cfg)
    res["tool"] = "accepted" if ok else ("no output pins" if not r.writes_pins else
                                         "flagged" if r.flags else "incomplete")
    out = os.path.abspath(out or os.path.join(ROOT, "build", "certify"))
    os.makedirs(out, exist_ok=True)

    def done(r):
        r["wall_seconds"] = round(time.monotonic() - t0, 1)
        for k in ("GITHUB_RUN_ID", "GITHUB_SHA", "GITHUB_REPOSITORY"):
            if os.environ.get(k):
                r[k.lower()] = os.environ[k]
        with open(os.path.join(out, f"{name}.json"), "w") as f:
            json.dump(r, f, indent=1, default=str)
        return r
    if not ok and not force:
        res.update(certified=False, verdict="NOT ACCEPTED",
                   why=f"the timing tool does not accept it ({res['tool']}): nothing to certify")
        return done(res)
    try:
        job, info = derive(prog, cfg, per_chip, force)
    except Refused as e:
        res.update(certified=False, verdict="REFUSED", why=str(e))
        return done(res)
    res.update(info)
    res["netlist_inputs_sha256"] = netlists()
    ctx = _Ctx(name, prog, job, cfg, info)
    R = ctx.prove.R
    runner = ctx.prove.Runner2(name, out, budget_min)
    ctx.runner = runner
    try:
        pr = runner.run()
    except Exception as e:                                      # noqa: BLE001
        pr = {"verdict": "ERROR", "why": str(e), "steps": runner.steps, "dropped_helpers": runner.drop}
    pr.pop("job", None)
    res.update(pr)
    res["solver_seconds"] = round(runner.solver_s, 1)
    _, meta = ctx.build(name, runner.drop)
    res["added_helpers_kept"] = meta["added_helpers"]
    res["equal_free_writes"] = meta["equal_free_writes"]
    res["ladder"] = list(R.LADDER)
    res["tools"] = {"yosys": _ver(["yosys", "-V"]), "yices": _ver(["yices", "--version"])}
    cover_ok = res.get("cover") == "PASSED"
    res["certified"] = bool(ok and res["verdict"] == "PASS" and cover_ok)
    if res["verdict"] == "PASS" and not cover_ok:
        res["why"] += f"; cover {res.get('cover')}: vacuity not excluded, NOT CERTIFIED"
    if force and not ok:
        res["why"] = "control (the tool does not accept it): " + res.get("why", "")
    for f in os.listdir(runner.dir):
        if f.endswith(".smt2"):
            os.remove(os.path.join(runner.dir, f))
    return done(res)


def repo_programs():
    """Every tracked .pasm file in the repository."""
    try:
        files = subprocess.run(["git", "ls-files", "*.pasm"], cwd=ROOT, capture_output=True, text=True,
                               check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        import glob
        files = [os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, "**", "*.pasm"), recursive=True)]
    return sorted(files)


def accepted_list(files=None):
    """[(file, config index, number of configs, Cfg)] the tool accepts, and a tally."""
    out, tally = [], dict(files=0, unreadable=0, configs=0, no_pins=0, flagged=0, accepted=0)
    for f in files or repo_programs():
        tally["files"] += 1
        try:
            path = os.path.join(ROOT, f) if not os.path.isabs(f) else f
            prog = T.load_shipped(path)
        except Exception:                                       # noqa: BLE001
            tally["unreadable"] += 1
            continue
        cfgs = configs(path, prog)
        for i, cfg in enumerate(cfgs):
            tally["configs"] += 1
            ok, r = accepted(prog, cfg)
            if not r.writes_pins:
                tally["no_pins"] += 1
            elif not ok:
                tally["flagged"] += 1
            else:
                tally["accepted"] += 1
                out.append((f, i, len(cfgs), cfg))
    return out, tally


def line(res):
    v = "CERTIFIED" if res["certified"] else "NOT CERTIFIED"
    extra = f"k = {res.get('k')}, solver {res.get('solver_seconds')} s" if res.get("verdict") == "PASS" else ""
    return f"{res['program']} ({res['tool_cfg']}): {v}: {res['verdict']}" + (f" ({extra})" if extra else "") \
        + (f"; {res.get('why')}" if res.get("why") and not res["certified"] else "")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Certify the timing tool's pass with a per-program solver proof")
    ap.add_argument("files", nargs="*")
    ap.add_argument("--config", help="timing config as for pemu.timing (default: the tool's shipped config)")
    ap.add_argument("--data", default="", help="host-set registers free PER CHIP (x,y,crc); default none")
    ap.add_argument("--out", help="result folder (default build/certify)")
    ap.add_argument("--budget-min", type=float, default=60)
    ap.add_argument("--derive", action="store_true", help="print the derived job, run no solver")
    ap.add_argument("--list", action="store_true", help="list every accepted (file, config); JSON with --json")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--cfg-index", type=int, help="only this one of the program's configurations (see --list)")
    ap.add_argument("--same", help="EXPLORATORY, a weaker claim: hold these header words equal in both chips "
                                   "(pemu.timing --same)")
    ap.add_argument("--force", action="store_true", help="negative controls only: prove a program the tool flags")
    a = ap.parse_args(argv)
    per_chip = tuple(filter(None, a.data.split(",")))
    if a.list:
        acc, tally = accepted_list(a.files or None)
        if a.json:
            print(json.dumps({"tally": tally, "accepted": [
                {"file": f, "cfg_index": i, "n_cfgs": n, "cfg": c.text(), "job": slug(f, i, n)} for f, i, n, c in acc]}))
        else:
            for f, i, n, c in acc:
                print(f"{f}\t{i}\t{c.text()}")
            print(f"# {tally}", file=sys.stderr)
        return 0
    if not a.files:
        ap.error("a program file is needed")
    rc = 0
    for f in a.files:
        try:
            prog = T.load_shipped(f)
        except AsmError as e:
            print(f"{f}: {e}", file=sys.stderr)
            rc = 1
            continue
        cfgs = [T.parse_cfg(a.config)] if a.config is not None else configs(f, prog)
        if a.same is not None:
            cfgs = [T.parse_header(prog, c, a.same) for c in cfgs]
        for i, cfg in enumerate(cfgs):
            if a.cfg_index is not None and i != a.cfg_index:
                continue
            if a.derive:
                ok, _ = accepted(prog, cfg)
                try:
                    job, info = derive(prog, cfg, per_chip)
                    print(json.dumps(dict(file=f, accepted=ok, job=job, **info), default=str, indent=1))
                except Refused as e:
                    print(json.dumps(dict(file=f, accepted=ok, refused=str(e)), indent=1))
                    rc = 1
                continue
            res = certify(f, cfg, per_chip, a.out, a.budget_min, a.force, i, len(cfgs))
            print(json.dumps(res, default=str) if a.json else line(res), flush=True)
            if not res["certified"]:
                rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
