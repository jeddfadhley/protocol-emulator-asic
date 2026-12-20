"""The browser playground's JavaScript model and assembler
(docs/playground/pemu.js) against the Python originals: random programs
with random host traffic and inputs, compared on every clock, plus the
assembler on every firmware file and on fuzzed source. Needs node."""

import glob
import html
import json
import os
import random
import re
import shutil
import subprocess

import pytest

from pemu import hwcheck
from pemu.asm import AsmError, assemble, disassemble
from pemu.host import ctrl, ctrl2
from pemu.model import A_BANK, A_CTRL, A_CTRL2, A_DMA0, A_RAM_ADDR, A_RAM_DATA, Core, dma_word, engine_base

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
CHECK = os.path.join(ROOT, "docs", "playground", "check.js")
NODE = shutil.which("node")


def digest(c, rdata):
    e = [[g.pc, g.delay, g.x, g.y, g.isr, g.isr_cnt, g.osr, g.osr_cnt, g.crc, g.crc_x, g.time, g.divcnt,
          g.stalled, g.timed_out, g.rx_ovf, g.tx_ovf, g.armed, g.edge_lvl, g.to_cnt, g.wake,
          g.annul, g.pop_armed, g.page, ",".join(map(str, g.txf)), ",".join(map(str, g.rxf))]
         for g in c.engines]
    ln = [[n.cfg, n.bitinc, n.sample_at, n.stat, n.phase, n.prev_in, n.prev_lvl, n.seen,
           n.unlocked, n.quiet, n.run_val, n.run_len, n.stuff_pend, n.hold, n.rx_bit, n.rx_clk,
           n.rx_evt] for n in c.lines]
    ram = 0
    for i, w in enumerate(c.ram):
        ram = (ram * 31 + w + i) % 1000000007
    dch = [[ch.addr, ch.count, ch.rx, ch.legacy] for ch in c.dch]
    return json.dumps([rdata, c.pin_out, c.pin_oe, c.pin_late, c.flags, c.ctrl, c.ctrl2, c.bank,
                       c.imem_sel, dch, c.ram_addr, c.sync1, c.sync2, c.pulses, ram, e, ln],
                      separators=(",", ":"))


def trace(seed, clocks):
    """Random programs (the hardware lockstep's generator), then the engines
    run freely while the host pokes registers, FIFOs, the RAM and DMA."""
    rng = random.Random(seed)
    if seed % 3 == 0:
        pair = [hwcheck.directed_program(rng, rng.choice(hwcheck.V4_PROGRAMS)) for _ in range(3)]
    else:
        pair = [hwcheck.random_program(rng) for _ in range(3)]  # v5 stage 4: three engines
    ops = [(0, 0, 1, 0, 0, a, v) for a, v in hwcheck.setup_writes(rng, pair)[:-1]]
    for e in range(3):
        if e == 2:
            ops.append((0, 0, 1, 0, 0, A_BANK, 1))
        ops.append((0, 0, 1, 0, 0, engine_base(e), rng.choice([0, 0, 1, 2, 5])))
    ops.append((0, 0, 1, 0, 0, A_BANK, 0))
    ops.append((0, 0, 1, 0, 0, A_CTRL2, ctrl2(enable=4, restart=4)))
    ops.append((0, 0, 1, 0, 0, A_CTRL, ctrl(enable=3, loopback=rng.random() < 0.5, restart=7)))
    ui, uio = rng.randrange(256), rng.randrange(256)
    while len(ops) < clocks:
        r = rng.random()
        if r < 0.1:
            ui, uio = rng.randrange(256), rng.randrange(256)
        r = rng.random()
        if r < 0.03:
            addr = rng.choice([rng.randrange(0x40, 0x80), engine_base(rng.randrange(2)) + 15,
                               A_RAM_DATA, A_RAM_ADDR, A_DMA0, A_DMA0 + 1, A_CTRL, A_BANK, A_CTRL2,
                               rng.choice([0x40, 0x41, 0x42, 0x50, 0x51, 0x52, 0x43])])  # v5 S5 with BANK.EXT
            value = rng.randrange(1 << 16)
            if addr == A_CTRL:
                value = ctrl(enable=3, loopback=value & 4, restart=value >> 4 & 7,
                             step=value >> 6 & 3, flush=value >> 8 & 3)
            if addr == A_CTRL2:
                value = rng.choice([0x1, 0x1, 0x11, value & 0x3FF])
            if addr == A_BANK:
                value = rng.choice([0, 0, 1, 1, 2, 3])
            if addr == 0x7A:
                # v5 stage 3: the playground has no MAC (pemu.js: MAC_CTRL
                # reads 0, mput/mget complete at once), so the host leaves
                # it disabled, as the playground's users find it
                continue
            ops.append((ui, uio, 1, 0, 0, addr, value))
        elif r < 0.06:
            addr = rng.choice([rng.randrange(0x40, 0x80), engine_base(rng.randrange(2)) + 15,
                               A_RAM_DATA])
            ops.append((ui, uio, 0, 0, 0, addr, 0, 1))  # v5: the pre-read
            ops.append((ui, uio, 0, 1, 0, addr, 0))
            ops.append((ui, uio, 0, 0, rng.random() < 0.9, addr, 0))
        else:
            ops.append((ui, uio, 0, 0, 0, 0, 0))
    return trace_cases(ops)


