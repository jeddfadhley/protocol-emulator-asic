"""Every program on the Basys 3 at full speed, compared edge for edge with the model.

The rule is pre-registered in test/board/declarations/ (board-all). In short:
each unit (a scenario of a shipped program, or a blind hand-in's scenario)
runs on PinBench (sw/pemu/pinbench.py): the Python chip, SPI port and all,
pin for pin. That run gives the chip's input on every clock (the stimulus)
and its outputs on every clock (the reference). The board variant
(fpga/basys3/pemu_basys3_rec.v) plays the same inputs into the chip from
block RAM, from the clock reset is released, at 50 MHz, and records every
output change with its clock number. Pass = the board's record equals the
reference, change for change and clock for clock, and the two CRC-32s over
every clock (inputs as played, outputs) equal the reference's.

    python3 -m pemu.boardall list [--set shipped|main|SET...] [--root DIR --round R]
    python3 -m pemu.boardall ref OUT [-j 4] [--only a,b] [--set ...]   # reference runs
    python3 -m pemu.boardall sim OUT [-j 4] [--only ...]              # HDL stand-in for the board
    python3 -m pemu.boardall board OUT --port /dev/tty...             # the board
    python3 -m pemu.boardall judge OUT [--witness DIR]                # compare, verdicts, witness
    python3 -m pemu.boardall controls OUT                             # negative controls

Hand-ins on other branches, by path (a checkout or `git archive BRANCH stranger`):

    python3 -m pemu.boardall ref OUT5 --set none --root DIR --round round5 --list round5.txt --suffix=-r5
    python3 -m pemu.boardall ref OUTX --set none --root DIR --round xvendor-a --list xvendor-a.txt --suffix=-xv
    python3 -m pemu.boardall ref OUTX --set none --root DIR --round xvendor-b --list xvendor-b.txt --suffix=-xv

A listed decoder without an attempt.py (not handed in yet) is skipped.

OUT/<unit>/ holds ref.pkl.gz (the PinBench record), prog.hex (the player
program), and after a run result.json (+ dump.txt from the board or sim).
"""

import argparse
import asyncio
import gzip
import hashlib
import importlib.util
import json
import os
import pickle
import random
import subprocess
import sys
import time
import traceback

from . import recplay as R
from .pinbench import Capped, PinBench

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.dirname(HERE)
ROOT = os.path.dirname(SW)
PROGRAMS = os.path.join(SW, "programs")

# ------------------------------------------------------------------ capacities (declared)
PLAYER_DEPTH = 32768          # player entries (36 bits each)
RECORDER_DEPTH = 4096         # recorder entries per window (72 bits each)
DT_BITS = 18                  # player entry time field
CLOCK_CAP = 100_000_000       # a run longer than this (2 s at 50 MHz) is cut there (declared)


# ------------------------------------------------------------------ units

class Unit:
    """One board run: a name, its set and author group, and how to run it on a bench."""

    def __init__(self, name, group, author, kind, arg, protocol=None):
        self.name, self.group, self.author, self.kind, self.arg = name, group, author, kind, arg
        self.protocol = protocol

    def __repr__(self):
        return f"Unit({self.name})"


def _shipped_codes():
    """{code: file name} of the shipped programs as the host loads them
    (timing.load_shipped: vga_scene is a template built from its default design)."""
    from .timing import load_shipped
    out = {}
    for f in sorted(os.listdir(PROGRAMS)):
        if f.endswith(".pasm"):
            out[tuple(load_shipped(os.path.join(PROGRAMS, f)).code)] = f[:-5]
    return out


SHIPPED = sorted(f[:-5] for f in os.listdir(PROGRAMS) if f.endswith(".pasm"))


CALLS = ("band", "vga_scene", "plasma", "dmx_bridge", "dac", "i2c_stream", "i2c_stream_fm")
# Shipped programs no scenario loads: a stimulus written for this test (declared)
OWN = ("reflex", "uart_tx_min", "irda_tx_min", "edge_stamp_min", "edge_stamp_any_min", "autobaud")
# Units cut shorter than CLOCK_CAP, decided before any run: their whole
# stimulus needs more player entries than the player holds; the first part fits.
UNIT_CAP = {"c-dac": 420_000, "c-plasma": 400_000}


