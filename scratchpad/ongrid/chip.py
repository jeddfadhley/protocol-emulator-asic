"""Chip-level on-grid measurement: runs existing protocol scenarios on the
Python model (ModelBench), unchanged, and records every engine's own pin
edges with the same anchor rules as ongrid.py (Rec). Used for the programs
the engine-only harness cannot drive (they need the line decoder, the MAC,
the packet RAM or a device on the other end), and as a second source for a
few others.

The engine -> program map comes from wrapping HostApi.setup (no model code
is changed: the wrapper only observes).

Usage (repo root): python3 scratchpad/ongrid/chip.py [-j2] [jobs...]
"""
import asyncio
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.abspath(os.path.join(HERE, "..", "..", "sw"))
sys.path.insert(0, SW)
sys.path.insert(0, HERE)

from pemu import model as M  # noqa: E402
from pemu import timing as T  # noqa: E402
from pemu.hostapi import HostApi  # noqa: E402
import ongrid as O  # noqa: E402

RECS = {}       # id(engine) -> (program name, Rec)
_core = [None]


def install():
    orig_setup = HostApi.setup
    orig_exec = M.Engine.execute
    orig_restart = M.Engine.restart

    async def setup(self, engine, program, origin, cfg):
        await orig_setup(self, engine, program, origin, cfg)
        core = getattr(self, "core", None)
        if core is not None:
            e = core.engines[engine]
            name = getattr(program, "name", "?")
            try:
                tcfg = T.Cfg(autopull=cfg.autopull, autopush=cfg.autopush, pull_thresh=cfg.pull_thresh,
                             push_thresh=cfg.push_thresh, crc_in=cfg.crc_in, crc_out=cfg.crc_out)
            except Exception:
                tcfg = T.Cfg()
            # pc is the program's own word index; ORIGIN only moves where it is fetched
            RECS[id(e)] = (name, O.Rec(list(program.code), O.event_pcs(program, tcfg)))

    def execute(self, pin_in, flags, imem, fx, mac=None):
        r = RECS.get(id(self))
        in_delay, pc = self.delay > 0, self.pc
        orig_exec(self, pin_in, flags, imem, fx, mac)
        if r is not None:
            r[1].feed(self, pc, in_delay, fx)

    def restart(self):
        orig_restart(self)
        r = RECS.get(id(self))
        if r is not None:
            r[1].restart()

    HostApi.setup = setup
    M.Engine.execute = execute
    M.Engine.restart = restart


def scenarios(job):
    """job name -> list of (label, coroutine factory taking a bench)."""
    if job == "lin":
        from pemu.more import lin
        return [(f.__name__, f) for f in lin.SCENARIOS]
    if job == "can":
        from pemu import scenarios_ext as X
        return [(f.__name__, f) for f in (X.can_tx, X.can_arbitration, X.can_busy, X.can_rx, X.can_rx_bad_crc)]
    if job == "can_line":
        from pemu import scenarios_v5 as V
        return [(f.__name__, f) for f in (V.can_rx_line, V.can_rx_line_bad_crc)]
    if job == "usbdev":
        from pemu import usbdev
        return [(f"usb_device_enum seed {s}", lambda b, s=s: usbdev.usb_device_enum(b, seed=s)) for s in (1, 2, 3)] + \
               [("usb_device_robust", usbdev.usb_device_robust)]
    if job == "usbhid":
        from pemu import usbhid
        texts = ["Hello, world!\n", "aaaaaaaaaaaa", "Zz09!@#$%^&*()_+{}|:<>?~", "The quick brown fox 123\n"]
        return [(f"usb_hid_keyboard seed {s} {t!r}", lambda b, s=s, t=t: usbhid.usb_hid_keyboard(b, seed=s, text=t))
                for s, t in zip((1, 2, 3, 4), texts)]
    if job == "dmx":
        from pemu import dmx_bridge
        return [(f"dmx_bridge case {s}", lambda b, s=s: dmx_bridge.case_on(b, s, 4)) for s in (1, 2, 3, 4, 5)]
    if job.startswith("more:"):
        import importlib
        m = importlib.import_module("pemu.more." + job.split(":", 1)[1])
        return [(f.__name__, f) for f in m.SCENARIOS]
    if job == "main":
        from pemu import scenarios as S
        return [(f.__name__, getattr(S, f.__name__)) for f in (S.uart_tx, S.uart_tx_timing, S.spi, S.sd_cmd, S.i2c,
                S.i2c_timeout, S.ws2812, S.usb_ls_tx, S.eth_tx, S.eth_loopback)]
    if job == "ext":
        from pemu import scenarios_ext as X
        return [(f.__name__, f) for f in (X.onewire, X.onewire_absent, X.swd, X.swd_errors, X.ps2, X.ps2_busy,
                                           X.spi_device, X.spi_device_abort)]
    if job.startswith("video:"):
        from pemu import video, vga
        name = job.split(":", 1)[1]
        d = video.Design.load(os.path.join(SW, "designs", name + ".json"))

        async def run(b, d=d):
            await d.setup(b)
            await b.run(2 * vga.FRAME_CLOCKS)
        return [(f"design {name}, 2 frames", run)]
    raise KeyError(job)


