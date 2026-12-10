"""On-grid measurement for every shipped pin-writing program configuration.

See DEFINITION.md. Runs the reference model's engine (sw/pemu/model.py,
unchanged) and records every output edge (a change of an OUT or OE bit the
engine writes) and its offset in engine ticks from the last *anchor*:

  * restart (tick 0);
  * the completion of a WAIT, blocking PULL/PUSH, autopull OUT or autopush IN
    that stalled on the tick before (one that completes on its first
    evaluation is NOT an anchor, so data-dependent arrival is not hidden);
  * a WAIT timeout trap;
  * an evaluation of an event decision (jmp/skip on a flag or FIFO level)
    whose outcome differs from that instruction's previous outcome (the
    environment changed; in a steady environment this never fires).

MAC stalls (mput/mget) are internal and never anchor.

For a grid period B (grids.py: the protocol's bit period, from the program
text), each (anchor site, channel) gets its residue set {offset mod B}.
Reference residues are those seen with *constant* TX words (0x0000, 0xFFFF,
0xAAAA, 0x5555); an edge whose residue no constant-data run produced on the
same anchor site and channel is data-placed, and its distance to the
nearest reference residue is the off-grid offset.

Usage (repo root):  python3 scratchpad/ongrid/ongrid.py [-j2] [--ticks N] [names...]
"""
import json
import os
import random
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.abspath(os.path.join(HERE, "..", "..", "sw"))
sys.path.insert(0, SW)
sys.path.insert(0, HERE)

from pemu import timing as T  # noqa: E402
from pemu.asm import OP_PUSHPULL  # noqa: E402
from pemu.host import EngineConfig  # noqa: E402
from pemu.model import Effects, Engine  # noqa: E402

PATTERNS = {
    "const0": lambda r: 0x0000,
    "constF": lambda r: 0xFFFF,
    "constA": lambda r: 0xAAAA,
    "const5": lambda r: 0x5555,
    "random": lambda r: r.randrange(1 << 16),
    "fields": lambda r: r.randrange(1 << 16) & r.choice((0xFFFF, 0xF00F, 0xC003, 0x00FF, 0xFF00)),
    "nibble": lambda r: r.choice((0x0F0F, 0xF0F0, 0x00FF, 0xFF00, 0x0000, 0xFFFF)),
    "runs": lambda r: r.choice((0xFFFF, 0xFE00, 0x01FF, 0x7FFF, 0x003F, 0xFC00)),  # stuffing triggers
    "small": lambda r: r.randrange(16),
    "onehot": lambda r: 1 << r.randrange(16),
}
ENVS = ("quiet0", "quiet1", "quietR", "rare", "starve", "random")


def is_mac(word):
    return word >> 13 == OP_PUSHPULL and bool(word & 16)


def event_pcs(prog, cfg):
    out = set()
    for pc in range(len(prog.code)):
        if T.step_info(prog, cfg, (pc, "X0", "Y0", "C0", 0, 0, 0, 0, 0, 0)).fork == "event":
            out.add(pc)
    return out


def is_pull(word):
    """An explicit PULL (blocking or not), not mput/mget."""
    return word >> 13 == OP_PUSHPULL and not word & 16 and bool(word & 128)


class Rec:
    """Edge and anchor recorder for one engine; feed() once per engine tick.
    Two anchor rules run side by side:
      env:   restart, a real stall's end, a timeout trap, a changed event decision
      frame: env, plus the completion of every explicit PULL (a new command,
             byte or frame from the host), stalled or not."""

    def __init__(self, code, events):
        self.code, self.events = code, events
        self.t = 0
        self.out = self.oe = 0
        self.edges = []          # (env anchor, frame anchor, channel, env offset, frame offset, tick)
        self.nanch = 0
        self.restart()

    def restart(self):
        self.anchor, self.anchor_t = ("start", 0), self.t
        self.fanchor, self.fanchor_t = ("start", 0), self.t
        self.stall_pc = None
        self.last_outcome = {}

    def feed(self, e, pc, in_delay, fx):
        t = self.t
        self.t += 1
        # anchors first: an anchor's own write on its completion tick is
        # offset 0 of the new segment (as in sw/pemu/timing.py)
        if not (in_delay or pc >= len(self.code)):
            stalled = e.stalled and not fx.ev_timed_out
            completed = not e.stalled
            new = None
            if completed and self.stall_pc == pc and not is_mac(self.code[pc]):
                new = ("wait", pc)
            elif fx.ev_timed_out:
                new = ("trap", pc)
            elif completed and pc in self.events:
                outcome = (e.pc, e.annul)
                prev = self.last_outcome.get(pc)
                self.last_outcome[pc] = outcome
                if prev is not None and prev != outcome:
                    new = ("event", pc)
            if new:
                self.anchor, self.anchor_t = new, t
                self.fanchor, self.fanchor_t = new, t
                self.nanch += 1
            elif completed and is_pull(self.code[pc]):
                self.fanchor, self.fanchor_t = ("pull", pc), t
            self.stall_pc = pc if stalled else None
        else:
            self.stall_pc = None
        nout = (self.out & ~fx.out_mask) | (fx.out_val & fx.out_mask)
        noe = (self.oe & ~fx.oe_mask) | (fx.oe_val & fx.oe_mask)
        dout, doe = nout ^ self.out, noe ^ self.oe
        self.out, self.oe = nout, noe
        if dout or doe:
            off, foff = t - self.anchor_t, t - self.fanchor_t
            for b in range(16):
                if (dout >> b) & 1:
                    self.edges.append((self.anchor, self.fanchor, "o%d" % b, off, foff, t))
                if (doe >> b) & 1:
                    self.edges.append((self.anchor, self.fanchor, "e%d" % b, off, foff, t))


