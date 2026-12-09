"""VGA designs from a small JSON file: one command builds the programs and
the packet-RAM image, shows the budget and renders the frames.

    python3 -m pemu.video DESIGN.json [--frames N] [--out DIR] [--model] [--store]

A design (see sw/designs/sunset.json and plasma.json):

    {"chronium_video": 1,
     "title": "...",
     "background": {"stops": [[0, "#000055"], ..., [479, "#FF5500"]],
                    "dither": "ordered" | "none"},
     "picture": {"emu": true, "text": ["CHRO", "NIUM"], "ink": "G1"},
        or     {"rows": [32 strings of 64 characters, "#" = ink], "ink": "G1"},
        or     {"png": "file.png", "ink": "G1"}   (64x32, bright = ink)
     "pattern": {"curve": 1, "tilt": -480, "speed": 1, "twist": 8},
     "check": {"frames": [...], "sha256": [...]}}

background: one colour per line (480 lines, a table in the packet RAM read
by engine 0), linear between the stops, dithered over 4 lines. Colours are
the 64 the TinyVGA PMOD shows: each of R, G, B is 00, 55, AA or FF. The
picture's ink adds one high colour bit (R1, G1 or B1) to the background, so
that bit must be off in every stop: with ink G1, green is 00 or 55 (32
colours). A design has a picture or a pattern, not both.

pattern: the moving 64-colour pattern of vga_plasma on engines 1 and 2. Each
line is a run of a counter (the colour is its top 6 bits, in the order the
wires count, not a free palette): `curve` bends the bands (the step's change
per line), `tilt` sets their slope (the step at the top line), `speed` is
how many of the 64 colours the pattern moves on per frame (to the nearest
1/32), `twist` 8 keeps the two engines in step (smooth bands), other values
make interference. tilt is moved by the smallest amount that gives exactly
`speed`.

Rendering uses docs/playground/pemu.js (the JavaScript copy of the
cycle-accurate model, checked against model.py clock by clock) through node:
about a second per frame. --model renders the same frames with model.py (about a minute
a frame) and compares. Frames are counted from the first whole frame after
the start; their SHA-256 (of the 640x480 wire values) is stored in "check"
by --store and compared on every run.
"""

import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import tempfile

from . import vga
from .hostapi import HostApi
from .scene import Scene, SceneError
from .scenarios import PROGRAMS, program

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RENDER_JS = os.path.join(ROOT, "docs", "playground", "vga_render.js")
LEVELS = {0x00: 0, 0x55: 1, 0xAA: 2, 0xFF: 3}


class DesignError(ValueError):
    pass


def parse_colour(text, ink=None):
    """'#RRGGBB' with every channel 00, 55, AA or FF -> levels (r, g, b)."""
    t = text.strip().lstrip("#")
    if len(t) != 6:
        raise DesignError(f"colour {text!r}: write it as #RRGGBB")
    chans = [int(t[i:i + 2], 16) for i in (0, 2, 4)]
    for v in chans:
        if v not in LEVELS:
            near = "#" + "".join(f"{min(LEVELS, key=lambda k: abs(k - c)):02X}" for c in chans)
            raise DesignError(f"colour {text!r} is not one of the 64 (each channel 00, 55, AA or FF); nearest {near}")
    lv = tuple(LEVELS[v] for v in chans)
    if ink is not None and lv["RGB".index(ink[0])] >= 2:
        raise DesignError(f"colour {text!r}: the picture's ink is {ink}, so {ink[0]} must be 00 or 55 "
                          f"in the background")
    return lv


