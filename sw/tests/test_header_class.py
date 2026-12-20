"""EXPLORATORY: attacks on the header class (pemu/header_class.py). Not a counted result.

1. The default is untouched: an empty header gives the same states and verdict.
2. Each accepted candidate runs on the whole-chip model with random payloads under equal
   headers, on the same host schedule. Every clock's record must be equal: pins the engine
   can write (value and direction), flags, FIFO pops and pushes, and the program counter.
   A run with another header must differ (the comparison can see a moved edge).
3. Leaky programs, each wrong in one way a header class could miss, must be flagged.
4. A differential fuzz: random programs with random header declarations; where the tool
   does not flag, words that agree on the header bits must give the same record.

`PYTHONPATH=. python3 tests/test_header_class.py pairs N | fuzz N [SEED]` runs the long versions.
"""
import os
import random
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pemu import timing as T                                                    # noqa: E402
from pemu.asm import AsmError, assemble                                         # noqa: E402
from pemu.header_class import CANDIDATES, check                                 # noqa: E402
from pemu.host import EngineConfig, config_writes, ctrl, load_writes            # noqa: E402
from pemu.model import A_CTRL, A_FLAG_SET, R_FIFO, Core, Effects, Engine, engine_base   # noqa: E402
from test_timing_sound import gen_cfg, gen_program                              # noqa: E402

ACCEPTED = [n for n in CANDIDATES if n != "usb_ls_tx"]

# the shipped host setups (scenarios*.py, more/*.py, swd_target.py), on pins that fit one chip
CONFIG = {
    "jtag": dict(out_base=0, out_count=2, side_base=2, in_base=8, out_right=True, in_right=True,
                 autopull=True, autopush=True),
    "swd": dict(out_base=0, set_base=0, in_base=0, set_count=1, side_base=1, out_right=True, in_right=True,
                autopull=True, autopush=True),
    "mdio": dict(out_base=0, set_base=0, in_base=0, set_count=1, side_base=1, autopull=True, y=0x6000),
    "eth_tx": dict(out_base=0, set_base=0, side_base=0, out_count=1, set_count=1, diff=True, out_right=True,
                   autopull=True, timeout=90, crc_init=2, y=2),
    "eth_tx_fcs": dict(out_base=0, set_base=0, side_base=0, out_count=1, set_count=1, diff=True, out_right=True,
                       autopull=True, timeout=90, y=2, crc_out=True, crc32=True, crc_fcs=True,
                       crc_poly=0x04C1, crc_poly_x=0x1DB7),
    "onewire": dict(out_base=0, set_base=0, in_base=0, set_count=1, out_right=True, in_right=True, x=0),
    "qspi_read": dict(out_base=0, set_base=0, in_base=0, set_count=4, out_count=1, side_base=4,
                      autopull=True, autopush=True),
}
CLOCKS = {"onewire": 9000}


