"""Independent cross-check of the timing tool's "not flagged" verdict.

Rule (written before the run): sw/tests/TIMING-TOOL-CROSSCHECK.md.
Results: sw/tests/TIMING-TOOL-CROSSCHECK-RESULTS.md.

Random programs over the real ISA, random configurations, three fixed
environments each (one with no pin feedback, push-pull feedback, open
drain). In each environment every data value of a small domain is run on
the Python model (256 values: the first two TX words x the data-pin levels
in two segments). For each run and tick we record the write opportunities
(decoded here from the ISA, not from the tool, and checked against the
model's writes), the observed output changes, and with side-set the PC.
A program the tool does not flag must give the same record whatever the
data. The tool is imported only for its verdict.

    pytest tests/test_timing_tool_crosscheck.py               # first 150 programs
    TTX_FULL=1 TTX_OUT=dir pytest -n 4 tests/test_timing_tool_crosscheck.py
    python3 tests/test_timing_tool_crosscheck.py --summary dir
    python3 tests/test_timing_tool_crosscheck.py --one 1234   # one program, verbose
"""

import json
import os
import random
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

from pemu.asm import Program, disassemble  # noqa: E402
from pemu.model import Effects, Engine, Mac, nfield  # noqa: E402
from pemu.timing import Cfg, analyse  # noqa: E402  (the tool: verdict only)

SEED = 20261212
COUNT = 20_000
QUICK = 150
SHARDS = 40
TICKS = 80
SEG = 6                                    # data pins: ticks 0..SEG-1, then SEG onwards
TX_VALUES = (0x0000, 0xFFFF, 0x0001, 0x8000)
PIN_LEVELS = (0x0000, 0xFFFF, 0x5555, 0xAAAA)
NDATA = 256
M16 = 0xFFFF


def rot(mask, base):
    base &= 15
    return ((mask << base) | (mask >> (16 - base))) & M16 if base else mask & M16


def nmask(n):
    return (1 << n) - 1


# ----- program generator -----

def gen_word(r, n, sc):
    """One random instruction word (op class weights in the rule)."""
    cls = r.choices(["jmp", "wait", "in", "out", "pp", "mac", "mov", "set"],
                    [20, 12, 9, 13, 10, 3, 15, 18])[0]
    if cls == "jmp":
        cond = r.randrange(8)
        if r.random() < 0.05:
            op, addr = 6, r.randrange(32)
        else:
            op, addr = 0, (n if r.random() < 0.05 else r.randrange(n))
        low = cond << 5 | addr
    elif cls == "wait":
        op = 1
        src = r.randrange(4)
        idx = r.randrange(16) if src != 2 else r.randrange(8)
        if src == 3:
            idx = r.randrange(8) | (8 if r.random() < 0.5 else 0)
        low = r.randrange(2) << 7 | src << 5 | int(r.random() < 0.4) << 4 | idx
    elif cls == "in":
        op = 2
        low = r.randrange(8) << 5 | r.choice([1, 1, 2, 4, 8, 0, r.randrange(16)])
    elif cls == "out":
        op = 3
        low = r.randrange(8) << 5 | r.choice([1, 1, 2, 4, 8, 0, r.randrange(16)])
    elif cls == "pp":
        op = 4
        low = r.randrange(2) << 7 | r.randrange(2) << 6 | r.randrange(2) << 5
    elif cls == "mac":
        op = 4
        if r.random() < 0.5:   # mput idx, src
            low = 16 | r.randrange(4) << 5 | r.randrange(14)
        else:                  # mget dst, idx
            low = 0x80 | 16 | r.randrange(4) << 5 | r.randrange(6)
    elif cls == "mov":
        op = 5
        low = r.randrange(8) << 5 | r.randrange(4) << 3 | r.randrange(8)
    else:
        op = 7
        dst = r.choices(range(8), [12, 3, 10, 10, 10, 10, 20, 4])[0]
        if dst in (5, 6):
            imm = r.randrange(32)
        elif dst == 3:
            imm = r.randrange(2) << 4 | r.randrange(8)
        elif dst == 7:
            imm = r.choice([0, 0, 1])
        else:
            imm = r.randrange(32) if r.random() < 0.5 else r.randrange(4)
        low = dst << 5 | imm
    side = r.randrange(1 << sc) if sc else 0
    dbits = 5 - sc
    dly = 0 if r.random() < 0.7 else r.randrange(1, 1 << dbits)
    return op << 13 | (side << dbits | dly) << 8 | low