def run_job(job):
    install()
    from pemu.bench import ModelBench
    from grids import GRID
    keys = {}    # program -> {"env": {(a, ch): {off: [ex, pats]}}, "frame": ...}
    log = []
    for label, f in scenarios(job):
        RECS.clear()
        b = ModelBench()
        t0 = time.time()
        err = None
        try:
            asyncio.run(f(b))
        except Exception as exc:   # a scenario assertion: keep the edges, note it
            err = f"{type(exc).__name__}: {str(exc)[:200]}"
        n = 0
        for name, rec in RECS.values():
            k = keys.setdefault(name, {"env": {}, "frame": {}})
            for a, fa, ch, off, foff, t in rec.edges:
                ex = dict(pat=label, env="chip", seed=0, tick=t)
                k["env"].setdefault((a, ch), {}).setdefault(off, [ex, set()])[1].add(label)
                k["frame"].setdefault((fa, ch), {}).setdefault(foff, [ex, set()])[1].add(label)
                n += 1
        log.append(dict(scenario=label, seconds=round(time.time() - t0, 1), edges=n, error=err,
                        programs=sorted({nm for nm, _ in RECS.values()})))
        print(job, log[-1], flush=True)
    out = []
    for name, k in keys.items():
        if name not in GRID:
            continue
        B = GRID[name][0]
        out.append(dict(name=name, job=job, B=B,
                        edges=sum(len(v) for v in k["env"].values()),
                        env=O.one(k["env"], B), frame=O.one(k["frame"], B)))
    return dict(job=job, log=log, results=out)


JOBS2 = ["main", "ext", "more:dali", "more:dshot", "more:jtag", "more:hdlc", "more:mdio", "more:limits",
         "more:irda", "more:pdm", "more:i2s", "more:replay"]
JOBS = ["lin", "can", "can_line", "dmx", "usbdev", "usbhid", "video:sunset", "video:plasma", "video:synthwave"]


def main(argv):
    import argparse
    from multiprocessing import Pool
    ap = argparse.ArgumentParser()
    ap.add_argument("jobs", nargs="*")
    ap.add_argument("-j", type=int, default=2)
    ap.add_argument("--out", default=os.path.join(HERE, "chip.json"))
    a = ap.parse_args(argv)
    with Pool(a.j) as p:
        res = p.map(run_job, a.jobs or JOBS)
    with open(a.out, "w") as f:
        json.dump(res, f, indent=1, default=str)
    for r in res:
        for x in r["results"]:
            print(f'{x["name"]:14s} {r["job"]:16s} B={x["B"]:4d} edges={x["edges"]:7d} '
                  f'env ph={x["env"]["max_phases"]} frame ph={x["frame"]["max_phases"]}')


if __name__ == "__main__":
    main(sys.argv[1:])