def picture_rows(pic, base_dir):
    if "rows" in pic:
        rows = pic["rows"]
        if len(rows) != vga.HEIGHT or any(len(r) != vga.WIDTH for r in rows):
            raise DesignError(f"picture rows: {vga.HEIGHT} rows of {vga.WIDTH} characters")
        return [[1 if ch in "#1Xx" else 0 for ch in r] for r in rows]
    if "png" in pic:
        from PIL import Image
        im = Image.open(os.path.join(base_dir, pic["png"])).convert("L")
        if im.size != (vga.WIDTH, vga.HEIGHT):
            raise DesignError(f"picture png must be {vga.WIDTH}x{vga.HEIGHT}, not {im.size}")
        return [[1 if im.getpixel((x, y)) > 127 else 0 for x in range(vga.WIDTH)] for y in range(vga.HEIGHT)]
    text = pic.get("text", [])
    try:
        return vga.emu_picture(text) if pic.get("emu") else vga.text_picture(text)
    except ValueError as e:
        raise DesignError(str(e)) from None


def pattern_params(pat):
    """(hi, lo): (C, S) for engines 1 and 2, from curve, tilt, speed, twist."""
    c, tilt = int(pat.get("curve", 1)), int(pat.get("tilt", 0))
    twist = int(pat.get("twist", 8))
    # one frame moves the counter by 480 S + C * (0 + 1 + ... + 479); one of
    # the 64 colours is 1024. 480 S reaches every multiple of 32, with S
    # unique modulo 2048: take the S nearest to tilt.
    tri = c * (vga.V_VISIBLE * (vga.V_VISIBLE - 1) // 2)
    off = tri % 32
    want = round((float(pat.get("speed", 1)) * 1024 - off) / 32) * 32 + off
    r = (want - tri) % 65536
    s0 = (r // 32) * pow(15, -1, 2048) % 2048
    s = min((s0 + 2048 * k for k in range(-32, 33)), key=lambda v: abs(v - tilt))
    return (c, s), (c * twist, s * twist)


class Design:
    def __init__(self, data, base_dir="."):
        if data.get("chronium_video") != 1:
            raise DesignError('a design starts with "chronium_video": 1')
        self.data, self.title = data, data.get("title", "")
        unknown = set(data) - {"chronium_video", "title", "palette", "background", "picture",
                               "pattern", "scene", "check", "frames"}
        if unknown:
            raise DesignError(f"unknown field(s) {sorted(unknown)}")
        self.palette = data.get("palette", {})
        pic, pat, bg = data.get("picture"), data.get("pattern"), data.get("background")
        self.scene = None
        if data.get("scene") is not None:
            if pic or pat or bg:
                raise DesignError("a scene is a whole design: leave out background, picture and pattern")
            try:
                self.scene = Scene(data["scene"], lambda c: parse_colour(self.palette.get(c, c)))
            except SceneError as e:
                raise DesignError(str(e)) from None
        if pic is not None and pat is not None:
            raise DesignError("a design has a picture or a pattern, not both (both use engine 1)")
        if pat is not None and bg is not None:
            raise DesignError("the pattern covers the whole screen: leave out the background")
        self.ink = None
        if pic:
            self.ink = pic.get("ink", "G1")
            if self.ink not in vga.INK_PINS:
                raise DesignError(f"ink must be one of {sorted(vga.INK_PINS)}")
        self.img = picture_rows(pic, base_dir) if pic else None
        self.pattern = pattern_params(pat) if pat is not None else None
        if bg:
            stops = [(int(line), parse_colour(self.palette.get(c, c), self.ink)) for line, c in bg["stops"]]
            try:
                levels = vga.gradient(stops, bg.get("dither", "ordered"))
            except ValueError as e:
                raise DesignError(str(e)) from None
            self.lines = [vga.line_byte(*c) for c in levels]
        else:
            self.lines = [vga.BLANK] * vga.V_VISIBLE

    @classmethod
    def load(cls, path):
        with open(path) as f:
            return cls(json.load(f), os.path.dirname(os.path.abspath(path)))

    # ----- what goes to the chip -----

    def programs(self):
        sync = program("vga_sync")
        if self.scene:
            return [sync, self.scene.program()] + ([self.scene.car_program()] if self.scene.car else [])
        if self.pattern:
            src = open(os.path.join(PROGRAMS, "vga_plasma.pasm")).read()
            return [sync, *vga.plasma_programs(src)]
        if self.img:
            return [sync, program("vga_pixels")]
        return [sync]

    async def setup(self, b):
        progs = self.programs()
        if self.scene:
            await self.scene.setup(b, progs[0])
        elif self.pattern:
            src = open(os.path.join(PROGRAMS, "vga_plasma.pasm")).read()
            await vga.setup_plasma(b, progs[0], src, *self.pattern)
        elif self.img:
            await vga.setup(b, vga.picture(self.img), progs[0], progs[1], self.lines,
                            vga.INK_PINS[self.ink])
        else:
            await vga.start_sync(b, progs[0], vga.ram_image([], self.lines))
            await b.start(1)

    def ram(self):
        if self.scene:
            return (self.scene.ram() + [0] * vga.RAM_WORDS)[:vga.RAM_WORDS]
        return vga.ram_image(vga.picture(self.img) if self.img else [], self.lines)

    def writes(self):
        rec = Recorder()
        asyncio.run(self.setup(rec))
        return rec.writes

    def expected(self, frame):
        """Frame `frame` (0 = the first whole frame) as the design says it
        must be: the check that the programs do what the design asks."""
        if self.scene:
            return self.scene.expected(frame + 1)
        if self.pattern:
            return vga.expected_plasma(*self.pattern, frame + 1)
        if self.img:
            return vga.expected_frame(self.img, self.lines, vga.INK_PINS[self.ink])
        return [[c & 0x77] * vga.H_VISIBLE for c in self.lines]

    def budget(self):
        if self.scene:
            return self.scene.budget()
        progs = self.programs()
        words = {"picture": vga.WIDTH * vga.HEIGHT // 16 if self.img else 0,
                 "line table": vga.TABLE_WORDS}
        used = sum(words.values())
        out = [f"packet RAM: {used} / {vga.RAM_WORDS} words hold data "
               + ", ".join(f"{k} {v}" for k, v in words.items() if v)
               + f"; engine 0's ring reads all {vga.RAM_WORDS} each frame (the rest are zeros it drops)"]
        roles = ["sync + background (1 colour per line)"]
        if self.img:
            roles.append(f"picture 64x32, 1 bit, ink {self.ink}: 20 clocks (10 screen pixels) per picture pixel")
        if self.pattern:
            roles += ["pattern, high bits R1 G1 B1: 4 clocks per pixel (320 wide)",
                      "pattern, low bits R0 G0 B0: 4 clocks per pixel (320 wide)"]
        for e, (p, role) in enumerate(zip(progs, roles)):
            out.append(f"engine {e}: {len(p)} / 512 instruction words, {role}")
        legal = 32 if self.ink else 64
        out.append(f"colours: background from {legal} legal colours" if not self.pattern
                   else "colours: all 64 (the counter's order)")
        if self.pattern:
            (c1, s1), (c2, s2) = self.pattern
            out.append(f"pattern registers: engine 1 C={c1} S={s1}, engine 2 C={c2} S={s2}")
        return out


class Recorder(HostApi):
    """A bench that only records the host's register writes."""

    def __init__(self):
        self.writes = []

    async def write(self, addr, value):
        self.writes.append([addr, value & 0xFFFF])

    async def read(self, addr, pop=True):
        raise RuntimeError("a design's setup only writes")


# ----- rendering -----

def render_js(design, frames):
    """Frames from pemu.js through node: a list of 480 rows of 640 values."""
    with tempfile.TemporaryDirectory() as d:
        job, out = os.path.join(d, "job.json"), os.path.join(d, "frames.bin")
        with open(job, "w") as f:
            json.dump({"writes": design.writes(), "frames": frames, "out": out}, f)
        r = subprocess.run(["node", RENDER_JS, job], capture_output=True, text=True, check=True)
        rep = json.loads(r.stdout)
        raw = open(out, "rb").read()
    if rep["nproblems"] or rep["frames"] != frames:
        raise RuntimeError(f"the frames are not clean VGA: {rep}")
    n = vga.H_VISIBLE * vga.V_VISIBLE
    return [[list(raw[k * n + y * vga.H_VISIBLE:k * n + (y + 1) * vga.H_VISIBLE])
             for y in range(vga.V_VISIBLE)] for k in range(frames)], rep


def render_model(design, frames):
    """The same frames from model.py (slow: about a minute a frame)."""
    from .bench import ModelBench

    async def run():
        b = ModelBench()
        await design.setup(b)
        mon = b.monitor(vga.VgaMonitor())
        await b.run((frames + 2) * vga.FRAME_CLOCKS - 2000)
        return vga.decode(mon.samples)
    got, problems = asyncio.run(run())
    if problems:
        raise RuntimeError(f"the frames are not clean VGA: {problems[:5]}")
    return got[:frames]


def frame_hash(frame):
    return hashlib.sha256(bytes(v for row in frame for v in row)).hexdigest()


def to_image(frame):
    from PIL import Image
    im = Image.new("RGB", (vga.H_VISIBLE, vga.V_VISIBLE))
    im.putdata([vga.to_rgb(c) for row in frame for c in row])
    return im


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m pemu.video", description=__doc__.split("\n\n")[0])
    ap.add_argument("design")
    ap.add_argument("--frames", type=int, default=None, help="frames to render (default: 1, or 30 for a pattern)")
    ap.add_argument("--out", default=None, help="folder for the PNG, GIF and RAM image (default: next to the design)")
    ap.add_argument("--model", action="store_true", help="also render with model.py and compare (slow)")
    ap.add_argument("--store", action="store_true", help="store the frame hashes in the design file")
    a = ap.parse_args(argv)
    try:
        d = Design.load(a.design)
    except DesignError as e:
        raise SystemExit(f"{a.design}: {e}")
    name = os.path.splitext(os.path.basename(a.design))[0]
    out = a.out or os.path.dirname(os.path.abspath(a.design))
    os.makedirs(out, exist_ok=True)
    print(f"{name}: {d.title}")
    for line in d.budget():
        print("  " + line)
    n = a.frames or d.data.get("frames") or (60 if d.pattern or d.scene else 1)
    frames, rep = render_js(d, n)
    print(f"  rendered {n} frame(s) with pemu.js in {rep['ms'] / 1000:.1f} s")
    hashes = [frame_hash(f) for f in frames]
    ok = all(f == d.expected(k) for k, f in enumerate(frames[:2]))
    print(f"  frames 0-{min(n, 2) - 1} {'match' if ok else 'DO NOT match'} what the design asks")
    colours = len({c for f in frames for row in f for c in row})
    print(f"  {colours} different colours on screen")
    to_image(frames[0]).save(os.path.join(out, f"{name}.png"))
    if n > 1:
        ims = [to_image(f) for f in frames]
        ims[0].save(os.path.join(out, f"{name}.gif"), save_all=True, append_images=ims[1:],
                    duration=20, loop=0)   # 50 frames a second (GIF players slow anything faster)
    with open(os.path.join(out, f"{name}-ram.json"), "w") as f:
        json.dump({"ram": d.ram(), "writes": d.writes()}, f)
    print(f"  wrote {name}.png{', ' + name + '.gif' if n > 1 else ''} and {name}-ram.json to {out}")
    check = d.data.get("check")
    if check:
        same = [h == hashes[k] for k, h in zip(check["frames"], check["sha256"]) if k < n]
        print(f"  stored hashes: {sum(same)} of {len(same)} match")
        ok = ok and all(same)
    if a.model:
        m = render_model(d, min(n, 2))
        same = [frame_hash(f) == hashes[k] for k, f in enumerate(m)]
        print(f"  model.py: {sum(same)} of {len(same)} frames identical to pemu.js")
        ok = ok and all(same)
    if a.store:
        d.data["check"] = {"frames": list(range(min(n, 2))), "sha256": hashes[:2]}
        with open(a.design, "w") as f:
            json.dump(d.data, f, indent=2)
            f.write("\n")
        print("  stored the hashes of frames 0-1 in the design")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