def gen_program(i, seed=SEED):
    r = random.Random(seed * 100003 + i)
    n = r.randint(3, 12)
    sc = r.choices([0, 1, 2], [50, 30, 20])[0]
    code = []
    while len(code) < n:
        w = gen_word(r, n, sc)
        if not disassemble(w, sc).startswith(".word"):
            code.append(w)
    top = n - 1 if r.random() < 0.8 else r.randrange(n)
    bottom = 0 if r.random() < 0.8 else r.randrange(top + 1)
    prog = Program(name=f"x{i}", code=code, labels={}, wrap_bottom=bottom, wrap_top=top,
                   side_count=sc, side_pindir=r.random() < 0.2,
                   trap=0 if r.random() < 0.5 else r.randrange(n),
                   lines=[(k + 1, disassemble(w, sc)) for k, w in enumerate(code)])
    thr = lambda: 16 if r.random() < 0.5 else r.randint(0, 16)
    host = lambda: None if r.random() < 0.5 else r.choice([0, 1, 2, 7, M16, r.randrange(1 << 16)])
    pins = dict(out_base=r.randrange(16), set_base=r.randrange(16), side_base=r.randrange(16),
                in_base=r.randrange(16), out_count=r.randint(1, 16), set_count=r.randint(0, 5),
                jmp_pin=r.randrange(16), diff=r.random() < 0.2)
    timing = dict(autopull=r.random() < 0.5, autopush=r.random() < 0.5, pull_thresh=thr(),
                  push_thresh=thr(), crc_in=r.random() < 0.25, crc_out=r.random() < 0.25,
                  crc_fcs=r.random() < 0.25, x=host(), y=host(), crc=host())
    tell_pins = r.random() < 0.5
    tool_kw = dict(timing)
    if tell_pins:
        tool_kw.update(in_base=pins["in_base"], out_base=pins["out_base"],
                       out_count=pins["out_count"], jmp_pin=pins["jmp_pin"], diff=pins["diff"],
                       line_en=False)
    envs = [gen_env(r, k, prog, pins, timing) for k in range(3)]
    return dict(prog=prog, pins=pins, timing=timing, tool_cfg=Cfg(**tool_kw),
                tell_pins=tell_pins, envs=envs)


def env_pins(prog, pins):
    """Pins a wait can read, and JMP_PIN if a `wake` reads the pin condition."""
    m = 0
    for w in prog.code:
        op = w >> 13
        if op == 1:
            src, idx = (w >> 5) & 3, w & 15
            if src == 0:
                m |= 1 << idx
            elif src == 1:
                m |= 1 << ((pins["in_base"] + idx) & 15)
            elif src == 3:
                m |= 1 << ((pins["in_base"] + (idx & 7)) & 15)
        elif op == 7 and (w >> 5) & 7 == 5 and w & 15 == 6:
            m |= 1 << pins["jmp_pin"]
    return m