def run(prog, cfg, events, env_seed, data_seed, ticks, pattern, env, hx, hy, hc, timeout, crcpoly):
    """One engine-level run. Pins, flags and FIFO timing come from env_seed
    only; TX word values from data_seed only."""
    renv, rdat = random.Random(env_seed), random.Random(data_seed)
    ec = EngineConfig(out_base=0, out_count=4, set_base=5, set_count=3, side_base=9,
                      autopull=cfg.autopull, autopush=cfg.autopush, pull_thresh=cfg.pull_thresh,
                      push_thresh=cfg.push_thresh, crc_in=cfg.crc_in, crc_out=cfg.crc_out)
    e = Engine()
    e.prog = prog.prog_reg(0)
    e.trap = prog.trap_reg()
    e.pinmap, e.pincfg, e.shift = ec.pinmap(), ec.pincfg(prog), ec.shift()
    e.timeout = timeout
    e.crcpoly = crcpoly
    e.restart()
    e.x, e.y, e.crc = hx, hy, hc
    imem = list(prog.code) + [0] * (512 - len(prog.code))
    gen = PATTERNS[pattern]
    if env == "random":
        pin_in = renv.randrange(1 << 16)
        p_pin, p_flag, p_tx, p_rx = (renv.choice([0.002, 0.02, 0.2]) for _ in range(4))
    elif env == "rare":
        pin_in = renv.randrange(1 << 16)
        p_pin, p_flag, p_tx, p_rx = 0.001, 0.0, 1.0, 1.0
    elif env == "starve":
        pin_in = renv.randrange(1 << 16)
        p_pin, p_flag, p_tx, p_rx = 0.001, 0.0, 0.002, 1.0
    else:
        pin_in = {"quiet0": 0, "quiet1": 0xFFFF, "quietR": renv.randrange(1 << 16)}[env]
        p_pin, p_flag, p_tx, p_rx = 0.0, 0.0, 1.0, 1.0
    flags = renv.randrange(256) if env == "quietR" else 0
    rec = Rec(prog.code, events)
    for _ in range(ticks):
        for p in range(16):
            if p_pin and renv.random() < p_pin:
                pin_in ^= 1 << p
        if p_flag and renv.random() < p_flag:
            flags |= 1 << renv.randrange(8)
        if p_flag and renv.random() < p_flag:
            flags &= ~(1 << renv.randrange(8))
        if len(e.txf) < 4 and renv.random() < p_tx:
            e.txf.append(gen(rdat))
        if e.rxf and renv.random() < p_rx:
            e.rxf.pop(0)
        in_delay = e.delay > 0
        pc = e.pc
        fx = Effects()
        e.execute(pin_in, flags, imem, fx, None)
        flags = (flags | fx.flag_set) & ~fx.flag_clr
        if fx.tx_pop:
            e.txf.pop(0)
        if fx.rx_push is not None:
            e.rxf.append(fx.rx_push)
        rec.feed(e, pc, in_delay, fx)
    return rec


def host_choices(cfg, rnd):
    """Host-set X, Y, CRC, wait timeout, CRC poly: configuration, so one grid
    per choice."""
    out = []
    for i in range(3):
        hx = cfg.x if cfg.x is not None else (rnd.randrange(24) if i else 7)
        hy = cfg.y if cfg.y is not None else (rnd.randrange(24) if i else 7)
        hc = cfg.crc if cfg.crc is not None else (rnd.randrange(24) if i else 7)
        tmo = 0xFFFF if i == 0 else rnd.randrange(8, 300)
        out.append((hx, hy, hc, tmo, rnd.randrange(1 << 16)))
    return out


