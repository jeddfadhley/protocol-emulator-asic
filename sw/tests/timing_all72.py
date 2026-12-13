"""A checked timing verdict for every shipped program (goal A).

Rule (written and pushed before the declared run): sw/tests/TIMING-ALL72.md.
Results: sw/tests/TIMING-ALL72-RESULTS.md (branch timing-all72 only).

Each shipped program (sw/programs/*.pasm, 72 files, 73 configurations) runs on
the Python model's engine, alone, in its real configuration (taken from a model
run of the program's own scenario or test, or declared below where none
exists), in several environments, for many data values. Per tick we record the
write opportunities (decoded here from the ISA, checked against the model's
writes), the observed output changes, and with side-set the PC, as in the
timing tool cross-check (branch timing-tool-crosscheck); this file copies that
approach and imports nothing from it. The timing tool is imported only for its
verdict and for the coverage targets (flagged lines, write sites).

Not a pytest module (the name does not start with test_): the full run is long.

    python3 tests/timing_all72.py record OUT            # traces from the scenarios
    python3 tests/timing_all72.py run OUT [--jobs N] [--only p1,p2] [--dev]
    python3 tests/timing_all72.py controls OUT          # positive controls
    python3 tests/timing_all72.py summary OUT           # verdict table (markdown)
"""

import asyncio
import copy
import glob
import gzip
import json
import os
import pickle
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.join(HERE, "..")
sys.path.insert(0, SW)
sys.path.insert(0, HERE)

from pemu.model import Effects, Engine, Mac, nfield  # noqa: E402
from pemu import timing as T  # noqa: E402  (verdict and coverage targets only)

PROGRAMS = os.path.join(SW, "programs")
M16 = 0xFFFF
SEED = 20261213                 # the declared run
DEV_SEED = 7                    # development only (rule, "Development")
VALUES = (0x0000, 0xFFFF, 0x5555, 0xAAAA, 0x0001, 0x8000)
PIN_LEVELS = (0x0000, 0xFFFF, 0x5555, 0xAAAA)
N_STRUCT = 216                  # 6^3: the first three payload words
N_RANDOM_FLAGGED = 64
N_RANDOM_A = 128
WINDOW = 8000
DEV_PROGRAMS = ("uart_tx", "eth_tx", "spi_device", "tone", "ws2812_bridge", "i2c_stream", "uart_rx")


# =====================================================================================
# Declarations (the rule's tables, in code). Every split cites the program header.
# =====================================================================================

def _frames_len16(words, head, n_words):
    """Split a stream of frames: `head` control words, then n_words(head
    words) payload words. Returns per-word H masks (0 = control)."""
    masks, i = [], 0
    while i < len(words):
        h = words[i:i + head]
        masks += [0] * len(h)
        i += len(h)
        if len(h) < head:
            break
        n = n_words(h)
        masks += [M16] * min(n, len(words) - i)
        i += n
    return masks