def gen_env(r, kind, prog, pins, timing):
    lv = r.randrange(1 << 16)
    trace = []
    for _ in range(TICKS):
        for b in range(16):
            if r.random() < 0.12:
                lv ^= 1 << b
        trace.append(lv)
    hx = lambda: r.choice([0, 1, 3, 0x8000, M16, r.randrange(1 << 16)])
    return dict(kind=kind, pre=r.randint(0, 4),
                tx=sorted(r.sample(range(1, TICKS), r.randint(3, 12))),
                rxp=r.choice([0, 1, 3, 7]),
                flags={t: (r.randrange(256) & r.randrange(256), r.randrange(256) & r.randrange(256))
                       for t in r.sample(range(TICKS), r.randint(0, 8))},
                flags0=r.randrange(256) & r.randrange(256),
                ext=trace, timeout=r.choice([1, 3, 7, M16]),
                x=hx(), y=hx(), crc=hx(), in_right=r.randrange(2), out_right=r.randrange(2),
                crc32=int(r.random() < 0.25), poly=r.choice([0x1021, 0x8005, 0x04C1]),
                polyx=r.choice([0x1DB7, 0]),
                ram=[r.randrange(1 << 16) for _ in range(64)])


# ----- write opportunities, decoded from the ISA (docs/isa.md) -----

def opportunities(w, e, sc, own):
    """{(channel, late)} the instruction w can write on an evaluated tick.
    channel: pin (value) or 16 + pin (OE). own: include the instruction's own
    pins (it completes or is cancelled)."""
    val, oe, late = 0, 0, 0
    if own:
        op = w >> 13
        dst = (w >> 5) & 7
        if op == 3 and dst in (0, 4):
            m = rot(nmask(nfield(w)), e.pinmap & 15)
        elif op == 5 and dst in (0, 4):
            m = rot(nmask(nfield(e.pincfg)), e.pinmap & 15)
        elif op == 7 and dst in (0, 4):
            m = rot(nmask(min((e.pincfg >> 4) & 7, 5)), (e.pinmap >> 4) & 15)
        else:
            m = 0
        if dst == 4:
            oe |= m
        else:
            val |= m
            if op == 5 and (w >> 3) & 3 == 3:
                late |= m
    if sc:
        m = rot(nmask(sc), (e.pinmap >> 8) & 15)
        if (e.pincfg >> 9) & 1:
            oe |= m
        else:
            val |= m
            late &= ~m
    if (e.pincfg >> 10) & 1:   # DIFF: pin OUT_BASE + 1 mirrors OUT_BASE
        b = e.pinmap & 15
        bm, mm = 1 << b, 1 << ((b + 1) & 15)
        if val & bm:
            val |= mm
            late = (late & ~mm) | (mm if late & bm else 0)
        if oe & bm:
            oe |= mm
    s = set()
    for p in range(16):
        if val >> p & 1:
            s.add((p, late >> p & 1))
        if oe >> p & 1:
            s.add((16 + p, 0))
    return frozenset(s)


# ----- one model run -----

def tx_word(d, k):
    a, b = d & 3, (d >> 2) & 3
    if k == 0:
        return TX_VALUES[a]
    if k == 1:
        return TX_VALUES[b]
    return TX_VALUES[(a + b + k) & 3]