def shipped_units():
    from .scenarios import SCENARIOS
    out = [Unit(f"s-{fn.__name__}", "shipped", "shipped", "scenario", fn.__name__) for fn in SCENARIOS]
    out += [Unit(f"c-{n}", "shipped", "shipped", "call", n) for n in CALLS]
    out += [Unit(f"o-{n}", "shipped", "shipped", "own", n) for n in OWN]
    return out


# Blind hand-ins on main: stranger/<dir>/attempt.py, by round (author group)
MAIN_ROUNDS = (
    ("test1", "drawn1.txt", ""), ("test2", "draw2.txt", ""), ("sweep", "sweep.txt", ""),
    ("round3", "round3.txt", ""), ("round4", "round4.txt", "-r4"), ("receive", "receive.txt", "-rx"),
)
EXAMPLES = ("example_spi", "example_uart", "example_uart_rx-rx")


def _names(path):
    lines = [ln.strip() for ln in open(path) if ln.strip() and not ln.strip().startswith("#")]
    numbered = [ln for ln in lines if ". " in ln and ln.split(".")[0].strip().isdigit()]
    if numbered:      # a draw file: "N. name" lines only (draw2.txt)
        return [ln.split(". ", 1)[1].strip() for ln in numbered]
    return [ln.split()[0] for ln in lines]


def stranger_units(root=None, rounds=None, author_prefix="blind"):
    """Hand-ins under ROOT/stranger (default: this checkout). `rounds`:
    [(group, list file or None, suffix)]; with a None list file every
    attempt dir ending in the suffix."""
    sdir = os.path.join(root or ROOT, "stranger")
    rounds = rounds or MAIN_ROUNDS
    out, seen = [], set()
    for group, lst, suf in rounds:
        if lst:
            names = [n + suf for n in _names(os.path.join(sdir, lst))]
        else:
            names = sorted(d for d in os.listdir(sdir)
                           if d.endswith(suf) and os.path.exists(os.path.join(sdir, d, "attempt.py")))
        for n in names:
            if n in seen or not os.path.exists(os.path.join(sdir, n, "attempt.py")):
                continue                  # not handed in (yet): nothing to run
            seen.add(n)
            proto = n[:-len(suf)] if suf and n.endswith(suf) else n
            out.append(Unit(f"{group}-{n}", group, f"{author_prefix}:{group}", "attempt",
                            (sdir, n), protocol=proto))
    if not root:
        for n in EXAMPLES:
            out.append(Unit(f"example-{n}", "example", "shipped", "attempt", (sdir, n),
                            protocol=n.replace("example_", "").replace("-rx", "")))
    return out


def all_units(sets=("shipped", "main"), root=None, extra_rounds=None):
    out = []
    if "shipped" in sets:
        out += shipped_units()
    if "main" in sets:
        out += stranger_units()
    if root:
        out += stranger_units(root, extra_rounds, author_prefix="branch")
    return out


# ------------------------------------------------------------------ running a unit on a bench

class _Track:
    """Which shipped programs a run loads (exact code match) and how many
    clocks each engine runs enabled with it."""

    def __init__(self, codes):
        self.codes = codes
        self.loaded = {}         # engine -> name (or "variant:<name>")
        self.ran = {}            # name -> enabled clocks

    def load(self, engine, program):
        name = self.codes.get(tuple(program.code))
        if name is None:
            pn = getattr(program, "name", "?")
            # a shipped program the host builds or patches (a template's constants)
            name = f"{pn} (host-built)" if pn in SHIPPED else f"other:{pn}"
        if engine == "both":
            engs = [0, 1]
        elif isinstance(engine, (list, tuple)):
            engs = list(engine)
        else:
            engs = [engine]
        for e in engs:
            self.loaded[e] = name