def message(name, h, d):
    """One message: h draws the header, d the payload. Returns the host words."""
    w = lambda n: [d.randrange(1 << 16) for _ in range(n)]
    if name == "jtag":
        n = h.randrange(1, 65)
        return [n - 1] + w((n + 7) // 8)
    if name == "swd":
        n, read = h.randrange(1, 65), h.randrange(2)
        return [n - 1 | read << 6 | d.randrange(512) << 7] + w(0 if read else (n + 15) // 16)
    if name == "mdio":
        head = 1 << 14 | h.choice((1, 2)) << 12 | h.randrange(1 << 12)
        return [head] + w(head < 0x6000)
    if name in ("eth_tx", "eth_tx_fcs"):
        n = h.randrange(2, 200)
        # eth_tx also fetches the bit after the frame
        return (w(2) if name == "eth_tx_fcs" else []) + [n - 1] + w((n + 15 + (name == "eth_tx")) // 16)
    if name == "onewire":
        return [h.randrange(2) | d.randrange(1 << 15) << 1]
    if name == "qspi_read":
        return [31] + w(2) + [h.randrange(12), h.randrange(40)]


def chip_run(name, head, env, dat):
    """The whole-chip model for a few messages. head seeds the headers, env the host's schedule,
    dat the payload and the input pins. Returns (per-clock record, per-clock edges, TX pops)."""
    h, e, d = random.Random(f"h{head}"), random.Random(f"e{env}"), random.Random(f"d{dat}")
    prog = T.load_shipped(os.path.join(os.path.dirname(__file__), "..", "programs", name + ".pasm"))
    core = Core(engines=2)
    cfg = EngineConfig(clkdiv=e.choice((0, 0, 1)) if name != "onewire" else 0, **CONFIG[name])
    for a, v in load_writes(0, prog, 0) + config_writes(0, prog, 0, cfg) + [(A_CTRL, ctrl(enable=1, restart=1))]:
        core.clock(we=True, addr=a, wdata=v)
    words, flags_at = [], []
    while len(words) < 150:
        flags_at.append(len(words))
        words += message(name, h, d)
    eng, step, rec, edges, pops = core.engines[0], core.engines[0].execute, [], [], [0]

    def spy(pins, flags, imem, fx, mac=None):
        pc = eng.pc if not eng.delay else None
        step(pins, flags, imem, fx, mac)
        rec[-1] = (pc, fx.out_mask, fx.oe_mask, fx.flag_set, fx.flag_clr, fx.tx_pop, fx.rx_push is not None)
        pops[0] += fx.tx_pop
    eng.execute = spy
    rate, i, pend = e.choice((0.02, 0.2, 1.0)), 0, []
    old = (core.pin_out, core.pin_oe)
    for _ in range(CLOCKS.get(name, 2500)):
        rec.append(None)
        op = {}
        if pend:
            op = pend.pop(0)
        elif e.random() < rate and i < len(words) and (i not in flags_at or not name.startswith("eth") or not core.flags & 1):
            if i in flags_at and name.startswith("eth"):
                pend = [dict(we=True, addr=A_FLAG_SET, wdata=1)]
            if len(eng.txf) < 3:            # a level: the same in both runs for as long as the records are
                op = dict(we=True, addr=engine_base(0) + R_FIFO, wdata=words[i])
                i += 1
            else:
                pend = []
        elif e.random() < 0.3:
            op, pend = dict(re=True, addr=engine_base(0) + R_FIFO), [dict(rc=True, addr=engine_base(0) + R_FIFO)]
        core.clock(d.randrange(256), d.randrange(256), **op)
        new = (core.pin_out, core.pin_oe)
        edges.append((new[0] ^ old[0], new[1] ^ old[1]))
        old = new
    return rec, edges, pops[0]


def pairs(name, heads, datas=4):
    """Payload pairs under equal headers; returns counts. Any difference in the record is a hole."""
    st = dict(headers=0, pairs=0, clocks=0, words=0, edge_clocks=0, edges_differ=0, holes=0, other_header_moves=0)
    for k in range(heads):
        base, be, words = chip_run(name, k, k, (k, 0))
        st["headers"] += 1
        st["words"] += words
        st["edge_clocks"] += sum(1 for x in be if x != (0, 0))
        for j in range(1, datas + 1):
            rec, ed, _ = chip_run(name, k, k, (k, j))
            st["pairs"] += 1
            st["clocks"] += len(rec)
            st["edges_differ"] += ed != be      # the payload is visible on the pins
            st["holes"] += rec != base
            # and the edges themselves are inside the recorded writes, in both runs
            st["holes"] += any(r and (x & ~r[1] & 0xFFFF or y & ~r[2]) or not r and (x or y) for r, (x, y) in zip(rec, ed))
        st["other_header_moves"] += chip_run(name, k + 10 ** 6, k, (k, 0))[0] != base
    return st


def test_default_is_untouched():
    for name in ("uart_tx", "mdio", "i2s", "eth_tx_fcs"):
        prog = T.load_shipped(os.path.join(os.path.dirname(__file__), "..", "programs", name + ".pasm"))
        cfg = T.shipped_cfgs(name)[0]
        assert cfg.header == () and len(T.initial_state(cfg)) == 10 and "HEADER" not in T.report(T.analyse(prog, cfg))


def test_candidates():
    for name in CANDIDATES:
        _, _, r = check(name)
        assert r.complete and r.flagged == (name == "usb_ls_tx"), name
        assert name == "usb_ls_tx" or not r.data_decisions, name
    # less than the header is not enough
    for name, spec in (("swd", "0:6"), ("swd", "0:5"), ("mdio", "0:3"), ("qspi_read", "0,4,5"),
                       ("qspi_read", "0=30,4,5"), ("qspi_read", "0=31,4"), ("qspi_read", "0=31,5"),
                       ("eth_tx_fcs", "2"), ("eth_tx_fcs", "5"), ("jtag", "2"), ("jtag", "0:15"), ("usb_ls_tx", "0")):
        assert check(name, spec)[2].flagged, (name, spec)


@pytest.mark.parametrize("name", ACCEPTED)
def test_payload_pairs(name):
    st = pairs(name, 6, 2)
    assert st["holes"] == 0 and st["edges_differ"] and st["other_header_moves"] >= 4, st


# ----- leaky programs: (what leaks, config, header, source) -----
AP = dict(autopull=True)
LEAKY = {
    "a payload bit branches inside the counted loop": (AP, "0", """pull
out x, 16
l: out y, 1
jmp !y, m
nop [2]
m: set pins, 1
jmp x--, l
set pins, 0"""),
    "one payload bit more than the header": ({}, "0:4", """pull
out x, 5
l: set pins, 1
jmp x--, l
set pins, 0"""),
    "the count is in the second, undeclared word": ({}, "0", """pull
out x, 4
pull
out x, 4
l: set pins, 1
jmp x--, l
set pins, 0"""),
    "the payload is added to the count": ({}, "0:4", """pull
out x, 4
out y, 2
mov x, x + y
l: set pins, 1
jmp x--, l
set pins, 0"""),
    "a payload skip decides which header bits are read": ({}, "0:8", """pull
mov x, ::pins
skip !xodd
out null, 3
out x, 4
l: set pins, 1
jmp x--, l
set pins, 0"""),
    "leftover payload bits become the next count": (AP, "0", """out x, 16
l: out pins, 1
jmp x--, l
out x, 3
m: set pins, 1
jmp x--, m
set pins, 0"""),
    "the header register is overwritten by an input bit": ({}, "0", """pull
out isr, 4
in pins, 16
mov x, isr
l: set pins, 1
jmp x--, l
set pins, 0"""),
    "the whole word is read when half of it is header": ({}, "0:8", """pull
mov x, osr
l: set pins, 1
jmp x--, l
set pins, 0"""),
    "payload through the CRC into the count": (dict(crc_out=True), "0:4", """pull
out x, 4
out null, 1
mov x, crc
jmp !x, m
nop [3]
m: set pins, 1
set pins, 0"""),
    "a payload skip sets a flag the program waits for": ({}, "0:4", """pull
out x, 4
out x, 1
skip xodd
set flag, 1
wait 1 flag 1 timeout
set pins, 1
set pins, 0"""),
    "a wait reads a pin the payload drives": (dict(in_base=0, out_base=0, out_count=1), "0:4", """pull
out x, 4
l: out pins, 1
nop [3]
wait 1 pin 0
set pins, 2
jmp x--, l"""),
    "the OSR is reloaded from the pins after a header word": ({}, "0:12", """pull
mov osr, pins
out null, 7
out x, 2
l: set pins, 1
jmp x--, l
set pins, 0"""),
    "an undeclared word replaces the header word": ({}, "0", """pull
set pins, 0 [7]
pull noblock
out x, 4
l: set pins, 1
jmp x--, l"""),
    "a payload skip takes one more word, so headers shift": ({}, "0:4", """pull
out x, 4
out x, 1
skip xodd
pull noblock
set pins, 1
set pins, 0"""),
}


def engine_run(prog, cfg, env, words, data, ticks=400, feedback=False):
    """One engine, tick by tick. Word k of the TX stream is words[k]. Returns (record, [pc of take k])."""
    e, d = random.Random(f"env{env}"), random.Random(f"data{data}")
    # a pin that `wake pin` reads is the environment, the same in both runs (docs/timing-soundness.md)
    wake_pin = any(w >> 13 == 7 and (w >> 5) & 7 == 5 and w & 15 == 6 for w in prog.code)
    ec = EngineConfig(out_base=0, out_count=4, set_base=4, set_count=3, side_base=7, in_base=0,
                      jmp_pin=3 if wake_pin else 8,
                      in_right=e.random() < 0.5, out_right=e.random() < 0.5, autopull=cfg.autopull,
                      autopush=cfg.autopush, pull_thresh=cfg.pull_thresh, push_thresh=cfg.push_thresh,
                      crc_in=cfg.crc_in, crc_out=cfg.crc_out)
    eng = Engine()
    eng.prog, eng.trap = prog.prog_reg(0), prog.trap_reg()
    eng.pinmap, eng.pincfg, eng.shift = ec.pinmap(), ec.pincfg(prog), ec.shift()
    eng.timeout, eng.crcpoly = e.choice((0xFFFF, e.randrange(1, 40))), e.randrange(1 << 16)
    eng.restart()
    eng.x, eng.y, eng.crc = (v if v is not None else e.randrange(12) for v in (cfg.x, cfg.y, cfg.crc))
    rate, imem = e.choice((0.05, 0.2, 0.6)), list(prog.code) + [0] * (512 - len(prog.code))
    pins, flags, out, k, rec, takes = e.randrange(256), 0, 0, 0, [], []
    for _ in range(ticks):
        pins ^= sum(1 << p for p in range(8) if e.random() < 0.03)
        if e.random() < 0.03:
            flags ^= 1 << e.randrange(3)
        if e.random() < rate and len(eng.txf) < 4 and k < len(words):
            eng.txf.append(words[k])
            k += 1
        if e.random() < 0.1 and eng.rxf:
            eng.rxf.pop(0)
        pc, ev, w, fx = eng.pc, not eng.delay, imem[eng.fetch_index()], Effects()
        eng.execute((out if feedback else pins) & 255 | d.randrange(256) << 8, flags, imem, fx, None)
        flags = (flags | fx.flag_set) & ~fx.flag_clr
        out = out & ~fx.out_mask | fx.out_val & fx.out_mask
        if fx.tx_pop:
            eng.txf.pop(0)
            takes.append(pc)
        if fx.rx_push is not None:
            eng.rxf.append(fx.rx_push)
        groups = () if not ev else ((("side", pc),) if prog.side_count else ()) + (
            T.own_groups(w) if not eng.stalled else ())
        rec.append((groups, fx.flag_set, fx.flag_clr, fx.tx_pop, fx.rx_push is not None))
    return rec, takes, ec.out_right


def words_for(rng):
    return [rng.choice((rng.randrange(1 << 16), rng.randrange(12), rng.randrange(12) << 12, rng.randrange(12) << 8))
            for _ in range(140)]


def moved(prog, cfg, seed, datas=5, envs=3, feedback=False):
    """Does anything but the header move the record? The header positions are the words the
    declared instructions take in the first run; their declared bits stay, all else is redrawn."""
    held = {pc: n for pc, n, _ in cfg.header}
    for env in range(envs):
        rng = random.Random(f"w{seed}-{env}")
        a = words_for(rng)
        base, takes, right = engine_run(prog, cfg, (seed, env), a, 0, feedback=feedback)
        for j in range(1, datas + 1):
            b = words_for(rng)
            for i, pc in enumerate(takes):
                n = held.get(pc, 0)
                m = (1 << n) - 1 if right else ((1 << n) - 1) << (16 - n)
                b[i] = a[i] & m | b[i] & ~m
            if engine_run(prog, cfg, (seed, env), b, j, feedback=feedback)[0] != base:
                return True
    return False


@pytest.mark.parametrize("what", LEAKY)
def test_leaky(what):
    kw, spec, src = LEAKY[what]
    prog = assemble(".program leak\n.wrap_target\n" + src + "\n.wrap\n")
    cfg = T.parse_header(prog, T.Cfg(**kw), spec)
    assert moved(prog, cfg, what, datas=12, envs=8, feedback="in_base" in kw), "the model shows no leak"
    assert T.analyse(prog, cfg).flagged


def test_not_leaky():
    """Programs the option must pass: the declared bits are all the timing depends on."""
    for kw, spec, src in ((AP, "0", "pull\nout x, 16\nl: out pins, 1\njmp x--, l\nset pins, 0"),
                          ({}, "0:4", "pull\nout x, 4\nl: out pins, 2\njmp x--, l\nset pins, 0"),
                          ({}, "0", "pull\nmov x, osr\nl: mov pins, osr\njmp x--, l\npull\nout pins, 4")):
        prog = assemble(".program fine\n.wrap_target\n" + src + "\n.wrap\n")
        cfg = T.parse_header(prog, T.Cfg(**kw), spec)
        assert not T.analyse(prog, cfg).flagged and not moved(prog, cfg, src), src
        assert T.analyse(prog, T.Cfg(**kw)).flagged


def test_refused_specs():
    prog = assemble(".program p\npull noblock\nout x, 4\nset pins, 1\n")
    for spec in ("0", "1", "2", "9", "0:17"):
        with pytest.raises(ValueError):
            T.parse_header(prog, T.Cfg(), spec)


# ----- fuzz -----

def gen_header_program(rng):
    """test_timing_sound's random program, with header-shaped code put in front of some lines."""
    lines = gen_program(rng).split("\n")
    sc = next((int(l.split()[1]) for l in lines if l.startswith(".side_set")), 0)
    a, b = lines.index(".wrap_target") + 1, lines.index(".wrap")
    n = [0]

    def snip():
        n[0] += 1
        r, L = rng.choice("xy"), f"H{n[0]}"
        load = rng.choice([f"out {r}, {rng.randrange(1, 9)}", f"out {r}, 16", f"mov {r}, osr", f"mov {r}, ~osr",
                           f"out null, {rng.randrange(1, 9)}"])
        body = rng.choice(["out pins, 1", "out pins, 3", "mov pins, osr", "set pins, 1", "in pins, 1"])
        use = rng.choice([[f"{L}: {body}", f"jmp {r}--, {L}"], [f"jmp !{r}, {L}", "nop", f"{L}: set pins, 2"],
                          [f"skip {rng.choice(['xodd', 'x<y', 'x==y'])}", body], [body]])
        take = rng.choice([["pull"], ["pull"], ["pull ifempty"], []])
        return take + [load] + ([rng.choice([f"out {rng.choice('xy')}, {rng.randrange(1, 5)}", "mov isr, x", "mov y, x",
                                             "mov x, isr", "in osr, 4"])] if rng.random() < 0.4 else []) + use
    for _ in range(rng.randrange(1, 4)):
        k = rng.randrange(a, b + 1) if rng.random() < 0.5 else a
        new = [s + (f" side {rng.randrange(1 << sc)}" if sc else "") for s in snip()]
        lines[k:k] = new
        b += len(new)
    return "\n".join(lines)


def fuzz(count, seed=0):
    rng = random.Random(f"header-{seed}")
    st, holes = dict(programs=0, newly_passed=0, passed_already=0, flagged=0, flagged_moved=0, incomplete=0), []
    while st["programs"] < count:
        try:
            prog = assemble(gen_header_program(rng))
        except AsmError:
            continue
        cfg = gen_cfg(rng)
        sites = [pc for pc, w in enumerate(prog.code) if w >> 13 == 3 and cfg.autopull
                 or w >> 13 == 4 and w & 0xB0 == 0xA0]
        hdr = ",".join(f"{pc}:{rng.choice((16, 16, 8, 4, rng.randrange(1, 17)))}" for pc in sites if rng.random() < 0.7)
        if not hdr:
            continue
        cfg = T.parse_header(prog, cfg, hdr)
        r = T.analyse(prog, cfg)
        if not r.writes_pins:
            continue
        st["programs"] += 1
        if not r.complete:
            st["incomplete"] += 1
            continue
        if r.flagged:
            st["flagged"] += 1
            if st["flagged"] % 10 == 0:         # a sample: how often the flag is real
                st["flagged_moved"] += moved(prog, cfg, (seed, st["programs"]), envs=2)
            continue
        new = T.analyse(prog, T.replace(cfg, header=())).flagged
        st["newly_passed" if new else "passed_already"] += 1
        if new and moved(prog, cfg, (seed, st["programs"])):
            holes.append((cfg, "\n".join(s for _, s in prog.lines)))
    return st, holes


def test_fuzz():
    st, holes = fuzz(600, 1)
    assert st["newly_passed"] > 5 and not holes, (st, holes[:2])


if __name__ == "__main__":
    if sys.argv[1] == "pairs":
        for nm in ACCEPTED:
            print(nm, pairs(nm, int(sys.argv[2])), flush=True)
    else:
        s, hs = fuzz(int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 0)
        print(s, len(hs), "holes")
        for c, p in hs[:5]:
            print(c.text(), c.header, "\n" + p)