def run(case, env, d):
    prog, pins, tm = case["prog"], case["pins"], case["timing"]
    sc = prog.side_count
    e = Engine()
    e.prog, e.trap = prog.prog_reg(0), prog.trap_reg()
    e.pinmap = pins["out_base"] | pins["set_base"] << 4 | pins["side_base"] << 8 | pins["in_base"] << 12
    e.pincfg = ((pins["out_count"] & 15) | pins["set_count"] << 4 | sc << 7
                | int(prog.side_pindir) << 9 | int(pins["diff"]) << 10 | pins["jmp_pin"] << 12)
    e.shift = (env["in_right"] | env["out_right"] << 1 | int(tm["autopush"]) << 2
               | int(tm["autopull"]) << 3 | (tm["push_thresh"] & 15) << 4
               | (tm["pull_thresh"] & 15) << 8 | int(tm["crc_in"]) << 12 | int(tm["crc_out"]) << 13
               | env["crc32"] << 14 | int(tm["crc_fcs"]) << 15)
    e.timeout = env["timeout"]
    e.crcpoly, e.crcpoly_x = env["poly"], env["polyx"]
    e.restart()
    e.x = env["x"] if tm["x"] is None else tm["x"]
    e.y = env["y"] if tm["y"] is None else tm["y"]
    e.crc = env["crc"] if tm["crc"] is None else tm["crc"]
    has_mac = any(w >> 13 == 4 and w & 16 for w in prog.code)
    mac = Mac()
    mac.en = int(has_mac)
    ram = env["ram"] * 16
    imem = list(prog.code) + [0] * (512 - len(prog.code))

    envm = case["envmask"]
    dlv = (PIN_LEVELS[(d >> 4) & 3], PIN_LEVELS[(d >> 6) & 3])
    kind = env["kind"]
    po = 0
    poe = M16 if kind == 1 else 0
    nw = 0

    def push():
        nonlocal nw
        if len(e.txf) < 4:
            e.txf.append(tx_word(d, nw))
            nw += 1
    for _ in range(env["pre"]):
        push()
    txset = set(env["tx"])
    flags = env["flags0"]
    wires = []      # E1/E2: what each pin reads, per tick (read 2 ticks later)
    high = [9] * 16
    rec = []
    for t in range(TICKS):
        if t in env["flags"]:
            s, c = env["flags"][t]
            flags = (flags | s) & ~c
        if t in txset:
            push()
        if env["rxp"] and t % env["rxp"] == 0 and e.rxf:
            e.rxf.pop(0)
        ext = (env["ext"][t] & envm) | (dlv[0 if t < SEG else 1] & ~envm & M16)
        if kind == 0:
            pin_in = ext
        else:
            pin_in = wires[t - 2] if t >= 2 else ext
        evaluated = not e.delay
        pc = e.pc
        w = imem[e.fetch_index()]
        cancelled = e.annul
        fx = Effects()
        own = mac.en and mac.owner == 0
        e.execute(pin_in, flags, imem, fx, mac if own else None)
        if not own:
            fx.mac_cmd = None
        flags = (flags | fx.flag_set) & ~fx.flag_clr
        if fx.tx_pop:
            e.txf.pop(0)
        if fx.rx_push is not None:
            e.rxf.append(fx.rx_push)
        if has_mac:
            mac.step(True, ram, fx.mac_cmd)
        opp = (opportunities(w, e, sc, bool(cancelled) or not e.stalled) if evaluated else frozenset())
        # the decoder must cover every write the model makes
        for p in range(16):
            if fx.out_mask >> p & 1:
                assert (p, fx.late_val >> p & 1) in opp, ("decoder", t, p, hex(w))
            if fx.oe_mask >> p & 1:
                assert (16 + p, 0) in opp, ("decoder oe", t, p, hex(w))
        npo = (po & ~fx.out_mask) | (fx.out_val & fx.out_mask)
        npoe = (poe & ~fx.oe_mask) | (fx.oe_val & fx.oe_mask)
        ch = []
        for p in range(16):
            if (npo ^ po) >> p & 1:
                ch.append((p, fx.late_val >> p & 1))
            if (npoe ^ poe) >> p & 1:
                ch.append((16 + p, 0))
        po, poe = npo, npoe
        if kind == 1:
            wires.append((po & poe) | (ext & ~poe & M16))
        elif kind == 2:
            low = poe & ~po
            lvl = ext & ~low & M16
            for p in range(16):
                high[p] = high[p] + 1 if lvl >> p & 1 else 0
            wires.append(sum(1 << p for p in range(16) if high[p] > 3))
        rec.append((opp, tuple(ch), pc if (sc and evaluated) else None))
    return rec


# ----- comparison -----