class TrackBench(PinBench):
    def __init__(self, track, probe=None, **kw):
        super().__init__(**kw)
        self.track = track
        self.probe = probe

    def _clock(self):
        c = self.core
        en = c.ctrl & 3 | c.ctrl2 << 2
        if en:
            for e, name in self.track.loaded.items():
                if en >> e & 1:
                    self.track.ran[name] = self.track.ran.get(name, 0) + 1
        super()._clock()
        if self.probe:
            self.probe(self)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def _own(b, name):
    """Stimulus written for this test, for shipped programs no scenario loads.
    Each runs in the configuration its header (or its loader) states."""
    from .asm import assemble_file
    from .host import EngineConfig
    from .model import A_PIN_SET
    from .periph import SquareWave
    prog = assemble_file(os.path.join(PROGRAMS, name + ".pasm"))
    if name == "reflex":       # reflexbench.py: OUT = pin 9, IN = pin 11, CLKDIV 0
        b.ui(SquareWave([(1, 37), (0, 23), (1, 101), (0, 9)]), 3)   # IN = ui_in[3]
        await b.setup(0, prog, 0, EngineConfig(clkdiv=0, set_base=9, set_count=1, in_base=11))
        await b.start(1)
        await b.run(20_000)
        return
    if name in ("edge_stamp_min", "edge_stamp_any_min"):    # as scenarios.edge_stamp
        from .scenarios import EDGE_PIN
        b.ui(SquareWave([(1, 37), (0, 53), (1, 11), (0, 99)]), EDGE_PIN - 8)
        await b.setup(0, prog, 0, EngineConfig(clkdiv=0, in_base=EDGE_PIN, autopush=True))
        await b.start(1)
        for _ in range(4):
            await b.run(800)
            await b.drain(0, 4)
        return
    if name == "autobaud":     # pemu/autobaud.py: 0x55 then 4 bytes at 115,200 baud + 2 %
        from . import autobaud as ab
        await ab.run(b, prog, ab.CLK_HZ / (115_200 * 1.02), [0xA7, 0x3C, 0x00, 0xFF], 0.0, 0, 1)
        return
    # uart_tx_min, irda_tx_min: the header's configuration, TX = pin 12, 8 bytes
    if name == "uart_tx_min":
        cfg = EngineConfig(clkdiv=3, out_base=12, set_base=12, set_count=1, out_right=True,
                           pull_thresh=8)
    else:
        cfg = EngineConfig(clkdiv=3, out_base=12, set_base=12, out_count=1, set_count=1,
                           out_right=True, pull_thresh=9)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << 12)
    await b.start(1)
    await b.send(0, [0x55, 0x00, 0xFF, 0xA5, 0x3C, 0x81, 0x7E, 0x01])
    await b.run(8 * 16 * 4 * 12)