def warm_reset_trace():
    def write(addr, data):
        return (0, 0, 1, 0, 0, addr, data)

    load = (0, 0, 0, 1, 0, A_RAM_DATA, 0)
    return trace_cases([
        write(0, assemble("set flag, 0").code[0]),
        write(A_RAM_DATA, 0x1111), write(A_RAM_DATA, 0x2222),
        write(A_DMA0, dma_word(1, 1, rx=False)),
        (0x80, 0, 0, 0, 0, 0, 0, 0, 0),  # TX DMA reads word 1 on reset
        load,
        (0, 0, 0, 0, 0, A_RAM_DATA, 0, 1, 0),  # host pre-reads word 0 on reset
        load,
        write(A_RAM_ADDR, 1),
        (0, 0, 1, 0, 0, A_RAM_DATA, 0x3333, 1, 0),  # suppressed write holds SRAM output
        load,
        write(A_CTRL, ctrl(step=1)), load,  # execute the instruction retained across reset
    ])


def trace_cases(ops):
    c = Core()
    # pemu.js starts its memories at zero (as the playground shows them); the
    # two models are compared from the same contents, also when PEMU_MEMINIT
    # starts the Python model's memories random
    c.imem = [[0] * len(m) for m in c.imem]
    c.ram = [0] * len(c.ram)
    digests = []
    for ui_, uio_, we, re, rc, addr, wdata, *extra in ops:
        r = c.clock(ui_, uio_, we=bool(we), re=bool(re), rc=bool(rc), addr=addr, wdata=wdata,
                    pre=bool(extra and extra[0]), rst_n=len(extra) < 2 or bool(extra[1]))
        digests.append(digest(c, r))
    return {"ops": [list(map(int, o)) for o in ops], "digests": digests}


def asm_result(source):
    try:
        p = assemble(source)
    except AsmError:
        return {"error": True}
    return {"code": p.code, "labels": p.labels, "wrap": [p.wrap_bottom, p.wrap_top],
            "side": [p.side_count, p.side_pindir], "trap": p.trap, "name": p.name}


TOKENS = ["x", "y", "pins", "null", "isr", "osr", "crc", "time", "pc", "pindirs", "flag", "1",
          "0", "16", "17", "31", "32", "0x10", "0b11", "~x", "::y", "x + y", "y + time",
          "pins late", "!x", "x--", "y--", "!osre", "loop", "side 1", "[3]", "[40]", "[20]", "[7]",
          "[12] side 1", "timeout",
          "any", "edge", "gpio", "pin", "block", "noblock", "iffull", "ifempty", "x<y", "!flag 2",
          "x>=y", "x!=y", "rxfull", "txdata", "xneg", "BITS", ","]