def compare(a, b):
    """Kinds of difference between two runs' records: 1 edge moved, 2
    opportunities differ, 3 side-set instruction differs."""
    kinds = set()
    first = None
    for t, ((oa, ca, pa), (ob, cb, pb)) in enumerate(zip(a, b)):
        if oa != ob:
            kinds.add(2)
            if any(c not in ob for c in ca) or any(c not in oa for c in cb):
                kinds.add(1)
            first = t if first is None else first
        if pa is not None and pb is not None and pa != pb:
            kinds.add(3)
            first = t if first is None else first
    return kinds, first


def check_case(i, seed=SEED, full_enum=None):
    case = gen_program(i, seed)
    t0 = time.time()
    res = analyse(case["prog"], case["tool_cfg"])
    out = dict(i=i, flagged=res.flagged, complete=res.complete, writes=res.writes_pins,
               kinds=[], runs=0)
    if not res.writes_pins:
        out["t"] = time.time() - t0
        return out
    case["envmask"] = env_pins(case["prog"], case["pins"])
    exhaustive = (not res.flagged) if full_enum is None else full_enum
    kinds = set()
    for ei, env in enumerate(case["envs"]):
        # Runs with the same opportunities and side-set PCs form one group; a
        # group keeps the union of its members' changes per tick. Each new run
        # is compared with every group, which covers every pair of runs.
        groups = {}   # signature -> [first d, record with union changes]
        for d in range(NDATA):
            rec = run(case, env, d)
            out["runs"] += 1
            for d0, r0 in groups.values():
                k, tick = compare(r0, rec)
                if k:
                    new = k - kinds
                    kinds |= k
                    if new and (1 in new or "example" not in out):
                        out["example"] = dict(env=ei, d0=d0, d1=d, tick=tick, kinds=sorted(k))
            sig = tuple((o, p) for o, _, p in rec)
            g = groups.get(sig)
            if g is None:
                groups[sig] = [d, [(o, frozenset(c), p) for o, c, p in rec]]
            else:
                g[1] = [(o, cu | frozenset(c), p) for (o, cu, p), (_, c, _) in zip(g[1], rec)]
            if kinds and not exhaustive:
                break
        if kinds and not exhaustive:
            break
    out["kinds"] = sorted(kinds)
    out["t"] = time.time() - t0
    return out


def describe(i, seed=SEED):
    case = gen_program(i, seed)
    p = case["prog"]
    lines = [f"program {i} (seed {seed}): side_count {p.side_count} side_pindir {int(p.side_pindir)} "
             f"wrap {p.wrap_bottom}..{p.wrap_top} trap {p.trap}"]
    lines += [f"  {k:2d}: {t}" for k, (_, t) in enumerate(p.lines)]
    lines.append(f"  pins {case['pins']}")
    lines.append(f"  timing {case['timing']}")
    lines.append(f"  tool told pins: {case['tell_pins']}; tool cfg: {case['tool_cfg'].text()}")
    return "\n".join(lines)


# ----- pytest -----

def _shard_ids():
    if os.environ.get("TTX_FULL"):
        return [(s, SHARDS, COUNT) for s in range(SHARDS)]
    return [(0, 1, int(os.environ.get("TTX_N", QUICK)))]


@pytest.mark.parametrize("shard", _shard_ids(), ids=lambda s: f"{s[0]}of{s[1]}")
def test_unflagged_programs_do_not_move_edges(shard):
    s, ns, count = shard
    seed = int(os.environ.get("TTX_SEED", SEED))
    results = [check_case(i, seed) for i in range(s, count, ns)]
    outdir = os.environ.get("TTX_OUT")
    if outdir:
        os.makedirs(outdir, exist_ok=True)
        with open(os.path.join(outdir, f"shard{s:03d}of{ns}.json"), "w") as f:
            json.dump(dict(seed=seed, shard=s, shards=ns, count=count, results=results), f)
    bad = [r for r in results if r["writes"] and not r["flagged"] and r["kinds"]]
    assert not bad, "counterexamples:\n" + "\n\n".join(
        describe(r["i"], seed) + f"\n  {r['example']}" for r in bad)