def run_unit(u, cap=CLOCK_CAP, selftest=None, probe=None):
    """Run one unit on a TrackBench. Returns (bench, info)."""
    import pemu.bench as pbench
    import pemu.host as phost
    import pemu.hostapi as phostapi
    codes = _shipped_codes()
    track = _Track(codes)
    benches = []

    def factory(*a, **k):
        b = TrackBench(track, probe=probe, cap=cap)
        b.selftest = selftest
        benches.append(b)
        return b

    orig_lw_h, orig_lw_a = phost.load_writes, phostapi.load_writes

    def lw(engine, program, origin=0):
        track.load(engine, program)
        return orig_lw_h(engine, program, origin)

    patched = [(pbench, "ModelBench", pbench.ModelBench)]
    pbench.ModelBench = factory
    phost.load_writes = phostapi.load_writes = lw
    status, seed = "completed", None
    t0 = time.time()
    try:
        if u.kind == "scenario":
            from .scenarios import SCENARIOS
            fn = next(s for s in SCENARIOS if s.__name__ == u.arg)
            asyncio.run(fn(factory()))
        elif u.kind == "own":
            asyncio.run(_own(factory(), u.arg))
        elif u.kind == "call":
            for modname in ("pemu.band", "pemu.spec_audit"):
                m = sys.modules.get(modname) or __import__(modname, fromlist=["x"])
                patched.append((m, "ModelBench", m.ModelBench))
                m.ModelBench = factory
            sys.path.insert(0, os.path.join(SW, "tests"))
            for modname in ("test_dac", "test_i2c_stream"):
                m = __import__(modname)
                patched.append((m, "ModelBench", m.ModelBench))
                m.ModelBench = factory
            _call(u.arg, factory)
        elif u.kind == "attempt":
            sdir, n = u.arg
            judge = _load(os.path.join(sdir, "judge.py"), f"judge_{abs(hash(sdir))}")
            att = _load(os.path.join(sdir, n, "attempt.py"), f"attempt_{n}")
            seed = f"{n}:{judge.beacon_for(n)}"
            asyncio.run(att.scenario(factory(), random.Random(seed)))
    except Capped:
        status = f"cut at the clock cap ({cap:,} clocks)"
    except BaseException as ex:  # noqa: BLE001  the record up to here still counts
        status = f"raised {type(ex).__name__}: {clean(ex)[:160]}"
        if isinstance(ex, KeyboardInterrupt):
            raise
    finally:
        for m, attr, v in patched:
            setattr(m, attr, v)
        phost.load_writes, phostapi.load_writes = orig_lw_h, orig_lw_a
    if not benches:
        raise RuntimeError(f"no bench was made; {status}")
    b = max(benches, key=lambda x: x.cycles)
    info = dict(status=status, seed=seed, clocks=b.cycles, benches=len(benches),
                loaded=sorted(set(track.loaded.values())), ran=track.ran,
                wall_s=round(time.time() - t0, 1))
    return b, info


def _call(name, factory):
    if name == "band":
        from . import band, songs
        asyncio.run(band.play(band.build(songs.GUT_GENUG), 400_000))
    elif name in ("vga_scene", "plasma"):
        from . import video
        design = "synthwave" if name == "vga_scene" else "plasma"

        async def run():
            b = factory()
            d = video.Design.load(os.path.join(SW, "designs", design + ".json"))
            await d.setup(b)
            await b.run(2_000_000)
        asyncio.run(run())
    elif name == "dmx_bridge":
        from . import dmx_bridge
        asyncio.run(dmx_bridge.case_on(factory(), 7, 4))
    elif name == "dac":
        import test_dac
        test_dac.test_pin_is_the_song()
    elif name == "i2c_stream":
        import test_i2c_stream
        asyncio.run(test_i2c_stream.scenario(factory()))
    elif name == "i2c_stream_fm":
        from . import spec_audit
        spec_audit.i2c_stream_run(50e6, "Fm", stretch=3)
    else:
        raise KeyError(name)


def divergence_context(u, t, span=6):
    """The model around clock t (Dromajo-style first-divergence report):
    for clocks t-span .. t+span, the chip's inputs and outputs and, for each
    engine, whether it runs, its PC and the instruction there."""
    from .asm import disassemble
    rows = []

    def probe(b):
        k = b.cycles - 1               # the clock just done
        if t - span <= k <= t + span:
            c = b.core
            en = c.ctrl & 3 | c.ctrl2 << 2
            engs = []
            for i, e in enumerate(c.engines):
                w = c.imem[i][e.fetch_index() % len(c.imem[i])]
                try:
                    txt = disassemble(w, e.side_count)
                except Exception:  # noqa: BLE001
                    txt = "?"
                engs.append(dict(engine=i, enabled=en >> i & 1, pc=e.pc, word=f"{w:04x}", instr=txt))
            rows.append(dict(clock=k, in16=f"{b._last_in:04x}", out24=f"{b._last_out:06x}", engines=engs))
    try:
        run_unit(u, cap=t + span + 1, probe=probe)
    except Exception:  # noqa: BLE001
        pass
    return rows


# ------------------------------------------------------------------ reference files

def ref_path(out, u):
    return os.path.join(out, u.name, "ref.pkl.gz")


def clean(text):
    """No absolute paths in anything that may be published."""
    import re
    text = str(text).replace(ROOT + os.sep, "")
    return re.sub(r"/(?:Users|home|private|tmp|var)/[^\s'\"]*", "<path>", text)