MNEMS = ["jmp", "wait", "in", "out", "push", "pull", "mov", "set", "clr", "skip", "wake", "nop",
         ".word", "bogus"]


def fuzz_source(rng):
    sc = rng.choice([0, 0, 1, 2, 3])
    lines = [".program fuzz", ".define BITS 7"]
    if sc:
        lines.append(f".side_set {sc}" + (" pindirs" if rng.random() < 0.3 else ""))
    for i in range(rng.randrange(1, 6)):
        r = rng.random()
        if r < 0.35:
            w = rng.randrange(1 << 16)
            text = disassemble(w, sc)
        elif r < 0.6:
            # a valid instruction with a random side-set value and delay
            # (some out of range, in both orders)
            text = disassemble(rng.randrange(1 << 16), 0).split(" [")[0]
            side = f" side {rng.randrange(8)}" if rng.random() < 0.8 else ""
            delay = f" [{rng.randrange(34)}]" if rng.random() < 0.8 else ""
            text += side + delay if rng.random() < 0.7 else delay + side
        else:
            text = rng.choice(MNEMS) + " " + " ".join(rng.choice(TOKENS)
                                                     for _ in range(rng.randrange(4)))
            if sc and rng.random() < 0.7:
                text += f" side {rng.randrange(1 << sc)}"
        if rng.random() < 0.15:
            text = "loop: " + text if i == 0 else f"l{i}: " + text
        if rng.random() < 0.1:
            text += " ; comment"
        lines.append(text)
        if rng.random() < 0.05:
            lines.append(rng.choice([".wrap_target", ".wrap", ".trap loop", ".bogus"]))
    return "\n".join(lines) + "\n"


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_javascript_matches_python(tmp_path):
    traces = [trace(seed, 3000) for seed in range(60)]
    traces.append(warm_reset_trace())
    asm = []
    for path in sorted(glob.glob(os.path.join(ROOT, "sw", "programs", "*.pasm"))):
        src = open(path).read()
        asm.append({"source": src, "result": asm_result(src)})
    rng = random.Random(5)
    for _ in range(3000):
        src = fuzz_source(rng)
        asm.append({"source": src, "result": asm_result(src)})
    disasm = []
    for _ in range(20000):
        w, sc = rng.randrange(1 << 16), rng.randrange(4)
        disasm.append([w, sc, disassemble(w, sc)])
    cases = tmp_path / "cases.json"
    cases.write_text(json.dumps({"traces": traces, "asm": asm, "disasm": disasm}))
    r = subprocess.run([NODE, CHECK, str(cases)], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and r.stdout.startswith("OK"), r.stdout + r.stderr
    errors = sum(1 for a in asm if "error" in a["result"])
    assert 300 < errors < len(asm) - 300, "the fuzzer should give both good and bad programs"


def test_generated_files_are_up_to_date():
    """docs/playground/data.js and index.html match build.py's output (rerun
    python3 docs/playground/build.py after changing firmware or the page)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "build", os.path.join(ROOT, "docs", "playground", "build.py"))
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    data, _, html = build.build()
    pg = os.path.join(ROOT, "docs", "playground")
    assert open(os.path.join(pg, "data.js")).read() == data
    assert open(os.path.join(pg, "index.html")).read() == html


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_examples_decode_what_they_send():
    """Every playground example, run in node exactly as the page runs it."""
    from pemu import music, vga
    r = subprocess.run([NODE, os.path.join(ROOT, "docs", "playground", "check_examples.js")],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["uart"]["text"] == "Hi from Chronium!"
    assert "".join(out["uart"]["marks"]) == "Hi from Chronium!"
    assert out["leds"]["leds"] == [[0xFF, 0, 0], [0xFF, 0xA0, 0], [0x30, 0xD0, 0x30],
                                   [0, 0x60, 0xFF], [0xB0, 0x40, 0xFF]]
    img = vga.emu_picture(["CHRO", "NIUM"])
    assert out["vga"]["vga"]["rows"] == "".join(str(b) for row in img for b in row)
    assert out["vga"]["vga"]["linesOk"]
    names = [n for n, _ in music.ODE_TO_JOY]
    got = [n[0] for n in out["music"]["notes"]]      # the first 4 bars, by default
    assert len(got) >= 14 and got == names[:len(got)]
    for (name, hz, length), (_, steps) in zip(out["music"]["notes"][:-1], music.ODE_TO_JOY):   # the last: cut off
        assert abs(hz - music.played_frequency(music.half_period_x(music.note_number(name)))) < 0.2
        # each step is 0.25 s at 120 bpm; the simulation clock stands for 1 us
        assert abs(length / 1e6 - 0.25 * steps) < 0.03, (name, length, steps)
    assert out["music"]["audio"]["rms"] > 0.1
    # three voices (the third on a second chip): the melody pin plays the
    # melody the host sent, at the song's tick
    from pemu import arrange, songs
    want = [music.note_name(n) for t, v, n in arrange.song_events(songs.SMOOTH_GROOVES, 3)
            if v == 0 and n is not None and t < 4 * 4 * 60e6 / 95]
    melody = [n[0] for n in out["songs"]["notes"]]
    assert len(melody) >= len(want) - 2 and melody[:10] == want[:10]
    assert out["songs"]["audio"]["rms"] > 0.05
    # the UART example follows the divider the visitor sets (0, 3, 53)
    for u in out["uartDivs"]:
        assert u["text"] == "Hi" and u["marks"] == "Hi", u


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_dare_verdicts():
    """The dare (docs/playground/dare.js): the presets get the right verdict and line, and no
    shipped program is ever reported as held with an edge off the other run's write ticks."""
    r = subprocess.run([NODE, os.path.join(ROOT, "docs", "playground", "check_dare.js")],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    p = out["presets"]
    assert p["uart"]["kind"] == "held" and not p["uart"]["branched"]
    assert p["led"]["kind"] == "held" and p["led"]["branched"] and p["led"]["text"].startswith("jmp !x")
    assert p["count"]["kind"] == "moved" and p["count"]["text"] == "jmp x--, hold" and p["count"]["edge"]
    assert not [k for k, v in out["shipped"].items() if v["kind"] == "held" and v["edge"]]
    assert sum(v["kind"] == "held" for v in out["shipped"].values()) >= 50
    # write ticks differ, but no pin ever changes: not "moved"
    assert out["noEdge"]["kind"] == "held" and out["noEdge"]["edge"] is None
    assert out["noEdge"]["writesMoved"] is not None
    # the pins a wait reads are the same in both runs: a wait on an outside pin moves no edge
    assert out["waitOutside"]["kind"] == "held" and out["waitHeld"] == [15]
    assert out["jmpOutside"]["kind"] == "moved"


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_presets():
    """The presets (docs/playground/presets.js, ?preset=NAME): each runs a program from the repo unchanged,
    and its decoder reads back what was sent; the two dares give the verdicts their links promise."""
    from pemu import can
    sys_path = os.path.join(ROOT, "docs", "playground")
    import sys
    sys.path.insert(0, sys_path)
    from verify_run import verdict
    r = subprocess.run([NODE, os.path.join(sys_path, "check_presets.js")], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    ex = out["examples"]
    shipped = {os.path.basename(p)[:-5]: open(p).read() for p in glob.glob(os.path.join(ROOT, "sw", "programs", "*.pasm"))}
    maple = open(os.path.join(ROOT, "stranger", "maple_bus", "maple_tx.pasm")).read()
    for name, e in ex.items():
        assert e["sources"][0] in list(shipped.values()) + [maple], name
    assert ex["uart-send"]["text"] == ex["uart-send"]["expect"] == ex["uart-send"]["inputs"]["text"]
    assert "".join(ex["uart-send"]["marks"]) == ex["uart-send"]["inputs"]["text"]
    assert ex["uart-receive"]["text"] == ex["uart-receive"]["inputs"]["text"]
    assert [w & 0xFF for w in ex["uart-receive"]["received"]] == list(ex["uart-receive"]["inputs"]["text"].encode())
    assert ex["i2c"]["text"] == "START 50 W NACK C4 NACK 1A NACK 07 NACK STOP"
    # the 9-bit words engine 0 pushed: the bytes as read back from SDA, and NACK
    assert [w >> 1 for w in ex["i2c"]["received"]] == [0xA0, 0xC4, 0x1A, 0x07]
    assert all(w & 1 for w in ex["i2c"]["received"])
    assert ex["can"]["text"] == "ID 123 · data DE AD BE EF · CRC correct · no ACK (no other node)"
    crc = can.crc15(can.frame_fields(0x123, bytes.fromhex("DEADBEEF"))[:-15])
    assert f"CRC {crc:04X}" in ex["can"]["marks"]
    raw = [1, 0x3F, 0x2C, 0x51, 0x23, 0x7B, 0xF1, 0x05]
    ck = 0
    for b in raw:
        ck ^= b
    assert ex["maple"]["marks"][-1] == f"check {ck:02X}"
    assert ex["maple"]["text"].startswith(" ".join(f"{b:02X}" for b in raw) + f" · checksum on the wire {ck:02X}")
    # the page's CAN words are sw/pemu/can.py's
    js = subprocess.run([NODE, "-e", 'process.stdout.write(JSON.stringify(require(process.argv[1]).canWords(0x123, [0xDE, 0xAD, 0xBE, 0xEF])))',
                         os.path.join(sys_path, "presets.js")], capture_output=True, text=True, check=True).stdout
    assert json.loads(js) == can.tx_words(0x123, bytes.fromhex("DEADBEEF"))
    d = out["dares"]
    assert d["dare"]["kind"] == "held" and d["dare"]["prog"] == "uart_tx" and d["dare"]["edges"][0] > 0
    assert d["dare-flagged"]["kind"] == "moved" and d["dare-flagged"]["edge"]
    assert d["dare-flagged"]["line"] == 27 and d["dare-flagged"]["text"] == "jmp !x, byte"
    cfg = json.loads(subprocess.run([NODE, "-e", 'const PL = require(process.argv[1] + "/play.js"), PR = require(process.argv[1] + "/presets.js");'
                                     'process.stdout.write(JSON.stringify(PR.DARES.map((x) => PL.cfgOf(x.cfg))))', sys_path],
                                    capture_output=True, text=True, check=True).stdout)
    assert verdict(shipped["uart_tx"], cfg[0])["kind"] == "qualifies"
    v = verdict(shipped["onewire"], cfg[1])
    assert v["kind"] == "flagged" and [f[0] for f in v["flags"]] == [27]
    assert out["try"] == ["dare", "dare-flagged", "can", "maple"]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_tour_steps():
    """The guided tour (docs/playground/tour.js), step by step, in node."""
    r = subprocess.run([NODE, os.path.join(ROOT, "docs", "playground", "check_tour.js")],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert [s["id"] for s in out["steps"]] == ["program", "data", "speed", "two", "own", "next"]
    assert all(s["words"] <= 60 for s in out["steps"]), out["steps"]
    assert out["steps"][-1]["links"] == 6
    # 1: six instructions; every edge on the pin is made by one of them, on a
    # whole bit (8 ticks) after the start bit
    p = out["program"]
    assert p["instructions"] == 6 and p["claimedAll"] and p["glossed"] and p["edges"] > 0
    assert p["ticks"]["set pins, 0 [7]"] == [0, 80]
    assert p["ticks"]["out pins, 1"] == [8 * k for k in range(1, 9)] + [80 + 8 * k for k in range(1, 9)]
    # 2: the overlay: 32 different bytes, every edge of every run on one grid
    d = out["data"]
    assert d["ok"] and d["sameStart"] and d["onGrid"] and d["decoded"] and d["distinctTraces"] == 30
    assert d["gridTicks"] == [8 * k for k in range(10)]
    # 3: one bit is 8 ticks of (divider + 1) clocks, and the text gets through
    for s in out["speed"]:
        assert s["bitClocks"] == 8 * (s["div"] + 1) and s["text"] == "Hi", s
        assert abs(s["baud"] - 50e6 / (8 * (s["div"] + 1))) < 1e-6
    z = out["speedZero"]
    assert z["text"] == "0" and z["textGap"] == 64 and z["cal"] == 32 and z["cal53"] == 432, z
    assert out["dataEmpty"] == {"ok": False, "empty": True, "count": 0}
    assert out["dataStock"] == {"started": True, "empty": False}
    # 4: engine 1 on SPI does not move a single UART edge
    assert out["two"]["same"] and out["two"]["edges"] > 0 and out["two"]["spi"] == out["two"]["sent"]
    # the overlay and two-engine checks use the editor's program and divider
    e = out["dataEdited"]
    assert e["cpb"] == 48 and e["decoded"] == [0x00, 0x55]
    assert e["edges"] != e["stockEdges"]       # the shorter start bit shows
    assert out["twoEdited"]["same"] and out["twoEdited"]["spi"] == out["two"]["sent"]
    # 5: the challenge passes only when the blink period halves
    o = out["own"]
    assert o["start"] == 16 and o["halved"] == o["target"] == 8 and o["uneven"] == 8 and o["stuck"] is None


def _chrome():
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        if shutil.which(name):
            return shutil.which(name)
    mac = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    return mac if os.path.exists(mac) else None


@pytest.mark.skipif(_chrome() is None, reason="Chrome is not installed")
def test_tour_in_headless_chrome(tmp_path):
    """The built page in headless Chrome: ?selftest opens every tour step,
    clicks through it (the overlay, divider 53, the challenge solved) and
    writes what it saw into the page."""
    page = tmp_path / "index.html"   # a path without spaces
    shutil.copy(os.path.join(ROOT, "docs", "playground", "index.html"), page)
    for attempt in range(2):
        try:
            r = subprocess.run([_chrome(), "--headless=new", "--disable-gpu", "--no-sandbox",
                                f"--user-data-dir={tmp_path / f'profile-{attempt}'}",
                                "--virtual-time-budget=20000", "--dump-dom", page.as_uri() + "?selftest#uart"],
                               capture_output=True, text=True, timeout=300, check=True)
            break
        except subprocess.TimeoutExpired:
            if attempt:
                raise
    m = re.search(r'<pre id="selftest">(.*?)</pre>', r.stdout)
    assert m, r.stdout[-2000:] + r.stderr[-2000:]
    out = json.loads(html.unescape(m.group(1)))
    assert out["ok"], out
    assert [s["step"] for s in out["steps"]] == [1, 2, 3, 4, 5, 6]
    assert out["steps"][1]["overlay"] == 8 and out["steps"][2]["bits53"] == 432


@pytest.mark.skipif(_chrome() is None, reason="Chrome is not installed")
def test_editor_overlay_in_headless_chrome(tmp_path):
    """The program editor draws its coloured text in an overlay under a
    transparent textarea. ?editortest loads an example, types, pastes and
    scrolls, and checks that the overlay shows exactly the textarea's text
    at the same place (not clipped), and that highlights sit under the text."""
    page = tmp_path / "index.html"
    shutil.copy(os.path.join(ROOT, "docs", "playground", "index.html"), page)
    r = subprocess.run([_chrome(), "--headless=new", "--disable-gpu", "--no-sandbox",
                        f"--user-data-dir={tmp_path / 'profile'}", "--virtual-time-budget=10000",
                        "--dump-dom", page.as_uri() + "?editortest#uart"],
                       capture_output=True, text=True, timeout=120)
    m = re.search(r'<pre id="editortest">(.*?)</pre>', r.stdout)
    assert m, r.stdout[-2000:] + r.stderr[-2000:]
    out = json.loads(html.unescape(m.group(1)))
    assert out["ok"], out
    assert [c["name"] for c in out["checks"]] == ["loaded", "typed", "pasted", "scrolled", "middle",
                                                  "example switched"]


@pytest.mark.skipif(_chrome() is None, reason="Chrome is not installed")
def test_routes_and_verify_state_in_headless_chrome(tmp_path):
    """?routetest, served over http (Verify needs it): #verify, #content, Back and Forward keep an edited
    program (a preset and an example); an example's name still loads it; an edit takes a verify result
    down; a reply for an older version is not shown; Stop while Python loads gives the button back."""
    import functools
    import http.server
    import threading
    shutil.copy(os.path.join(ROOT, "docs", "playground", "index.html"), tmp_path / "index.html")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        for n, query in enumerate(["?preset=maple&routetest", "?routetest#uart"]):
            r = subprocess.run([_chrome(), "--headless=new", "--disable-gpu", "--no-sandbox",
                                f"--user-data-dir={tmp_path / f'profile-{n}'}", "--virtual-time-budget=20000",
                                "--dump-dom", f"http://127.0.0.1:{srv.server_port}/index.html{query}"],
                               capture_output=True, text=True, timeout=300)
            m = re.search(r'<pre id="routetest">(.*?)</pre>', r.stdout)
            assert m, r.stdout[-2000:] + r.stderr[-2000:]
            out = json.loads(html.unescape(m.group(1)))
            assert out["ok"], (query, out)
            assert [c["name"] for c in out["checks"]] == ["edited", "#verify", "#content", "back", "forward",
                                                          "its own address", "#leds loads", "edit clears result",
                                                          "run clears note", "stop while loading", "stale reply dropped"]
    finally:
        srv.shutdown()


@pytest.mark.skipif(_chrome() is None, reason="Chrome is not installed")
def test_presets_in_headless_chrome(tmp_path):
    """The built page in headless Chrome: ?presettest loads every preset as its link does and
    writes what the page then shows (decoded output, the dare's verdict and traces)."""
    page = tmp_path / "index.html"
    shutil.copy(os.path.join(ROOT, "docs", "playground", "index.html"), page)
    r = subprocess.run([_chrome(), "--headless=new", "--disable-gpu", "--no-sandbox",
                        f"--user-data-dir={tmp_path / 'profile'}", "--virtual-time-budget=20000",
                        "--dump-dom", page.as_uri() + "?presettest"], capture_output=True, text=True, timeout=300)
    m = re.search(r'<pre id="presettest">(.*?)</pre>', r.stdout)
    assert m, r.stdout[-2000:] + r.stderr[-2000:]
    out = json.loads(html.unescape(m.group(1)))
    assert out["ok"], out
    assert out["strip"][:4] == ["?preset=dare", "?preset=dare-flagged", "?preset=can", "?preset=maple"]
    ex = out["examples"]
    assert ex["uart-send"]["match"] and ex["uart-receive"]["match"]
    assert "checksum on the wire EF" in ex["maple"]["out"] and "CRC correct" in ex["can"]["out"]
    assert ex["uart-send"]["timing"] == "timing qualifies"
    d = out["dares"]
    assert d["dare"]["verdict"] == "verdict held" and "Timing tool: qualifies" in d["dare"]["text"]
    assert d["dare-flagged"]["verdict"] == "verdict moved" and "Timing tool: flagged. Line 27" in d["dare-flagged"]["text"]
    assert d["dare"]["editor"] and d["dare-flagged"]["editor"]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_verify_with_the_real_model():
    """The page's "Verify with the real model": play.js records a run (opts.record), and
    docs/playground/verify_run.py replays it on the Python model, as the page's worker does in Pyodide.
    Examples as the page runs them agree; a changed pin, read or program word is reported at its clock."""
    import sys
    sys.path.insert(0, os.path.join(ROOT, "docs", "playground"))
    import verify_run
    r = subprocess.run([NODE, os.path.join(ROOT, "docs", "playground", "check_verify.js"), "60000",
                        "uart", "leds", "blink", "songs",
                        "uart-send", "uart-receive", "i2c", "can", "maple"], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    recs = json.loads(r.stdout)
    for name, rec in recs.items():
        out = json.loads(verify_run.replay(json.dumps(rec)))
        assert out["match"] and out["first"] is None, (name, out["first"])
        assert out["clocks"] == min(rec["clocks"], 60000) and out["digests"] >= 1
    assert json.loads(verify_run.replay(json.dumps(recs["uart"])))["reads"] > 0
    assert json.loads(verify_run.replay(json.dumps(recs["songs"])))["clocks"] == 60000   # capped
    # a pin_out bit flipped in the JavaScript record: reported at that clock, as a pin
    rec = json.loads(json.dumps(recs["uart"]))
    k = rec["pins"][0][40]
    rec["pins"][1][40] ^= 1 << 12
    out = json.loads(verify_run.replay(json.dumps(rec)))
    assert not out["match"] and out["first"]["kind"] == "pins" and out["first"]["clock"] == k
    # a read the JavaScript model answered differently
    rec = json.loads(json.dumps(recs["uart"]))
    rec["reads"][3][1] ^= 1
    out = json.loads(verify_run.replay(json.dumps(rec)))
    assert out["first"]["kind"] == "read" and out["first"]["clock"] == rec["reads"][3][0]
    # pemu.js assembling one word differently
    rec = json.loads(json.dumps(recs["blink"]))
    rec["asm"][0]["code"][1] ^= 1
    out = json.loads(verify_run.replay(json.dumps(rec)))
    assert not out["match"] and out["first"] is None and not out["asm"][0]["same"]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_long_programs_load_page_by_page():
    """A program over 64 words goes in page by page (addresses 64+ are registers): the words in each
    engine's instruction memory are the assembled words, in pemu.js and, replayed, in the Python model."""
    import sys
    sys.path.insert(0, os.path.join(ROOT, "docs", "playground"))
    import verify_run
    from pemu.host import A_IMEM_PAGE
    r = subprocess.run([NODE, os.path.join(ROOT, "docs", "playground", "check_load.js")],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert sorted({k.split("/")[0] for k in got}) == ["usb_ls_hid", "w512", "w64", "w65"]
    for name, x in got.items():
        assert x["differ"] == 0, name
        out = json.loads(verify_run.replay(json.dumps(x["rec"])))
        assert out["match"], (name, out["first"])
        e = int(name.split("/")[1])
        assert out["asm"][e]["loaded"] and out["asm"][e]["words"] == x["words"], name
    assert got["usb_ls_hid/0"]["words"] == 363 and got["w512/2"]["words"] == 512
    # the old loader (no page writes): the replay reports the memory as not holding the program
    rec = json.loads(json.dumps(got["w65/0"]["rec"]))
    rec["ops"] = [op for op in rec["ops"] if not (op[2] & 1 and op[3] == A_IMEM_PAGE)]
    out = json.loads(verify_run.replay(json.dumps(rec)))
    assert not out["match"] and out["asm"][0]["loaded"] is False