def collect_engine(prog, cfg, ticks, seeds):
    events = event_pcs(prog, cfg)
    rnd = random.Random(sum(map(ord, prog.name)))
    groups = []
    for hc in host_choices(cfg, rnd):
        keys, fkeys = defaultdict(dict), defaultdict(dict)
        nedges = nanch = 0
        for env in ENVS:
            for s in range(seeds):
                env_seed = random.Random(f"{prog.name}/{env}/{s}/{hc}").randrange(1 << 32)
                for pat in PATTERNS:
                    rec = run(prog, cfg, events, env_seed, random.Random(f"{env_seed}/{pat}").randrange(1 << 32),
                              ticks, pat, env, *hc)
                    nedges += len(rec.edges)
                    nanch += rec.nanch
                    for a, fa, ch, off, foff, t in rec.edges:
                        ex = dict(pat=pat, env=env, seed=s, tick=t)
                        keys[(a, ch)].setdefault(off, [ex, set()])[1].add(pat)
                        fkeys[(fa, ch)].setdefault(foff, [ex, set()])[1].add(pat)
        groups.append(dict(host=hc, keys=keys, fkeys=fkeys, edges=nedges, anchors=nanch))
    return groups


def residues(keys, B, only=None):
    """{(anchor, channel): sorted residues mod B}; only: restrict to edges
    some run with that data pattern produced."""
    out = {}
    for k, offs in keys.items():
        r = sorted({o % B for o, (x, pats) in offs.items() if only is None or only in pats})
        if r:
            out[k] = r
    return out


def ref_check(keys, B):
    """Edges whose residue no constant-data run produced on the same anchor
    site and channel: (count of such offsets, worst distance, example)."""
    n, worst, ex = 0, 0, None
    for k, offs in keys.items():
        ref = {o % B for o, (x, pats) in offs.items() if pats & {"const0", "constF"}}
        if not ref:
            ref = {min(offs) % B}   # no constant-data edge here: measure from the first edge
        for o, (x, pats) in sorted(offs.items()):
            r = o % B
            if r in ref:
                continue
            d = min(min((r - q) % B, (q - r) % B) for q in ref)
            n += 1
            if d > worst:
                worst, ex = d, dict(site=f"{k[0][0]}@pc{k[0][1]}", channel=k[1], offset=o, residue=r,
                                    ref_residues=sorted(ref)[:12], **x)
    return n, worst, ex


def keyname(k):
    return f"{k[0][0]}@pc{k[0][1]}|{k[1]}"


def one(keys, B):
    per = residues(keys, B)
    n, wd, ex = ref_check(keys, B)
    mx = max((len(v) for v in per.values()), default=0)
    wk = max(per, key=lambda k: len(per[k])) if per else None
    cex = None
    if wk is not None and len(per[wk]) > 1:
        # the earliest edge on each residue of the worst site, for a concrete counterexample
        first = {}
        for o, (x, pats) in sorted(keys[wk].items()):
            first.setdefault(o % B, dict(offset=o, **x))
        cex = dict(site=keyname(wk), residues=per[wk][:16], edges=[first[r] for r in sorted(first)][:6])
    const = {p: max((len(v) for v in residues(keys, B, p).values()), default=0) for p in ("const0", "constF")}
    return dict(max_phases=mx, const_phases=const, data_placed=n, worst_off=wd, example=ex, worst_site=cex,
                phases={keyname(k): (v if len(v) <= 16 else f"{len(v)} residues") for k, v in per.items()})


def summarise(groups, B):
    rows = []
    for g in groups:
        rows.append(dict(host=list(g["host"]), edges=g["edges"], anchors=g["anchors"],
                         env=one(g["keys"], B), frame=one(g["fkeys"], B)))
    return rows


def job(args):
    name, ticks, seeds = args
    from grids import GRID
    prog = T.load_shipped(os.path.join(SW, "programs", name + ".pasm"))
    out = []
    for cfg in T.shipped_cfgs(prog.name):
        res = T.analyse(prog, cfg)
        if not res.writes_pins:
            continue
        groups = collect_engine(prog, cfg, ticks, seeds)
        B = GRID[name][0]
        out.append(dict(name=name, cfg=cfg.text(), flagged=bool(res.flags), B=B,
                        edges=sum(g["edges"] for g in groups), groups=summarise(groups, B)))
    return out


def main(argv):
    import argparse
    from multiprocessing import Pool
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*")
    ap.add_argument("-j", type=int, default=2)
    ap.add_argument("--ticks", type=int, default=20000)
    ap.add_argument("--seeds", type=int, default=2)
    ap.add_argument("--out", default=os.path.join(HERE, "engine.json"))
    a = ap.parse_args(argv)
    names = a.names or sorted(f[:-5] for f in os.listdir(os.path.join(SW, "programs")) if f.endswith(".pasm"))
    with Pool(a.j) as p:
        allres = p.map(job, [(n, a.ticks, a.seeds) for n in names])
    flat = [r for rs in allres for r in rs]
    with open(a.out, "w") as f:
        json.dump(flat, f, indent=1, default=str)
    for r in flat:
        g = r["groups"]
        print(f'{r["name"]:14s} {"F" if r["flagged"] else "-"} B={r["B"]:4d} edges={r["edges"]:7d} '
              f'env ph={[x["env"]["max_phases"] for x in g]} frame ph={[x["frame"]["max_phases"] for x in g]}', flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