def split_eth_tx(w):
    # word 0 = number of bits - 1 (L), then the bits LSB first (H)
    return _frames_len16(w, 1, lambda h: (h[0] + 1 + 15) // 16)


def split_eth_tx_fcs(w):
    # CRC preset V, CRC preset H (H: values only), bits - 1 (L), then the bits (H)
    masks, i = [], 0
    while i + 2 < len(w):
        masks += [M16, M16, 0]
        n = (w[i + 2] + 1 + 15) // 16
        i += 3
        masks += [M16] * min(n, len(w) - i)
        i += n
    return masks + [M16] * (len(w) - len(masks))


def split_jtag(w):
    # command word n - 1 (L, n = 1..64), then ceil(n / 8) words of TMS/TDI pairs (H)
    return _frames_len16(w, 1, lambda h: ((h[0] & 63) + 1 + 7) // 8)


def split_mdio(w):
    # header: [15:13] start + opcode high bit decide read (>= 0x6000) or write (L);
    # [12:0] opcode low bit, PHY, register, turnaround (H); a write adds a data word (H)
    masks, i = [], 0
    while i < len(w):
        masks.append(0x1FFF)
        rd = w[i] >= 0x6000
        i += 1
        if not rd and i < len(w):
            masks.append(M16)
            i += 1
    return masks


def split_swd(w):
    # command [5:0] n - 1, [6] read (L); [15:7] unused (H); a write: ceil(n/16) words (H)
    masks, i = [], 0
    while i < len(w):
        c = w[i]
        masks.append(0xFF80)
        i += 1
        if not (c >> 6 & 1):
            n = ((c & 63) + 1 + 15) // 16
            masks += [M16] * min(n, len(w) - i)
            i += n
    return masks


def split_qspi(w):
    # n1 - 1 (L), n1 / 16 command/address words (H), nd - 1 (L), nq - 1 (L)
    masks, i = [], 0
    while i < len(w):
        n1 = w[i] + 1
        masks.append(0)
        i += 1
        k = min(n1 // 16, len(w) - i)
        masks += [M16] * k
        i += k
        k = min(2, len(w) - i)
        masks += [0] * k
        i += k
    return masks


def split_onewire(w):
    # [0] RESET (L); [8:1] ~data and [15:9] unused (H)
    return [0xFFFE] * len(w)


def split_i2c(w):
    # [15] START, [5] STOP (L); [14:7] ~data, [6] ~ack, [4:0] unused (H)
    return [0x7FDF] * len(w)


def split_lin(w):
    # [7:0] ~byte (H); [8] last byte (L); [15:9] unused (H)
    return [0xFEFF] * len(w)


def split_ps2(w):
    # host to device: [8:0] ~(byte | parity << 8) (H); [9] stop, [15] marker,
    # [14:10] (L: the frame's fixed bits and marker)
    return [0x01FF] * len(w)


def split_can_tx(w):
    # word 0 = bits - 1 (L); then 2 bits per CAN bit [level, monitor], LSB first:
    # level bits (even positions) H, monitor bits (odd positions) L
    base = _frames_len16(w, 1, lambda h: ((h[0] + 1) * 2 + 15) // 16)
    return [0x5555 if m else 0 for m in base]


def split_usb_dev(w):
    # staged packet: SYNC | PID << 8 (L), bit length 8 * len (L), then payload bytes (H)
    masks, i = [], 0
    while i < len(w):
        if (w[i] & 0xFF) == 0x80 and i + 1 < len(w):
            n = (w[i + 1] // 8 + 1) // 2
            masks += [0, 0]
            i += 2
            k = min(n, len(w) - i)
            masks += [M16] * k
            i += k
        else:
            masks.append(0)
            i += 1
    return masks


def split_all(w):
    return [M16] * len(w)


def usb_ls_tx_payload(word, val):
    """usb_ls_tx: 8 line states per word, 2 bits each (J 2, K 1, SE0 0, 3 = end of
    packet). The end marker is control (L); a J/K/SE0 state is payload (H): it
    is replaced by a state from {0, 1, 2} chosen by the payload value."""
    out = 0
    for s in range(8):
        sh = 14 - 2 * s
        st = word >> sh & 3
        if st != 3:
            st = (val >> sh & 3) % 3
        out |= st << sh
    return out


S = {}   # program name -> declaration


def decl(name, cls, sources=(), split=None, window=WINDOW, bound=None, formula=None, cfg=None,
         note="", vacuous=False, payload=None, schedule="instr"):
    S[name] = dict(cls=cls, sources=list(sources), split=split, window=window, bound=bound,
                   formula=formula, cfg=cfg, note=note, vacuous=vacuous, payload=payload,
                   schedule=schedule)


def scen(*names):
    return [("scenario", n) for n in names]


# --- class A: the 17 the tool does not flag (no split: every TX bit and data pin is data)
# (fixed after the declared run: dshot, pdm_mic, prbs_tx, spi_fast named scenarios that do not
# exist and recorded no segment; these are the scenarios that load them. RESULTS, deviations)
for _n, _src in (("dshot", "dshot300"), ("i2s", "i2s"), ("irda_tx", "irda_tx"), ("pdm_mic", "pdm_sine"),
                 ("prbs_tx", "bert_loopback"), ("sd_cmd", "sd_cmd"), ("spi_fast", "spi_25mhz"),
                 ("spi_master", "spi"), ("uart_tx", "uart_tx"), ("vga_pixels", "vga"),
                 ("vga_plasma", None), ("vga_sync", "vga"), ("ws2812", "ws2812")):
    decl(_n, "A", scen(_src) if _src else [])
S["vga_plasma"]["sources"] = [("call", "plasma")]
# no scenario loads these: configuration from the loader module or the header (cited)
decl("dac", "A", [("call", "dac")])
decl("reflex", "A", cfg=dict(set_base=9, set_count=1, in_base=11))            # pemu/reflexbench.py:65, header
decl("irda_tx_min", "A", cfg=dict(out_base=0, set_base=0, out_count=1, set_count=1,
                                  out_right=True, pull_thresh=9))               # header
decl("uart_tx_min", "A", cfg=dict(out_base=0, set_base=0, set_count=1, out_right=True,
                                  pull_thresh=8))                               # header

# --- class B: only declared control fields move edges
decl("eth_tx", "B", scen("eth_tx", "eth_loopback"), split_eth_tx)
decl("eth_tx_fcs", "B", scen("eth_tx_fcs", "eth_loopback_fcs"), split_eth_tx_fcs)
decl("jtag", "B", scen("jtag", "jtag_edge"), split_jtag)
decl("mdio", "B", scen("mdio", "mdio_absent"), split_mdio)
decl("swd", "B", scen("swd", "swd_errors"), split_swd)
decl("qspi_read", "B", scen("qspi", "qspi_too_slow"), split_qspi)
decl("onewire", "B", scen("onewire", "onewire_absent"), split_onewire, window=50_000)
decl("usb_ls_tx", "B", scen("usb_ls_tx", "usb_loopback"), split_all, payload=usb_ls_tx_payload)
decl("i2c_master", "B", scen("i2c", "i2c_timeout"), split_i2c)
decl("smbus_pec", "B", scen("smbus_pec", "smbus_pec_errors"), split_i2c)

# --- class C: edges follow the input line; TX payload cannot move them
decl("can_rx", "C", scen("can_rx", "can_rx_bad_crc"), split_all, vacuous=True)
decl("can_rx_line", "C", scen("can_rx_line", "can_rx_line_bad_crc"), split_all, vacuous=True)
decl("can_tx", "C", scen("can_tx", "can_arbitration"), split_can_tx, note="B and C")
decl("dali", "C", scen("dali", "dali_broken_answer"), split_all, window=50_000)
decl("dht22", "C", scen("dht22", "dht22_absent"), split_all, window=50_000)
decl("lin", "C", scen("lin", "lin_bad_headers"), split_lin, window=50_000)
decl("ps2_host", "C", scen("ps2", "ps2_busy"), split_ps2, window=50_000)
decl("spi_device", "C", scen("spi_device", "spi_device_abort"), split_all)
decl("usb_ls_dev", "C?", scen("usb_device_enum", "usb_device_robust"), split_usb_dev, window=50_000)
decl("usb_ls_hid", "C?", scen("usb_hid_keyboard"), split_usb_dev, window=50_000)

# --- class D: the data is the timing
decl("drums", "D", [("call", "band")], split_all)
decl("edges", "D", [("call", "band")], split_all, formula="edges")
decl("replay", "D", scen("replay", "replay_min_gap"), split_all, formula="replay")
decl("replay_ir", "D", scen("replay_ir"), split_all)
decl("synth", "D", scen("midi_synth"), split_all, formula="synth")
decl("tone", "D", scen("music_box", "music_three_voices"), split_all, formula="tone")
decl("vga_car", "D", [("call", "vga_scene")], split_all, note="data: TX words and the packet RAM car records")
decl("vga_scene", "D", [("call", "vga_scene")], split_all)

# --- class E: bounded (bound B(t), t = the earliest tick of the k-th event over the data
# values, from the start of the window; env: the environment dict)
decl("ws2812_bridge", "E", [("call", "dmx_bridge")], split_all, schedule="edges:side",
     bound=lambda t, env: t // 10 + 3)
decl("hdlc_tx", "E", scen("hdlc_tx", "hdlc_loopback"), split_all, schedule="edges:side",
     bound=lambda t, env: 20 * (t // 100) + 20)
decl("i2c_stream", "E", [("call", "i2c_stream"), ("call", "i2c_stream_fm")], split_all,
     bound=lambda t, env: (env.get("rise", 0) + 2) * (t // 11 + 1))

# --- N/A: programs that write no pin (filled in from the tool below)


def shipped():
    """[(config name, program name, path, tool Cfg)] for all 73 configurations."""
    out = []
    for path in sorted(glob.glob(os.path.join(PROGRAMS, "*.pasm"))):
        name = os.path.splitext(os.path.basename(path))[0]
        cfgs = T.shipped_cfgs(name)
        for c in cfgs:
            label = name if len(cfgs) == 1 else f"{name} ({c.text()})"
            out.append((label, name, path, c))
    return out


# =====================================================================================
# Trace recorder: a model run of the program's scenario, per engine tick
# =====================================================================================

class _Stop(BaseException):
    pass


def _source_call(kind, name):
    """A zero-argument callable that runs one model scenario or test."""
    from pemu.bench import ModelBench
    if kind == "scenario":
        from pemu.scenarios import SCENARIOS
        fn = next(s for s in SCENARIOS if s.__name__ == name)
        return lambda: asyncio.run(fn(ModelBench()))
    if name == "band":
        from pemu import band, songs
        return lambda: asyncio.run(band.play(band.build(songs.GUT_GENUG), 400_000))
    if name in ("vga_scene", "plasma"):
        from pemu import video
        design = "synthwave" if name == "vga_scene" else "plasma"

        async def run():
            b = ModelBench()
            d = video.Design.load(os.path.join(SW, "designs", design + ".json"))
            await d.setup(b)
            await b.run(2_000_000)
        return lambda: asyncio.run(run())
    if name == "dmx_bridge":
        from pemu import dmx_bridge
        return lambda: asyncio.run(dmx_bridge.case_on(ModelBench(), 7, 4))
    if name == "dac":
        import test_dac  # noqa: F401  (sw/tests)
        return test_dac.test_pin_is_the_song
    if name == "i2c_stream":
        import test_i2c_stream
        return lambda: asyncio.run(test_i2c_stream.scenario(ModelBench()))
    if name == "i2c_stream_fm":
        from pemu import spec_audit
        return lambda: spec_audit.i2c_stream_run(50e6, "Fm", stretch=3)
    raise KeyError(name)


def record(kind, name, targets, window):
    """Run one source with the model instrumented. Returns {program name: trace}
    for the first run of each target program, cut at `window` engine ticks."""
    import pemu.hostapi as hostapi
    import pemu.model as model
    state = dict(core=None)
    armed = {}       # engine index -> program name (setup seen, segment not started)
    seg = {}         # engine index -> trace dict being recorded
    done = {}
    orig_setup = hostapi.HostApi.setup
    orig_clock = model.Core.clock
    orig_exec = model.Engine.execute

    async def setup(self, engine, program, origin, cfg):
        await orig_setup(self, engine, program, origin, cfg)
        if seg.get(engine) is not None:
            _finish(engine)
        armed[engine] = (program.name, list(program.code), origin)

    def _finish(i):
        t = seg.pop(i)
        if t["prog"] not in done and t["prog"] in targets:
            done[t["prog"]] = t

    def execute(self, pin_in, flags, imem, fx, mac=None):
        core = state["core"]
        i = next((k for k, e in enumerate(core.engines) if e is self), None)
        t = seg.get(i)
        if t is None and i in armed and (self.time == 0):
            pname, code, origin = armed.pop(i)
            if pname in targets and pname not in done:
                snap = copy.deepcopy(self)
                t = seg[i] = dict(prog=pname, code=code, origin=origin, source=f"{kind}:{name}",
                                  engine=i, snap=snap, imem=list(imem),
                                  pin_out=core.pin_out, pin_oe=core.pin_oe, line_en=core.lines[i].en,
                                  mac=copy.deepcopy(core.mac) if core.mac.owner == i and core.mac.en else None,
                                  ram=list(core.ram), ticks=[], last_flags=None, last_set=0, last_clr=0,
                                  push_acc=list(snap.txf), pop_acc=0, clkdiv=self.clkdiv)
        if t is not None:
            if t["last_flags"] is None:
                eset, eclr = flags, 0     # the flags at the start: env sets them
                t["flags0"] = flags
                eset = 0
            else:
                pred = (t["last_flags"] & ~t["last_clr"]) | t["last_set"]
                eset, eclr = flags & ~pred & 0xFF, pred & ~flags & 0xFF
            t["ticks"].append((pin_in, eset, eclr, t["push_acc"], t["pop_acc"]))
            t["push_acc"], t["pop_acc"] = [], 0
        r = orig_exec(self, pin_in, flags, imem, fx, mac)
        if t is not None:
            t["last_flags"], t["last_set"], t["last_clr"] = flags, fx.flag_set, fx.flag_clr
            t["_pop"] = fx.tx_pop
            t["_rxpush"] = fx.rx_push is not None
            if len(t["ticks"]) >= window:
                _finish(i)
                if all(p in done for p in targets):
                    raise _Stop()
        return r

    def clock(self, *a, **k):
        state["core"] = self
        before = [(list(e.txf), len(e.rxf)) for e in self.engines]
        for t in seg.values():
            t["_pop"], t["_rxpush"] = False, False
        r = orig_clock(self, *a, **k)
        for i, t in list(seg.items()):
            if i >= len(self.engines):
                continue
            e = self.engines[i]
            tx0, rx0 = before[i]
            keep = len(tx0) - int(t["_pop"])
            if len(e.txf) >= keep:
                t["push_acc"] = t["push_acc"] + list(e.txf[keep:])
            t["pop_acc"] += max(0, rx0 + int(t["_rxpush"]) - len(e.rxf))
        return r

    hostapi.HostApi.setup, model.Core.clock, model.Engine.execute = setup, clock, execute
    status = "ok"
    try:
        _source_call(kind, name)()
    except _Stop:
        pass
    except BaseException as ex:  # a source that fails still gives what it recorded
        status = f"{type(ex).__name__}: {ex}"[:200]
    finally:
        hostapi.HostApi.setup, model.Core.clock, model.Engine.execute = orig_setup, orig_clock, orig_exec
    for i in list(seg):
        _finish(i)
    for t in done.values():
        for k in ("last_flags", "last_set", "last_clr", "push_acc", "pop_acc", "_pop", "_rxpush"):
            t.pop(k, None)
        t["status"] = status
    return done


def record_all(out, only=None):
    """Record every declared source once; traces go to OUT/traces.pkl.gz."""
    wanted = {}
    for p, d in S.items():
        if only and p not in only:
            continue
        for src in d["sources"]:
            wanted.setdefault(src, set()).add(p)
    traces = {}
    log = []
    for (kind, name), progs in sorted(wanted.items()):
        t0 = time.time()
        win = max(S[p]["window"] for p in progs)
        got = record(kind, name, progs, win)
        for p, tr in got.items():
            traces.setdefault(p, []).append(tr)
        log.append(dict(source=f"{kind}:{name}", wanted=sorted(progs), got={p: len(t["ticks"]) for p, t in got.items()},
                        status=next(iter(got.values()))["status"] if got else "no segment", t=round(time.time() - t0, 1)))
        print(json.dumps(log[-1]), flush=True)
    for p, trs in traces.items():   # in the declared order of the sources
        order = [f"{k}:{n}" for k, n in S[p]["sources"]]
        trs.sort(key=lambda t: order.index(t["source"]))
    os.makedirs(out, exist_ok=True)
    with gzip.open(os.path.join(out, "traces.pkl.gz"), "wb") as f:
        pickle.dump(traces, f)
    with open(os.path.join(out, "record-log.json"), "w") as f:
        json.dump(log, f, indent=1)
    return traces


def load_traces(out):
    with gzip.open(os.path.join(out, "traces.pkl.gz"), "rb") as f:
        return pickle.load(f)


# =====================================================================================
# Write opportunities, decoded from the ISA (docs/isa.md): copied from the
# cross-check harness, not imported
# =====================================================================================

def rot(mask, base):
    base &= 15
    return ((mask << base) | (mask >> (16 - base))) & M16 if base else mask & M16


def nmask(n):
    return (1 << n) - 1


def opportunities(w, e, sc, own):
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
    if (e.pincfg >> 10) & 1:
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


def writable_mask(e, sc):
    """Pins this engine can write (any group), from its pin map."""
    m = rot(nmask(nfield(e.pincfg)), e.pinmap & 15) | rot(nmask(min((e.pincfg >> 4) & 7, 5)), (e.pinmap >> 4) & 15)
    if sc:
        m |= rot(nmask(sc), (e.pinmap >> 8) & 15)
    if (e.pincfg >> 10) & 1:
        m |= 1 << (((e.pinmap & 15) + 1) & 15)
    return m


def env_pins(prog, e):
    """The tool's environment pins: pins a wait reads, and JMP_PIN if a `wake`
    reads the pin condition. Every other input pin is data (class A only)."""
    m = 0
    for w in prog.code:
        op = w >> 13
        if op == 1:
            src, idx = (w >> 5) & 3, w & 15
            if src == 0:
                m |= 1 << idx
            elif src == 1:
                m |= 1 << ((e.in_base + idx) & 15)
            elif src == 3:
                m |= 1 << ((e.in_base + (idx & 7)) & 15)
        elif op == 7 and (w >> 5) & 7 == 5 and w & 15 == 6:
            m |= 1 << e.jmp_pin
    return m


# =====================================================================================
# Cases: the program, its engine state at the start, and its environments
# =====================================================================================

def _engine_from_cfg(prog, cfg):
    from pemu.host import EngineConfig
    ec = EngineConfig(**cfg)
    e = Engine()
    e.prog, e.trap = prog.prog_reg(0), prog.trap_reg()
    e.pinmap, e.pincfg, e.shift = ec.pinmap(), ec.pincfg(prog), ec.shift()
    e.timeout, e.crcpoly, e.crcpoly_x = ec.timeout, ec.crc_poly, ec.crc_poly_x
    e.crc, e.crc_x, e.x, e.y = ec.crc_init, ec.crc_init_x, ec.x, ec.y
    e.clkdiv = ec.clkdiv
    e.restart()
    return e


def make_case(label, name, path, tool_cfg, traces):
    prog = T.load_shipped(path)
    d = S.get(name) or dict(cls="N/A", sources=[], split=None, window=WINDOW, bound=None, formula=None,
                            cfg=None, note="", vacuous=False, payload=None, schedule="instr")
    trs = traces.get(name, [])
    if name == "pulse_bits":   # two configurations: keep the trace whose autopush threshold matches
        trs = [t for t in trs if t["snap"].push_thresh == tool_cfg.push_thresh] or trs
    origin = trs[0]["origin"] if trs else 0
    if trs:
        e0 = copy.deepcopy(trs[0]["snap"])
        e0.txf, e0.rxf = [], []
        imem = list(trs[0]["imem"])
        variant = trs[0]["code"] != list(prog.code)
    else:
        e0 = _engine_from_cfg(prog, d["cfg"] or _cfg_from_tool(tool_cfg))
        imem = [0] * 512
        variant = False
    # the shipped program, at the recorded origin, whatever the trace's run loaded
    for k, w in enumerate(prog.code):
        imem[origin + k] = w
    e0.prog, e0.trap = prog.prog_reg(origin), prog.trap_reg()
    e0.restart()
    res = T.analyse(prog, tool_cfg)
    # the engine's PC (what `run` records) counts from the origin, as the tool's pcs do
    # (fixed after the declared run: the origin was added here; RESULTS, deviations)
    pcs = lambda ps: sorted(set(ps))
    sites = pcs(pc for a in res.sites.values() for (pc, _w) in a)
    case = dict(label=label, name=name, prog=prog, decl=d, e0=e0, imem=imem, origin=origin,
                traces=trs, variant=variant,
                tool=dict(flagged=res.flagged, writes=res.writes_pins, complete=res.complete,
                          flag_pcs=pcs(f["pc"] for f in res.flags), site_pcs=sites,
                          cfg=tool_cfg.text()),
                mac=trs[0]["mac"] if trs else None, ram=trs[0]["ram"] if trs else [0] * 1024,
                pin_out=trs[0]["pin_out"] if trs else 0, pin_oe=trs[0]["pin_oe"] if trs else M16,
                stream=_stream(trs))
    case["envmask"] = env_pins(prog, e0) if d["cls"] == "A" else M16
    return case


def _cfg_from_tool(c):
    return dict(autopull=c.autopull, autopush=c.autopush, pull_thresh=c.pull_thresh & 15,
                push_thresh=c.push_thresh & 15, crc_in=c.crc_in, crc_out=c.crc_out, crc_fcs=c.crc_fcs,
                x=c.x or 0, y=c.y or 0, crc_init=c.crc or 0)


def _stream(trs):
    """The TX words of the first trace, in order (the program's own stream)."""
    if not trs:
        return []
    return [w for tk in trs[0]["ticks"] for w in tk[3]]


def environments(case, seed):
    """6 random environments (E0, E1, E2 x 2 seeds), then up to 2 trace
    environments (the recorded runs, open loop)."""
    envs = []
    for kind in (0, 1, 2):
        for s in range(2):
            r = random.Random(f"{seed}:{case['label']}:{kind}:{s}")
            envs.append(dict(name=f"E{kind}s{s}", kind=kind, seed=r.randrange(1 << 30),
                             rise=3 if kind == 2 else 0))
    if case["decl"]["cls"] != "A":
        for k, tr in enumerate(case["traces"][:2]):
            envs.append(dict(name=f"T{k}:{tr['source']}", kind=3, trace=k, rise=0))
    return envs


def env_streams(case, env, window):
    """Per tick (ext pins, flag set, flag clear, TX words arriving, RX pops)."""
    if env["kind"] == 3:
        tr = case["traces"][env["trace"]]["ticks"][:window]
        return [(v, s, c, len(p), n) for v, s, c, p, n in tr], len(tr)
    r = random.Random(env["seed"])
    lv = r.randrange(1 << 16)
    flags = {}
    for t in r.sample(range(window), min(window, r.randint(0, 40))):
        flags[t] = (r.randrange(256) & r.randrange(256), r.randrange(256) & r.randrange(256))
    period = r.choice([1, 3, 7, 20, 60])
    rxp = r.choice([1, 3, 7, 50])
    rate = 0.02 if env["name"].endswith("s0") else 0.002   # s1: slow line (long lows reach timeouts)
    out = []
    for t in range(window):
        for b in range(16):
            if r.random() < rate:
                lv ^= 1 << b
        s, c = flags.get(t, (0, 0))
        if t == 0:
            s |= r.randrange(256) & r.randrange(256)
        out.append((lv, s, c, int(t % period == 0) * (4 if t == 0 else 1), int(t % rxp == 0)))
    return out, window


# =====================================================================================
# Data: the TX words of one run
# =====================================================================================

def pay(d, j, seed):
    if d < N_STRUCT:
        a, b, c = d % 6, d // 6 % 6, d // 36
        return VALUES[(a, b, c)[j]] if j < 3 else VALUES[(a + b + c + j) % 6]
    return random.Random(f"{seed}:{d}:{j}").randrange(1 << 16)


class Words:
    """TX words for data value d: the program's stream with its H bits replaced
    (flagged programs, cyclic), or every bit data (class A)."""

    def __init__(self, case, d, seed):
        self.case, self.d, self.seed = case, d, seed
        dc = case["decl"]
        self.a = dc["cls"] == "A" or not case["stream"]
        if not self.a:
            st = case["stream"]
            self.masks = (dc["split"] or split_all)(st)
            self.masks += [M16] * (len(st) - len(self.masks))
        self.k = 0
        self.j = 0

    def next(self):
        k = self.k
        self.k += 1
        if self.a:
            return pay(self.d, k, self.seed)
        st = self.case["stream"]
        w = st[k % len(st)]
        m = self.masks[k % len(st)]
        if not m:
            return w
        v = pay(self.d, self.j, self.seed)
        self.j += 1
        f = self.case["decl"]["payload"]
        if f:
            return f(w, v)
        return (w & ~m) | (v & m)


def n_data(case):
    if case["decl"]["cls"] == "A":
        return N_STRUCT * 4 + N_RANDOM_A
    return N_STRUCT + N_RANDOM_FLAGGED


# =====================================================================================
# One model run
# =====================================================================================

def run(case, env, ext, d, seed, window, data_words=None, record_pcs=None):
    """Returns (record, schedule, edges per channel, executed pcs, words pulled, writes seen)."""
    prog, dc = case["prog"], case["decl"]
    sc = prog.side_count
    e = copy.deepcopy(case["e0"])
    imem = case["imem"]
    mac = copy.deepcopy(case["mac"]) if case["mac"] is not None else None
    ram = list(case["ram"])
    if data_words is not None:
        words, dlv = data_words, (0, 0)
    elif dc["cls"] == "A":
        # d < 864: structured words x 4 data-pin patterns; then 128 random streams
        if d < N_STRUCT * 4:
            wi, pd = d % N_STRUCT, d // N_STRUCT
        else:
            wi, pd = N_STRUCT + d - N_STRUCT * 4, (d - N_STRUCT * 4) % 4
        words, dlv = Words(case, wi, seed), (PIN_LEVELS[pd], PIN_LEVELS[3 - pd])
    else:
        words, dlv = Words(case, d, seed), (0, 0)
    envm = case["envmask"]
    kind = env["kind"]
    wm = writable_mask(e, sc)
    po, poe = case["pin_out"], case["pin_oe"]
    if kind == 1:
        poe |= wm
    dly = 2 if e.clkdiv == 0 else 1
    hist = []
    high = [9] * 16
    flags = 0
    pending = 0
    rec, sched, edges, pcs = [], [], {}, set()
    pulled = 0
    writes = 0
    for t in range(window):
        lv, fs, fc, npush, npop = ext[t]
        flags = (flags & ~fc) | fs
        pending += npush
        while pending and len(e.txf) < 4:
            w_in = words.next()
            if w_in is None:
                pending = 0
                break
            e.txf.append(w_in)
            pending -= 1
        for _ in range(npop):
            if e.rxf:
                e.rxf.pop(0)
        pin = (lv & envm) | ((dlv[0] if t < window // 2 else dlv[1]) & ~envm & M16)
        if kind in (1, 3):
            own = hist[t - dly] if t >= dly else (po, poe)
            drv = own[1] & wm
            pin = (pin & ~drv) | (own[0] & drv)
        elif kind == 2:
            own = hist[t - dly] if t >= dly else (po, poe)
            low = own[1] & ~own[0] & M16
            lvl = pin & ~low & M16
            for p in range(16):
                high[p] = high[p] + 1 if lvl >> p & 1 else 0
            settled = sum(1 << p for p in range(16) if high[p] > env.get("rise", 3))
            pin = (pin & ~wm) | (settled & wm)
        evaluated = not e.delay
        pc = e.pc
        w = imem[e.fetch_index()]
        cancelled = e.annul
        fx = Effects()
        ntx = len(e.txf)
        e.execute(pin, flags, imem, fx, mac)
        if mac is None:
            fx.mac_cmd = None
        flags = (flags | fx.flag_set) & ~fx.flag_clr
        if fx.tx_pop:
            e.txf.pop(0)
            pulled += 1
        if fx.rx_push is not None and len(e.rxf) < 4:
            e.rxf.append(fx.rx_push)
        if mac is not None:
            mac.step(True, ram, fx.mac_cmd)
        if evaluated:
            pcs.add(pc)
            sched.append(t)
        opp = (opportunities(w, e, sc, bool(cancelled) or not e.stalled) if evaluated else frozenset())
        for p in range(16):
            if fx.out_mask >> p & 1:
                assert (p, fx.late_val >> p & 1) in opp, ("decoder", case["label"], t, p, hex(w))
            if fx.oe_mask >> p & 1:
                assert (16 + p, 0) in opp, ("decoder oe", case["label"], t, p, hex(w))
        if fx.out_mask or fx.oe_mask:
            writes += 1
        npo = (po & ~fx.out_mask) | (fx.out_val & fx.out_mask)
        npoe = (poe & ~fx.oe_mask) | (fx.oe_val & fx.oe_mask)
        ch = []
        for p in range(16):
            if (npo ^ po) >> p & 1:
                ch.append((p, fx.late_val >> p & 1))
                edges.setdefault(p, []).append(t)
            if (npoe ^ poe) >> p & 1:
                ch.append((16 + p, 0))
                edges.setdefault(16 + p, []).append(t)
        po, poe = npo, npoe
        hist.append((po, poe))
        rec.append((opp, tuple(ch), pc if (sc and evaluated) else None))
    return rec, sched, edges, pcs, pulled, writes


def compare(a, b):
    """Kinds: 1 an edge moved, 2 opportunities differ, 3 side-set instruction differs."""
    kinds, first = set(), None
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


class Envelope:
    """Per event index k: earliest and latest tick over the data values."""

    def __init__(self):
        self.lo, self.hi, self.nmin, self.nmax, self.ref = None, None, None, 0, None
        self.grid20 = True

    def add(self, ticks):
        n = len(ticks)
        if self.lo is None:
            self.lo, self.hi, self.ref = list(ticks), list(ticks), list(ticks)
            self.nmin = self.nmax = n
            return
        m = min(n, len(self.lo))
        for k in range(m):
            v = ticks[k]
            if v < self.lo[k]:
                self.lo[k] = v
            if v > self.hi[k]:
                self.hi[k] = v
            if (v - self.ref[k]) % 20:
                self.grid20 = False
        del self.lo[m:], self.hi[m:]
        self.nmin, self.nmax = min(self.nmin, n), max(self.nmax, n)

    def delta(self):
        return max((h - l for l, h in zip(self.lo or [], self.hi or [])), default=0)

    def over(self, bound, env):
        """First k with hi - lo above bound(lo), or None."""
        for k, (l, h) in enumerate(zip(self.lo or [], self.hi or [])):
            if h - l > bound(l, env):
                return dict(k=k, tick=l, delta=h - l, bound=bound(l, env))
        return None


def check_env(case, env, seed, ndata=None):
    """All data values of one environment. Returns a JSON-able dict."""
    t0 = time.time()
    dc = case["decl"]
    window = dc["window"]
    ext, window = env_streams(case, env, window)
    nd = ndata or n_data(case)
    groups = {}
    kinds, example = set(), None
    env_sched = Envelope()
    env_edges = Envelope()
    sched_ch = None
    pcs = set()
    pulled = (None, None)
    nwrites = 0
    for d in range(nd):
        rec, sched, edges, p, nw, wr = run(case, env, ext, d, seed, window)
        nwrites += wr
        pcs |= p
        pulled = (nw if pulled[0] is None else min(pulled[0], nw), nw if pulled[1] is None else max(pulled[1], nw))
        env_sched.add(sched)
        if dc["schedule"].startswith("edges"):
            if sched_ch is None:
                e = case["e0"]
                sched_ch = (e.pinmap >> 8) & 15
                if (e.pincfg >> 9) & 1:
                    sched_ch += 16
            env_edges.add(edges.get(sched_ch, []))
        for d0, r0 in groups.values():
            k, tick = compare(r0, rec)
            if k:
                new = k - kinds
                kinds |= k
                if new and (1 in new or example is None):
                    example = dict(d0=d0, d1=d, tick=tick, kinds=sorted(k))
        sig = tuple((o, pp) for o, _, pp in rec)
        g = groups.get(sig)
        if g is None:
            groups[sig] = [d, [(o, frozenset(c), pp) for o, c, pp in rec]]
        else:
            g[1] = [(o, cu | frozenset(c), pp) for (o, cu, pp), (_, c, _) in zip(g[1], rec)]
    out = dict(env=env["name"], window=window, runs=nd, kinds=sorted(kinds), example=example,
               groups=len(groups), sched_delta=env_sched.delta(),
               sched_count=[env_sched.nmin, env_sched.nmax], pcs=sorted(pcs), pulled=list(pulled),
               writes=nwrites, t=round(time.time() - t0, 2))
    ev = env_edges if dc["schedule"].startswith("edges") else env_sched
    if dc["schedule"].startswith("edges"):
        out.update(edge_channel=sched_ch, edge_delta=env_edges.delta(), edge_count=[env_edges.nmin, env_edges.nmax],
                   grid20=env_edges.grid20)
    if dc["bound"]:
        out["bound_miss"] = ev.over(dc["bound"], env)
    return out


# =====================================================================================
# N/A sanity (C4) and the class D formula checks (C5)
# =====================================================================================

def check_nopins(case, seed):
    """C4: a program that writes no pin never writes OUT or OE on the model."""
    t0 = time.time()
    bad = 0
    for env in environments(case, seed)[:1]:
        ext, window = env_streams(case, env, 2000)
        for d in range(16):
            _, _, _, _, _, wr = run(case, env, ext, d, seed, window)
            bad += wr
    return dict(writes=bad, t=round(time.time() - t0, 2))


def formula_case(case, prog_name, seed, n=48):
    """C5: the header's formula, every edge at its tick, on a quiet line with
    the words always available (and flag 0 set once at the start, for tone and
    synth). Returns the number checked and the misses."""
    r = random.Random(f"{seed}:formula:{prog_name}")
    e = case["e0"]
    misses, checked = [], 0
    for i in range(n):
        if prog_name in ("tone", "synth"):
            # tone: [15:12] ignored, [11:0] X: each half X + 4 ticks
            # synth: [15:12] M, [11:0] X: each half (M + 1)(X + 3) + 3 ticks
            m = 0 if prog_name == "tone" else r.randrange(4)
            x = [1, 2, 3, 4095 if prog_name == "tone" else 1000][i] if i < 4 else r.randrange(1, 400)
            w = (r.randrange(16) if prog_name == "tone" else m) << 12 | x
            half = x + 4 if prog_name == "tone" else (m + 1) * (x + 3) + 3
            stream = [w]
            window = 6 * half + 16 * ((e.crc & M16) + 2) + 200
            ext = [(0, 1 if t == 0 else 0, 0, 1, 1) for t in range(window)]
            ts = run(case, dict(kind=0), ext, 0, seed, window, data_words=_Feed(stream))[2].get((e.pinmap >> 8) & 15, [])
            got = [b - a for a, b in zip(ts[1:], ts[2:])][:4]     # from the first full half
            want = [half] * 4
        elif prog_name == "edges":
            # [15:12] levels, [11:0] X: each stretch X + 3 ticks (between `out pins` writes)
            stream = [r.randrange(16) << 12 | (r.randrange(60) if r.random() < 0.8 else r.randrange(4096))
                      for _ in range(12)]
            window = sum((s & 0xFFF) + 3 for s in stream) + 50
            ext = [(0, 0, 0, 1, 1) for t in range(window)]
            rec = run(case, dict(kind=0), ext, 0, seed, window, data_words=_Feed(stream))[0]
            ts = [t for t, (o, _c, _p) in enumerate(rec) if any(c < 16 for c, _l in o)]
            got = [b - a for a, b in zip(ts, ts[1:])][:len(stream) - 1]
            want = [(s & 0xFFF) + 3 for s in stream[:-1]]
        else:
            # replay: word 0 = level; each later word an interval I >= 6: edges exactly I apart
            stream = [r.randrange(2)] + [r.randrange(6, 200) if r.random() < 0.9 else r.randrange(6, 3000)
                                         for _ in range(12)]
            window = sum(stream[1:]) + 50
            ext = [(0, 0, 0, 1, 1) for t in range(window)]
            ts = run(case, dict(kind=0), ext, 0, seed, window, data_words=_Feed(stream))[2].get(e.pinmap & 15, [])
            got = [b - a for a, b in zip(ts, ts[1:])][:len(stream) - 2]
            want = stream[2:]
        checked += 1
        if got != want:
            misses.append(dict(words=[hex(s) for s in stream], want=want, got=got))
    return dict(checked=checked, misses=misses[:5], n_miss=len(misses))


class _Feed:
    def __init__(self, stream):
        self.s, self.k = list(stream), 0

    def next(self):
        if self.k < len(self.s):
            self.k += 1
            return self.s[self.k - 1]
        self.k += 1
        return None


# =====================================================================================
# Driver
# =====================================================================================

def cases(out, only=None):
    traces = load_traces(out)
    cs = []
    for label, name, path, cfg in shipped():
        if only and name not in only:
            continue
        cs.append(make_case(label, name, path, cfg, traces))
    return cs


def check_program(case, seed):
    """Every environment of one program configuration."""
    t0 = time.time()
    res = dict(label=case["label"], name=case["name"], cls=case["decl"]["cls"], tool=case["tool"],
               variant=case["variant"], traces=[t["source"] for t in case["traces"]],
               stream_words=len(case["stream"]), envs=[])
    if not case["tool"]["writes"]:
        res["nopins"] = check_nopins(case, seed)
    else:
        for env in environments(case, seed):
            res["envs"].append(check_env(case, env, seed))
        if case["decl"]["formula"]:
            res["formula"] = formula_case(case, case["decl"]["formula"], seed)
    res["t"] = round(time.time() - t0, 1)
    return res


def _job(args):
    out, label, seed = args
    try:
        cs = [c for c in cases(out, only={label.split(" ")[0]}) if c["label"] == label]
        r = check_program(cs[0], seed)
    except Exception as ex:   # a harness bug: reported, that program rerun after a fix (rule)
        import traceback
        r = dict(label=label, error=f"{type(ex).__name__}: {ex}", tb=traceback.format_exc()[-3000:], t=0)
    fn = os.path.join(out, "results", label.replace(" ", "_").replace("(", "").replace(")", "")
                      .replace(",", "") + ".json")
    os.makedirs(os.path.dirname(fn), exist_ok=True)
    with open(fn, "w") as f:
        json.dump(r, f)
    return label, r["t"]


def run_all(out, seed, only=None, jobs=1):
    labels = [lb for lb, name, _p, _c in shipped() if not only or name in only]
    args = [(out, lb, seed) for lb in labels]
    if jobs > 1:
        from multiprocessing import Pool
        with Pool(jobs) as pool:
            for label, t in pool.imap_unordered(_job, args):
                print(f"{label}: {t} s", flush=True)
    else:
        for a in args:
            label, t = _job(a)
            print(f"{label}: {t} s", flush=True)


# =====================================================================================
# Positive controls (must see movement; rule, "Positive controls")
# =====================================================================================

def controls(out, seed):
    traces = load_traces(out)
    got = {}
    by = {name: (label, path, cfg) for label, name, path, cfg in shipped()}

    def case_of(name):
        label, path, cfg = by[name]
        return make_case(label, name, path, cfg, traces)
    # 1. i2c_stream in E2 (rise 3 ticks): the known effect, the data moves a wait's end
    c = case_of("i2c_stream")
    env = [e for e in environments(c, seed) if e["kind"] == 2][0]
    r = check_env(c, env, seed, ndata=40)
    got["i2c_stream E2 moves"] = dict(seen=r["sched_delta"] > 0, delta=r["sched_delta"], kinds=r["kinds"])
    # 2. ws2812_bridge: the payload moves edges
    c = case_of("ws2812_bridge")
    env = [e for e in environments(c, seed) if e["kind"] == 3][:1] or environments(c, seed)[:1]
    r = check_env(c, env[0], seed, ndata=40)
    got["ws2812_bridge moves"] = dict(seen=r.get("edge_delta", 0) > 0, delta=r.get("edge_delta"), kinds=r["kinds"])
    # 3. eth_tx with the bit count treated as payload: the control field matters
    c = case_of("eth_tx")
    c["decl"] = dict(c["decl"], split=split_all)
    env = [e for e in environments(c, seed) if e["kind"] == 3][:1]
    r = check_env(c, env[0], seed, ndata=40)
    got["eth_tx bit count moves"] = dict(seen=bool(r["kinds"]), kinds=r["kinds"])
    # 4. the timing_ce files (judges' counterexamples): the runner sees the data move something
    ce_dir = os.path.join(HERE, "timing_ce")
    skip = {"r10_lc.pasm", "r8_t1b.pasm"}   # line decoder / RX push only: out of reach, as in the cross-check
    names = sorted(f for f in os.listdir(ce_dir) if f.endswith(".pasm") and f not in skip)
    missed = [f for f in names if not _control_ce(os.path.join(ce_dir, f))]
    got["timing_ce"] = dict(seen=not missed and len(names) >= 29, n=len(names), missed=missed)
    with open(os.path.join(out, "controls.json"), "w") as f:
        json.dump(got, f, indent=1)
    return got


def _control_ce(path):
    from pemu.asm import assemble
    prog = assemble(open(path).read())
    for trial in range(48):
        r = random.Random(trial)
        cfg = dict(out_base=r.choice([0, 4]), set_base=4 if trial % 2 else r.randrange(16),
                   side_base=r.randrange(16), in_base=r.choice([0, 4]), out_count=r.choice([1, 2, 15]),
                   set_count=r.choice([1, 5]), jmp_pin=r.randrange(16),
                   autopull=trial % 3 == 0, autopush=trial % 4 == 0, pull_thresh=0,
                   crc_in=trial % 3 == 1, crc_fcs=trial % 6 == 5, timeout=r.choice([1, 3, 7, M16]),
                   x=r.randrange(1 << 16), y=r.randrange(1 << 16), crc_init=r.randrange(1 << 16))
        e0 = _engine_from_cfg(prog, cfg)
        imem = list(prog.code) + [0] * (512 - len(prog.code))
        case = dict(label="ce", prog=prog, decl=dict(cls="A", split=None, payload=None, window=200, bound=None,
                                                    schedule="instr"),
                    e0=e0, imem=imem, mac=Mac() if any(w >> 13 == 4 and w & 16 for w in prog.code) else None,
                    ram=[r.randrange(1 << 16) for _ in range(1024)], pin_out=0, pin_oe=0, stream=[])
        if case["mac"] is not None:
            case["mac"].en = 1
        case["envmask"] = env_pins(prog, e0)
        for kind in range(3):
            # host X, Y, CRC per environment from the cross-check's set
            hx = lambda: r.choice([0, 1, 3, 0x8000, M16, r.randrange(16), r.randrange(1 << 16)])
            case["e0"] = copy.deepcopy(e0)
            case["e0"].x, case["e0"].y, case["e0"].crc = hx(), hx(), hx()
            env = dict(name="E%ds0" % kind, kind=kind, seed=r.randrange(1 << 30), rise=3)
            ext, window = env_streams(case, env, 200)
            base = run(case, env, ext, 0, 1, window)[0]
            for d in range(1, N_STRUCT * 4, 7):
                if compare(base, run(case, env, ext, d, 1, window)[0])[0]:
                    return True
    return False


# =====================================================================================
# Summary: the verdict per program (rule, "Verdicts")
# =====================================================================================

def verdict(r):
    cls = r["cls"]
    if "nopins" in r:
        return ("N/A" if not r["nopins"]["writes"] else "C4: writes a pin"), ""
    pcs = set()
    for e in r["envs"]:
        pcs |= set(e["pcs"])
    need = set(r["tool"]["flag_pcs"]) | set(r["tool"]["site_pcs"])
    missing = sorted(need - pcs)
    kinds = set(k for e in r["envs"] for k in e["kinds"])
    miss = [e for e in r["envs"] if e.get("bound_miss")]
    if cls == "A":
        v = "A" if not kinds else "C1: data moved an edge"
    elif cls in ("B", "C", "C?"):
        v = cls.rstrip("?") if not kinds else "C2: payload moved an edge (now E, measured)"
        if cls in ("C", "C?") and r["stream_words"] == 0 or (cls in ("C", "C?") and all(
                (e["pulled"][1] or 0) == 0 for e in r["envs"])):
            v += " (vacuous: no TX payload taken)"
    elif cls == "D":
        f = r.get("formula")
        v = "D" if not f or not f["n_miss"] else "C5: an edge off the header's formula"
    else:
        v = "E" if not miss else "C3: above the declared bound (E, measured)"
    if missing:
        v = f"not exercised ({v} on the code reached)"
    return v, missing


def summary(out):
    rs = []
    for fn in sorted(glob.glob(os.path.join(out, "results", "*.json"))):
        with open(fn) as f:
            rs.append(json.load(f))
    lines = ["| Program | Predicted | Verdict | Tool (shipped config) | Envs | Runs | Kinds seen | Max shift (ticks) | "
             "Uncovered pcs | CPU s |", "|---|---|---|---|---:|---:|---|---:|---|---:|"]
    for r in rs:
        if "error" in r:
            lines.append(f"| `{r['label']}` | {S.get(r['label'].split(' ')[0], {}).get('cls', 'N/A')} | "
                         f"harness error: {r['error'][:80]} | | | | | | | |")
            continue
        v, missing = verdict(r)
        kinds = sorted(set(k for e in r["envs"] for k in e["kinds"]))
        dl = max([e.get("edge_delta", e["sched_delta"]) for e in r["envs"]] or [0])
        lines.append(f"| `{r['label']}` | {r['cls']} | {v} | {'flagged' if r['tool']['flagged'] else 'not flagged' if r['tool']['writes'] else 'no pins'} | "
                     f"{len(r['envs'])} | {sum(e['runs'] for e in r['envs'])} | {kinds or '-'} | {dl} | "
                     f"{len(missing) if missing else '-'} | {r['t']} |")
    return "\n".join(lines)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["record", "run", "controls", "summary", "one"])
    ap.add_argument("out")
    ap.add_argument("--only", default="")
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--dev", action="store_true", help="development: DEV_SEED and the dev programs only")
    a = ap.parse_args()
    only = set(filter(None, a.only.split(","))) or (set(DEV_PROGRAMS) if a.dev else None)
    seed = DEV_SEED if a.dev else SEED
    if a.cmd == "record":
        record_all(a.out, only)
    elif a.cmd == "run":
        run_all(a.out, seed, only, a.jobs)
    elif a.cmd == "controls":
        print(json.dumps(controls(a.out, seed), indent=1))
    elif a.cmd == "summary":
        print(summary(a.out))