# Positive control (added after the rule; not part of the declared count):
# the harness must see the data move something in Judge 3's counterexamples.
# Two are out of its reach by design: r10_lc needs the line decoder (not
# modelled here) and r8_t1b moves an RX push, not a pin.
CONTROL_SKIP = {"r10_lc.pasm", "r8_t1b.pasm"}


def _control(path):
    from pemu.asm import assemble
    prog = assemble(open(path).read())
    for trial in range(12):
        r = random.Random(trial)
        pins = dict(out_base=r.choice([0, 4]), set_base=4 if trial % 2 else r.randrange(16),
                    side_base=r.randrange(16), in_base=r.choice([0, 4]), out_count=r.choice([1, 2, 16]),
                    set_count=r.choice([1, 5]), jmp_pin=r.randrange(16), diff=False)
        tm = dict(autopull=trial % 3 == 0, autopush=trial % 4 == 0, pull_thresh=16 if trial % 5 else 0,
                  push_thresh=16, crc_in=trial % 3 == 1, crc_out=False, crc_fcs=trial % 6 == 5,
                  x=None, y=None, crc=None)
        case = dict(prog=prog, pins=pins, timing=tm, envmask=env_pins(prog, pins))
        for k in range(3):
            env = gen_env(r, k, prog, pins, tm)
            base = run(case, env, 0)
            for d in range(1, NDATA, 7):
                if compare(base, run(case, env, d))[0]:
                    return True
    return False


def test_harness_sees_known_holes():
    ce = os.path.join(HERE, "timing_ce")
    names = sorted(f for f in os.listdir(ce) if f.endswith(".pasm") and f not in CONTROL_SKIP)
    missed = [f for f in names if not _control(os.path.join(ce, f))]
    assert len(names) >= 29 and not missed, missed


def summary(outdir):
    rs, seeds = [], set()
    for fn in sorted(os.listdir(outdir)):
        if fn.endswith(".json"):
            with open(os.path.join(outdir, fn)) as f:
                j = json.load(f)
            seeds.add(j["seed"])
            rs += j["results"]
    rs.sort(key=lambda r: r["i"])
    pw = [r for r in rs if r["writes"]]
    unfl = [r for r in pw if not r["flagged"]]
    fl = [r for r in pw if r["flagged"]]
    ce = [r for r in unfl if r["kinds"]]
    indep = [r for r in fl if not r["kinds"]]
    print(f"seed(s) {sorted(seeds)}; programs {len(rs)} (ids {rs[0]['i']}..{rs[-1]['i']})")
    print(f"no pin writes (not run): {len(rs) - len(pw)}")
    print(f"pin-writing: {len(pw)}; not flagged {len(unfl)}; flagged {len(fl)} "
          f"(incomplete search {sum(not r['complete'] for r in fl)})")
    print(f"model runs: {sum(r['runs'] for r in rs)}; cpu seconds {sum(r['t'] for r in rs):.0f}")
    for k in (1, 2, 3):
        print(f"counterexamples with kind {k}: {sum(k in r['kinds'] for r in ce)}")
    print(f"counterexamples: {len(ce)} {[r['i'] for r in ce][:50]}")
    for r in ce[:20]:
        print(describe(r["i"], sorted(seeds)[0]))
        print("  ", r["example"])
    print(f"flagged but no dependence seen: {len(indep)} of {len(fl)}"
          f" ({100 * len(indep) / max(1, len(fl)):.1f}%)")
    print(f"flagged with dependence seen: kind 1 {sum(1 in r['kinds'] for r in fl)}, "
          f"any {sum(bool(r['kinds']) for r in fl)}")


if __name__ == "__main__":
    if sys.argv[1] == "--summary":
        summary(sys.argv[2])
    elif sys.argv[1] == "--one":
        i = int(sys.argv[2])
        seed = int(sys.argv[3]) if len(sys.argv) > 3 else SEED
        print(describe(i, seed))
        print(check_case(i, seed, full_enum=True))