def make_ref(u, out, cap=CLOCK_CAP):
    """Run a unit on the Python chip; write OUT/<unit>/ref.pkl.gz and prog.hex."""
    cap = min(cap, UNIT_CAP.get(u.name, cap))
    d = os.path.join(out, u.name)
    os.makedirs(d, exist_ok=True)
    try:
        b, info = run_unit(u, cap)
    except Exception as ex:  # noqa: BLE001
        info = dict(status=f"no run: {type(ex).__name__}: {ex}", clocks=0,
                    trace=traceback.format_exc()[-2000:], fits=False,
                    excluded=f"the scenario does not run on the model ({clean(f'{type(ex).__name__}: {ex}')[:160]})")
        json.dump(dict(unit=u.name, group=u.group, author=u.author, protocol=u.protocol, **info),
                  open(os.path.join(d, "ref.json"), "w"), indent=1)
        return info
    T = b.cycles
    if T == 0:
        info.update(unit=u.name, group=u.group, author=u.author, protocol=u.protocol, fits=False,
                    excluded="the scenario stops before the first clock")
        json.dump(info, open(os.path.join(d, "ref.json"), "w"), indent=1)
        return info
    reset_in = R.RESET_IN16 | (getattr(b, "reset_strap", 0) << 15)
    late_reset = getattr(b, "late_reset", False)
    rec = dict(in_t=b.in_t, in_v=b.in_v, out_t=b.out_t, out_v=b.out_v, T=T)   # arrays: less memory
    del b
    with gzip.open(ref_path(out, u), "wb") as f:
        pickle.dump(rec, f)
    prog = R.encode(rec["in_t"], rec["in_v"])
    R.check_program(prog, rec["in_t"], rec["in_v"])
    with open(os.path.join(d, "prog.hex"), "w") as f:
        f.write("".join(f"{e:09x}\n" for e in prog))
    ev = R.events(rec["in_t"], rec["in_v"], rec["out_t"], rec["out_v"], T)
    ci, co = R.crcs(rec["in_t"], rec["in_v"], rec["out_t"], rec["out_v"], T)
    info.update(unit=u.name, group=u.group, author=u.author, protocol=u.protocol,
                in_changes=len(rec["in_t"]), out_changes=len(rec["out_t"]),
                prog_entries=len(prog), events=len(ev), windows=-(-len(ev) // RECORDER_DEPTH),
                crc_in=f"{ci:08x}", crc_out=f"{co:08x}",
                ref_sha256=hashlib.sha256(open(ref_path(out, u), "rb").read()).hexdigest())
    info["reset_in"] = f"{reset_in:04x}"
    info["fits"] = len(prog) <= PLAYER_DEPTH and not late_reset
    if late_reset:
        info["excluded"] = "the scenario resets the model's core after the first clock (not through the pins)"
    if len(prog) > PLAYER_DEPTH:
        info["excluded"] = (f"stimulus needs {len(prog):,} player entries; the player holds "
                            f"{PLAYER_DEPTH:,} (inputs cannot be split into windows)")
    json.dump(info, open(os.path.join(d, "ref.json"), "w"), indent=1)
    return info


def load_ref(out, name):
    with gzip.open(os.path.join(out, name, "ref.pkl.gz"), "rb") as f:
        return pickle.load(f)


def read_prog(out, name):
    return [int(x, 16) for x in open(os.path.join(out, name, "prog.hex")).read().split()]


# ------------------------------------------------------------------ counting units

# The protocol each shipped program speaks (sigrok decoder ids where one exists),
# so shipped programs and hand-ins count in one unit. Non-protocol tools
# (edge capture, replay, music, a pin reflex) are their own kind.
PROTOCOL = {
    "autobaud": "uart", "uart_rx": "uart", "uart_tx": "uart", "uart_tx_min": "uart",
    "bert_rx": "bert/prbs", "prbs_tx": "bert/prbs",
    "can_rx": "can", "can_rx_line": "can", "can_tx": "can",
    "dali": "dali", "dht22": "am230x", "dmx_rx": "dmx512", "dmx_bridge_rx": "dmx512",
    "dshot": "dshot", "eth_rx": "ethernet-10base-t", "eth_rx_fcs": "ethernet-10base-t",
    "eth_rx_line": "ethernet-10base-t", "eth_trigger": "ethernet-10base-t",
    "eth_tx": "ethernet-10base-t", "eth_tx_fcs": "ethernet-10base-t",
    "hdlc_rx": "hdlc", "hdlc_tx": "hdlc", "i2c_master": "i2c", "i2c_stream": "i2c", "smbus_pec": "i2c",
    "i2s": "i2s", "irda_rx": "irda", "irda_tx": "irda", "irda_tx_min": "irda", "jtag": "jtag",
    "lin": "lin", "mdio": "mdio", "nec_ir": "ir_nec", "onewire": "onewire_link", "pdm_mic": "pdm",
    "ps2_host": "ps2", "pulse_bits": "pulse-width bits", "qspi_read": "qspi", "quadrature": "quadrature",
    "sbus_rx": "sbus", "sd_cmd": "sdcard_spi", "sent_rx": "sent", "spi_device": "spi", "spi_fast": "spi",
    "spi_master": "spi", "swd": "swd", "usb_fs_rx": "usb_signalling", "usb_ls_dev": "usb_signalling",
    "usb_ls_hid": "usb_signalling", "usb_ls_rx": "usb_signalling", "usb_ls_tx": "usb_signalling",
    "vga_car": "vga", "vga_pixels": "vga", "vga_plasma": "vga", "vga_scene": "vga", "vga_sync": "vga",
    "wiegand": "wiegand", "ws2812": "rgb_led_ws281x", "ws2812_bridge": "rgb_led_ws281x",
    "edge_stamp": "(tool) edge capture", "edge_stamp_any_min": "(tool) edge capture",
    "edge_stamp_min": "(tool) edge capture", "record": "(tool) edge capture",
    "replay": "(tool) replay", "replay_ir": "(tool) replay", "reflex": "(tool) reflex",
    "conductor": "(music)", "dac": "(music)", "drums": "(music)", "edges": "(music)", "synth": "(music)",
    "tone": "(music)",
}
# hand-in directory names that are the same protocol as a sigrok id under another name
ALIAS = {"uart_rx": "uart"}


def unit_protocols(info, u):
    """Protocols a unit exercises: a hand-in's decoder, or the shipped
    programs it ran (loaded and enabled for at least one clock)."""
    if u.kind == "attempt":
        return {ALIAS.get(u.protocol, u.protocol)}
    out = set()
    for name, n in (info.get("ran") or {}).items():
        base = name.split(" ")[0]
        if n > 0 and base in PROTOCOL:
            out.add(PROTOCOL[base])
    return out


def report(out, units):
    """Counts in three units (programs, distinct protocols, authors), per set."""
    rows = []
    for u in units:
        p = os.path.join(out, u.name, "ref.json")
        if not os.path.exists(p):
            continue
        info = json.load(open(p))
        rows.append((u, info))
    progs_ran, progs_inc = set(), set()
    groups = {}
    for u, info in rows:
        inc = bool(info.get("fits"))
        key = "us (examples shown to the agents)" if u.group == "example" else u.author
        g = groups.setdefault(key, dict(units=0, included=0, excluded=[], protocols=set(),
                                             protocols_inc=set(), programs=set()))
        g["units"] += 1
        g["included"] += inc
        if not inc:
            g["excluded"].append((u.name, info.get("excluded") or info.get("status")))
        pr = unit_protocols(info, u)
        g["protocols"] |= pr
        if inc:
            g["protocols_inc"] |= pr
        if u.kind != "attempt":
            for name, n in (info.get("ran") or {}).items():
                base = name.split(" ")[0]
                if n > 0 and base in SHIPPED:
                    g["programs"].add(base)
                    progs_ran.add(base)
                    if inc:
                        progs_inc.add(base)
        else:
            g["programs"].add(u.arg[1])
    return dict(groups=groups, shipped_programs_run=sorted(progs_ran),
                shipped_programs_included=sorted(progs_inc),
                shipped_programs_not_run=sorted(set(SHIPPED) - progs_ran))


# ------------------------------------------------------------------ CLI

def _select(a):
    sets = tuple(a.set.split(",")) if a.set else ("shipped", "main")
    rounds = None
    if a.root:
        rounds = [(a.round or "branch", a.list, a.suffix or "")]
    us = all_units(sets, a.root, rounds)
    if a.only:
        want = set(a.only.split(","))
        us = [u for u in us if u.name in want or u.arg in want or
              (isinstance(u.arg, tuple) and u.arg[1] in want)]
    return us


def _ref_worker(args):
    name, out, sets, root, rounds, cap = args
    us = {u.name: u for u in all_units(sets, root, rounds)}
    info = make_ref(us[name], out, cap)
    return name, info


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cmd")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--set", default="")
    ap.add_argument("--root", help="another checkout (e.g. a worktree of stranger-round5)")
    ap.add_argument("--round", help="group name for --root's hand-ins")
    ap.add_argument("--list", help="list file under ROOT/stranger (default: every dir with --suffix)")
    ap.add_argument("--suffix", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("-j", type=int, default=1)
    ap.add_argument("--cap", type=int, default=CLOCK_CAP)
    ap.add_argument("--port")
    ap.add_argument("--witness")
    ap.add_argument("--bit", help="board: the .bit file programmed into the board (hashed into the ledger)")
    ap.add_argument("--note", help="board: a note for the ledger (HEAD, reruns)")
    ap.add_argument("--source", help="judge: board (default) or sim")
    ap.add_argument("--ledger", help="judge: JSON file with the ledger (bitstream, board, commit)")
    a = ap.parse_args(argv)
    us = _select(a)
    if a.cmd == "list":
        for u in us:
            print(f"{u.name:40s} {u.group:10s} {u.author:16s} {u.kind}")
        print(len(us), "units")
        return 0
    if a.cmd == "ref":
        import concurrent.futures as cf
        os.makedirs(a.out, exist_ok=True)
        sets = tuple(a.set.split(",")) if a.set else ("shipped", "main")
        rounds = [(a.round or "branch", a.list, a.suffix or "")] if a.root else None
        jobs = [(u.name, a.out, sets, a.root, rounds, a.cap) for u in us
                if not os.path.exists(os.path.join(a.out, u.name, "ref.json"))]
        with cf.ProcessPoolExecutor(a.j) as ex:
            for name, info in ex.map(_ref_worker, jobs):
                print(json.dumps({k: info.get(k) for k in ("unit", "status", "clocks", "in_changes", "prog_entries",
                                                           "events", "windows", "wall_s")}), flush=True)
        return 0
    if a.cmd == "report":
        r = report(a.out, us)
        allp, allp_inc = set(), set()
        print("| authors | units | included | programs | distinct protocols (included) |")
        print("|---|---:|---:|---:|---:|")
        for k, g in sorted(r["groups"].items()):
            allp |= g["protocols"]
            allp_inc |= g["protocols_inc"]
            rp = {p for p in g["protocols"] if not p.startswith("(")}
            rpi = {p for p in g["protocols_inc"] if not p.startswith("(")}
            print(f"| {k} | {g['units']} | {g['included']} | {len(g['programs'])} | {len(rp)} ({len(rpi)}) |")
        print(f"\nshipped programs run: {len(r['shipped_programs_run'])} of {len(SHIPPED)}; "
              f"in included units: {len(r['shipped_programs_included'])}")
        print("not run:", r["shipped_programs_not_run"])
        real = {p for p in allp if not p.startswith("(")}
        real_inc = {p for p in allp_inc if not p.startswith("(")}
        print(f"distinct protocols, all sets: {len(real)} ({len(real_inc)} in included units), "
              f"plus {len(allp - real)} non-protocol kinds: {sorted(allp - real)}")
        for k, g in sorted(r["groups"].items()):
            for name, why in g["excluded"]:
                print(f"excluded: {name}: {why}")
        return 0
    from . import boardall_run
    return boardall_run.main(a, us)


if __name__ == "__main__":
    sys.exit(main())
