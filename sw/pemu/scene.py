"""The synthwave scene (vga_scene on engine 1): a design's "scene" object
to the stream of line records, and the frame it must give.

Lines 0 .. horizon-1 are sky (one colour) with the sun: one run of colour
per line, its colour from its own gradient, with horizontal stripes where
the sky shows through. Lines from the horizon down are ground: the ground
colour beside a road in the middle (the sky's colour, with edges in the grid
colour), and horizontal grid lines that the chip moves toward the viewer by
itself (vga_scene: depth + TIME). The first `haze` ground lines are sky.
See sw/programs/vga_scene.pasm for the record formats.
"""

import math
import os
import re

from . import vga

FRAME_TIME = vga.FRAME_CLOCKS          # TIME (1 tick a clock) moves on this much a frame
LINE_TIME = vga.LINE_CLOCKS
# TIME at vga_scene's `mov x, x + time` in line 0 of the frame the engines
# start in (measured on the model; checked by every frame comparison).
T0 = 304
ROAD_SUM = 154          # L + W puts the centre line on pixels 319-320
ROAD_MAX = 150          # W: the road is 4W + 16 pixels, edges included
SPEEDS = {"slow": 8, "medium": 7, "fast": 6}   # GRID_LO: the grid's period is 2^(GRID_LO + 4)
SCENE_KEYS = {"horizon", "sky", "ground", "sun", "road", "grid", "silhouettes", "car", "palms", "title", "hills"}
CAR_CELL = 4            # vga_car: 4-pixel cells (8 clocks)
CAR_HALF = 22           # cells in each half
CAR_LEFT = 320 - CAR_HALF * CAR_CELL    # pixel 232
CAR_ROW_LINES = 4       # each row is drawn on 4 lines
PALM_WIDTH = 16         # palm bitmap: 16 cells a row (one word), up to 32 rows
PALM_ROWS_MAX = 32
PALM_CELL_MIN, PALM_CELL_MAX = 2, 16    # the palm cell loop: 2 cell clocks, 4 to 32
PALM_CHECK_FRAMES = 64  # frames the palm background check covers (the grid and kerbs move)
PALM_COUNT_MAX = 3      # palms a side (a MAC slot each: acc0, acc1, rdq)
HILL_BLOCKS = [      # vga_scene's hill line and its moved end of frame, put in the ground pages' padding
"""hill:
    out x, 8                    ; A: pixel a = 2 A + 6
    out null, 4
    wait 1 flag LINE    [31]
    nop                 [14]
    mov pins, isr       [3]     ; pixel 0: the hill (the ground colour)
ha:
    jmp x--, ha         [3]
    set pins, RIM               ; pixel a - 2: the rim (keeps G0 and B0)
    ljmp hill2""",
"""hill2:
    nop
    mov pins, y                 ; pixel a: the sky
    out x, 8            [2]     ; B: the sun from pixel a + 2 B + 4
hb:
    jmp x--, hb         [3]
    out pins, 8                 ; the sun (or the sky again)
    out x, 8                    ; W: 2 W + 3 pixels of it
hw:
    jmp x--, hw         [3]
    mov pins, y                 ; the sky
    out x, 8                    ; D: the right rim 2 D + 3 pixels on
hd:
    jmp x--, hd         [3]
    set pins, RIM               ; pixel b: the rim
    ljmp hill3""",
"""hill3:
    nop
    mov pins, isr               ; pixel b + 2: the hill
    ljmp next""",
"""endf:
    out null, 13
    out x, 16                   ; words to drop - 1
drop:
    out null, 16
    jmp x--, drop
    ljmp next""",
]
HILL_A_MIN, HILL_B_MAX = 6, 636     # hill edges: the left rim from pixel 4, the right rim ends at 637
PALM_GAP = 16           # pixels between palm boxes


def ROAD_MAX_BOTTOM(road_w, h):
    """W at the bottom line (as in Scene: the road's half width in loop steps)."""
    return min(ROAD_MAX, max(0, round((road_w * (vga.V_VISIBLE - h) / (vga.V_VISIBLE - h) - 16) / 4)))


def _words(lines):
    """Instruction words in pasm lines (ljmp is 2)."""
    n = 0
    for line in lines:
        t = line.split(";")[0].strip()
        if re.match(r"^[A-Za-z0-9_]+:", t):
            t = t.split(":", 1)[1].strip()
        if t and not t.startswith("."):
            n += 2 if t.split()[0] == "ljmp" else 1
    return n


class SceneError(ValueError):
    pass


def _keys(obj, allowed, where):
    extra = set(obj) - set(allowed)
    if extra:
        raise SceneError(f"{where}: unknown field(s) {sorted(extra)}")


class Scene:
    def __init__(self, data, colour):
        """data: the design's "scene" object; colour(text) -> levels (r, g, b)."""
        _keys(data, SCENE_KEYS, "scene")
        if "silhouettes" in data:
            raise SceneError("scene.silhouettes is planned, not built yet")
        byte = lambda c: vga.line_byte(*colour(c))   # noqa: E731
        self.horizon = h = int(data.get("horizon", 300))
        if not 100 <= h <= 460:
            raise SceneError("scene.horizon must be a line from 100 to 460")
        sky, ground = data.get("sky", {}), data.get("ground", {})
        _keys(sky, {"colour"}, "scene.sky")
        _keys(ground, {"colour"}, "scene.ground")
        self.sky = byte(sky.get("colour", "#000055"))
        self.ground = byte(ground.get("colour", "#000000"))
        grid = data.get("grid", {})
        _keys(grid, {"colour", "lines", "speed", "haze"}, "scene.grid")
        self.grid = byte(grid.get("colour", "#FF00AA"))
        speed = grid.get("speed", "slow")
        if speed not in SPEEDS:
            raise SceneError(f"scene.grid.speed must be one of {list(SPEEDS)}")
        self.grid_lo = SPEEDS[speed]
        self.period = 1 << (self.grid_lo + 4)
        lines = float(grid.get("lines", 10))
        self.haze = int(grid.get("haze", 4))
        road = data.get("road", {})
        _keys(road, {"width", "vanish", "dash", "kerb"}, "scene.road")
        road_w = int(road.get("width", 360))         # at the bottom line, edges included
        vanish = int(road.get("vanish", 320))
        if vanish % 2 or not 160 <= vanish <= 480:
            raise SceneError("scene.road.vanish must be an even x from 160 to 480")
        self.dash = self._dash(road.get("dash"), colour)
        self.kerb = self._kerb(road.get("kerb"), colour)
        self.kerb_w = {}             # line -> kerb width (pixels)
        sun = data.get("sun")
        self.sun_left = vga.SUN_MIN
        self.records = []        # per line: ("sky",), ("sun", left, width, colour), ("ground", depth, left, W)
        sun_lines = {}
        if sun:
            sun_lines = self._sun(sun, colour)
        for y in range(vga.V_VISIBLE):
            if y < h:
                self.records.append(sun_lines.get(y, ("sky",)))
                continue
            n = y - h + 1
            if n <= self.haze:
                self.records.append(("sky",))
                continue
            depth = round(lines * self.period * (self.haze + 1) / n)
            full = road_w * n / (vga.V_VISIBLE - h)         # the road, edges included
            w = min(ROAD_MAX, max(0, round((full - 16) / 4)))
            centre = vanish + (320 - vanish) * n / (vga.V_VISIBLE - h)
            L = round((centre - 320) / 2) + ROAD_SUM - w    # the centre line on pixels 2L + 2W + 11, + 1
            if not 0 <= L <= 255:
                raise SceneError(f"scene.road: line {y} puts the road off the screen")
            if self.kerb:
                # the kerb grows with the road: the nearest of the widths the chip has
                want = self.kerb["width"] * (4 * w + 16) / (4 * ROAD_MAX_BOTTOM(road_w, h) + 16)
                kw = min(self.kerb["widths"], key=lambda v: (abs(v - want), v))
                self.kerb_w[y] = kw
                if L < kw // 2 + 1 or 2 * L + 4 * w + 20 + kw > vga.H_VISIBLE:
                    raise SceneError(f"scene.road.kerb: on line {y} a kerb is off the screen")
            self.records.append(("ground", depth, L, w))
        self.car = self._car(data.get("car"), colour, vanish) if data.get("car") is not None else None
        self.palms = self._palms(data["palms"], colour, vanish) if data.get("palms") is not None else None
        self.title = self._title(data["title"], colour) if data.get("title") is not None else None
        self.hills = self._hills(data["hills"], colour) if data.get("hills") is not None else None
        if self.palms:
            self.palm_check(range(PALM_CHECK_FRAMES))

    def _car(self, car, colour, vanish):
        """The car (vga_car on engine 2): rows of the left half ('#' ink,
        'o' the light colour, '.' clear), mirrored about pixel 320."""
        _keys(car, {"rows", "cell", "bottom", "light"}, "scene.car")
        if int(car.get("cell", CAR_CELL)) != CAR_CELL:
            raise SceneError(f"scene.car.cell: the chip draws cells of {CAR_CELL} pixels")
        rows = car.get("rows")
        if not isinstance(rows, list) or not rows or len(rows) > 40:
            raise SceneError("scene.car.rows must be 1 to 40 strings")
        light = vga.line_byte(*colour(car.get("light", "#FF0055")))
        out = []
        for i, r in enumerate(rows):
            if not isinstance(r, str) or len(r) != CAR_HALF or set(r) - set(".#o"):
                raise SceneError(f"scene.car.rows[{i}] must be {CAR_HALF} characters of '.', '#', 'o'")
            if "#" in r and "o" in r:
                raise SceneError(f"scene.car.rows[{i}]: a row is all black or all light ('#' or 'o', not both)")
            out.append(("o" in r, [c != "." for c in r]))
        bottom = int(car.get("bottom", 474))
        top = bottom - len(rows) * CAR_ROW_LINES + 1
        if vanish != 320:
            raise SceneError("scene.car needs road.vanish 320 (the car sits on the centre line)")
        if top <= self.horizon or bottom > vga.V_VISIBLE - 1:
            raise SceneError("scene.car must be below the horizon and above line 480")
        for y in range(top, bottom + 1):
            rec = self.records[y]
            if rec[0] != "ground":
                raise SceneError(f"scene.car: line {y} has no road")
            _, _, L, W = rec
            x0 = 4 + 2 * L
            if x0 + 2 > CAR_LEFT or 640 - CAR_LEFT + CAR_CELL > x0 + 4 + 4 * W + 10:
                raise SceneError(f"scene.car: on line {y} the car (pixels {CAR_LEFT}-"
                                 f"{639 - CAR_LEFT + CAR_CELL}) is not inside the road")
        return {"rows": out, "top": top, "bottom": bottom, "light": light}

    def car_words(self):
        """Packet-RAM words 0.. for vga_car (empty without a car)."""
        if not self.car:
            return []
        def bits(cells):
            v = 0
            for c in cells:
                v = v << 1 | int(c)
            return v << (16 - len(cells))
        # lines to skip before the car: from the frame, or after the palms' foot line
        skip = self.car["top"] - 1 if not self.palms else self.car["top"] - self.palms["last"] - 2
        words = [skip, 0, 0, 0, 0, 0]
        for lit, cells in self.car["rows"]:
            ink = self.car["light"] if lit else vga.BLANK
            words += [ink, bits(cells[:11]), bits(cells[11:]), 0,
                      bits(cells[20:9:-1]), bits(cells[9::-1] + [False])]
        return words + [0]     # the end record: ink 0 (vga_car reads 5 more words, any data)

    def car_program(self):
        from .asm import assemble
        return assemble(self.engine2_source())

    def _dash(self, value, colour):
        """The centre line's 5 set-pin bits (R1 G1 B1 VSYNC R0). The chip
        keeps G0 and B0 from the road, so the dash colour must share them."""
        road = self.sky
        if value is None:
            return 0b11011                              # red 3, green 2 + the road's G0, B0
        if value is False:
            return road & 0x1F                          # no centre line: the road's own colour
        if not isinstance(value, dict):
            raise SceneError("scene.road.dash must be an object, or false")
        _keys(value, {"colour", "width", "per_square", "length", "gap"}, "scene.road.dash")
        if value.get("width", 2) != 2 or value.get("per_square", 1) != 1 \
                or value.get("length", 1) != value.get("gap", 1):
            raise SceneError("scene.road.dash: the chip draws width 2, per_square 1 and "
                             "length = gap (other values are planned)")
        if "colour" not in value:
            return 0b11011
        c = vga.line_byte(*colour(value["colour"]))
        if (c ^ road) & 0x60:
            raise SceneError("scene.road.dash must keep the road's low green and blue bits "
                             f"(green {road >> 5 & 1}, blue {road >> 6 & 1} in the low bit)")
        return c & 0x1F

    def _kerb(self, value, colour):
        """Kerbs: a stripe just outside each road edge, colour A when the
        centre line is on, else B. A colour is the grid, ground or sky
        colour (any of the 64), or one that keeps the low green and blue
        bits of both the ground and the grid (`set pins` writes R1 G1 B1 R0)."""
        if value is None or value is False:
            return None
        if not isinstance(value, dict):
            raise SceneError("scene.road.kerb must be an object, or false")
        _keys(value, {"width", "colours"}, "scene.road.kerb")
        width = int(value.get("width", 18))
        if width % 2 or not 2 <= width <= 30:
            raise SceneError("scene.road.kerb.width (at the bottom line) must be an even number of pixels, 2-30")
        cols = value.get("colours", ["#FFAAFF", "#FF0055"])
        if not isinstance(cols, list) or len(cols) != 2:
            raise SceneError("scene.road.kerb.colours must be two colours [A, B]")
        out = []
        for c in cols:
            c = vga.line_byte(*colour(c))
            if c == self.grid:
                ins = "mov pins, crc"
            elif c == self.ground:
                ins = "mov pins, isr"
            elif c == self.sky:
                ins = "mov pins, y"
            elif (c ^ self.ground) & 0x60 or (c ^ self.grid) & 0x60:
                raise SceneError("scene.road.kerb.colours: a kerb colour must be the grid, ground or sky "
                                 "colour, or keep the low green and blue bits of the ground and the grid")
            else:
                ins = f"set pins, {c & 0x1F}"
            out.append((c, ins))
        # 7 widths from 2 to `width` (even): one copy of the ground code each
        widths = sorted({max(2, 2 * round((2 + (width - 2) * i / 6) / 2)) for i in range(7)})
        return {"width": width, "widths": widths, "a": out[0], "b": out[1]}

    def _sun(self, sun, colour):
        _keys(sun, {"centre", "radius", "stops", "stripes"}, "scene.sun")
        cx, cy = (int(v) for v in sun.get("centre", [320, 200]))
        r = int(sun.get("radius", 110))
        if not 8 <= r <= 126:
            raise SceneError("scene.sun.radius must be 8 to 126 pixels")
        left0 = cx - r
        if left0 < vga.SUN_MIN or cx + r > 630:
            raise SceneError("the sun must fit on the screen (its left edge 12 pixels or more from the edge)")
        self.sun_left = left0
        top, bottom = max(0, cy - r), min(self.horizon - 1, cy + r)
        stops = sorted((float(f), colour(c)) for f, c in sun.get("stops", [[0.0, "#FFFF55"], [1.0, "#FF0055"]]))
        span = 2 * r

        def sun_colour(y):
            # the sun's own gradient from its top (0.0) to its bottom (1.0),
            # dithered over 4 lines like the background
            f = (y + 0.5 - (cy - r)) / span
            k = max([i for i, (g, _) in enumerate(stops) if g <= f] or [0])
            (f0, c0), (f1, c1) = stops[k], stops[min(k + 1, len(stops) - 1)]
            u = 0 if f1 == f0 else min(1, max(0, (f - f0) / (f1 - f0)))
            t = (vga.BAYER4[y % 4] + 0.5) / 4
            return vga.line_byte(*(min(3, int(a + (b - a) * u + t)) for a, b in zip(c0, c1)))
        st = sun.get("stripes", {})
        _keys(st, {"from", "count", "gap", "speed"}, "scene.sun.stripes")
        if st.get("speed", 0):
            raise SceneError("moving stripes (scene.sun.stripes.speed) are planned, not built yet")
        gaps = set()
        count = int(st.get("count", 0))
        if count:
            g0, g1 = (int(v) for v in st.get("gap", [2, 8]))
            y0 = cy - r + float(st.get("from", 0.5)) * span
            step = (cy + r - y0) / count
            for k in range(count):
                g = g0 + (g1 - g0) * k / max(1, count - 1)
                c = y0 + step * (k + 0.5)
                gaps.update(range(round(c - g / 2), round(c - g / 2) + max(1, round(g))))
        out = {}
        for y in range(top, bottom + 1):
            if y in gaps:
                continue
            dy = y + 0.5 - cy
            if abs(dy) >= r:
                continue
            hw = math.sqrt(r * r - dy * dy)
            W = round((2 * hw - 3) / 2)
            if W < 0:
                continue
            L = round((cx - hw - left0) / 2)
            L = min(63, max(0, L))
            out[y] = ("sun", L, W, sun_colour(y))
        return out


    def _palms(self, palms, colour, vanish):
        """Palms (engine 2, on the lines above the car): one 16-wide bitmap of up
        to 32 rows, drawn `count` times a side at shrinking cell sizes, mirrored
        about pixel 319.5 (the contract's placement, from depth z = near)."""
        _keys(palms, {"rows", "anchor", "count", "x", "cell", "spacing", "speed", "aim", "near", "colour"},
              "scene.palms")
        if not self.car:
            raise SceneError("scene.palms needs scene.car (engine 2 runs both)")
        rows = palms.get("rows")
        if not isinstance(rows, list) or not 1 <= len(rows) <= PALM_ROWS_MAX:
            raise SceneError(f"scene.palms.rows must be 1 to {PALM_ROWS_MAX} strings")
        bits = []
        for i, r in enumerate(rows):
            if not isinstance(r, str) or len(r) > PALM_WIDTH or set(r) - set(".#"):
                raise SceneError(f"scene.palms.rows[{i}] must be up to {PALM_WIDTH} characters of '.', '#'")
            bits.append([c == "#" for c in r.ljust(PALM_WIDTH, ".")])
        count = int(palms.get("count", 1))
        if not 1 <= count <= PALM_COUNT_MAX:
            raise SceneError(f"scene.palms.count: this build draws 1 to {PALM_COUNT_MAX} palms a side")
        if float(palms.get("speed", 0)) != 0:
            raise SceneError("scene.palms.speed: this build draws still palms (speed 0)")
        anchor = int(palms.get("anchor", 5))
        near = float(palms.get("near", 1))
        spacing = float(palms.get("spacing", 1))
        aim = float(palms.get("aim", vanish))
        out = []
        for i in range(count):
            z = near + i * spacing
            cell = max(2, 2 * round(float(palms.get("cell", 10)) / z / 2))
            if not PALM_CELL_MIN <= cell <= PALM_CELL_MAX:
                raise SceneError(f"scene.palms: palm {i} has cells of {cell} px; the chip draws "
                                 f"{PALM_CELL_MIN}-{PALM_CELL_MAX} px")
            foot = self.horizon - 1 + round((vga.V_VISIBLE - self.horizon) / z)
            foot_x = 2 * math.floor((aim + (float(palms.get("x", 8)) - aim) / z) / 2)
            left = foot_x - anchor * cell
            top = foot - len(rows) * cell + 1
            if left < 2:
                raise SceneError(f"scene.palms: palm {i} starts at pixel {left}; it must start at pixel 2 or more")
            if top < 1:
                raise SceneError(f"scene.palms: palm {i}'s top line {top} is above the screen")
            if foot > self.car["top"] - 2:
                raise SceneError(f"scene.palms: palm {i}'s foot (line {foot}) must be at least 2 lines above "
                                 f"the car (line {self.car['top']})")
            out.append({"cell": cell, "left": left, "right": 640 - left - PALM_WIDTH * cell,
                        "top": top, "foot": foot, "slot": i})
        # every palm is drawn on every palm line (out of its rows: no ink), left to right
        order = sorted(out, key=lambda q: q["left"])
        for a, b in zip(order, order[1:]):
            if b["left"] < a["left"] + PALM_WIDTH * a["cell"] + PALM_GAP:
                raise SceneError(f"scene.palms: palms at pixels {a['left']} and {b['left']} are less than "
                                 f"{PALM_GAP} pixels apart (each palm's box is 16 cells wide)")
        inner = order[-1]
        if inner["left"] + PALM_WIDTH * inner["cell"] + PALM_GAP // 2 > 320:
            raise SceneError(f"scene.palms: the palm at pixel {inner['left']} is less than {PALM_GAP} pixels "
                             f"from its mirror image")
        ink = vga.line_byte(*colour(palms.get("colour", "#000000")))
        return {"rows": bits, "list": out, "order": order, "ink": ink, "road": self.sky,
                "first": min(q["top"] for q in out), "last": max(q["foot"] for q in out)}

    def palm_spans(self, y):
        """(first ink pixel, restore pixel, cells) of every palm span on line y."""
        p = self.palms
        out = []
        for q in p["list"]:
            if not q["top"] <= y <= q["foot"]:
                continue
            cells = p["rows"][(y - q["top"]) // q["cell"]]
            for x0, cs in ((q["left"], cells), (q["right"], cells[::-1])):
                if True in cs:
                    out.append((x0 + cs.index(True) * q["cell"], x0 + PALM_WIDTH * q["cell"], q["cell"], x0, cs))
        return out

    def palm_check(self, frames=range(2)):
        """The background must stay one colour on each palm line from 2 pixels
        before the first ink cell (where it is sampled) to the restore pixel
        (16 cells from the palm's left)."""
        save, self.palms = self.palms, None
        try:
            for f in frames:
                rows = self.expected(f)
                for y in range(save["first"], save["last"] + 1):
                    self.palms = save
                    spans = self.palm_spans(y)
                    self.palms = None
                    rec = self.records[y]
                    writes = []
                    if rec[0] == "hill":
                        _, ha, s0, W, _, hb, _ = rec
                        writes = [ha - 2, ha, s0, s0 + 2 * W + 3, hb, hb + 2]
                    for a, b, *_ in spans:
                        if any(a - 2 <= x <= b for x in writes):
                            raise SceneError(f"scene.palms: on line {y} engine 1 writes inside a palm's span "
                                             f"(pixels {a - 2}-{b})")
                        if len(set(rows[y][a - 2:b + 1])) != 1:
                            raise SceneError(f"scene.palms: on line {y} (frame {f}) the background changes between "
                                             f"pixels {a - 2} and {b} (a palm needs one background colour across it)")
        finally:
            self.palms = save

    def palm_words(self):
        """Packet-RAM words for the palms (after the car's): the bitmap (a word
        a row, cell 0 in bit 15), 4 words a palm [-top, lines, ceil(2^15 / cell),
        bitmap address], then a word a palm for this line's rows."""
        if not self.palms:
            return []
        base = len(self.car_words())
        out = []
        for cells in self.palms["rows"]:
            v = 0
            for c in cells:
                v = v << 1 | int(c)
            out.append(v)
        for q in self.palms["list"]:
            out += [-q["top"] & 0xFFFF, len(self.palms["rows"]) * q["cell"], -(-32768 // q["cell"]), base]
        return out + [0] * len(self.palms["list"])

    def _hills(self, hills, colour):
        """Low hills on the lines above the horizon (engine 1): the ground
        colour from pixel 0 to a valley edge a, a 2-pixel rim, the sky (and
        the sun) to the right valley edge b, a rim, the ground to pixel 639.
        The edges follow straight lines between the knots [line, x] and are
        moved (even x, nearest first) so that no engine-1 write lands on a
        palm's span (2 pixels before its first black cell to its box's end)."""
        _keys(hills, {"left", "right", "rim"}, "scene.hills")
        def knots(name):
            k = hills.get(name)
            if not isinstance(k, list) or len(k) < 2 or any(not isinstance(q, list) or len(q) != 2 for q in k):
                raise SceneError(f"scene.hills.{name} must be a list of [line, x] knots")
            return sorted((int(a), float(b)) for a, b in k)
        L, R = knots("left"), knots("right")
        top = min(L[0][0], R[0][0])
        if not 1 <= top < self.horizon:
            raise SceneError("scene.hills must start above the horizon")
        # `set pins` sets R1 G1 B1 R0 and keeps G0 B0 of what was there: the
        # left rim keeps the ground's, the right rim the sky's
        rim = vga.line_byte(*colour(hills.get("rim", "#FF00FF")))
        def at(k, y, default):
            if y < k[0][0]:
                return default
            for (y0, x0), (y1, x1) in zip(k, k[1:]):
                if y0 <= y <= y1:
                    return x0 + (x1 - x0) * (y - y0) / max(1, y1 - y0)
            return k[-1][1]
        windows = {}
        if self.palms:
            for y in range(self.palms["first"], self.palms["last"] + 1):
                windows[y] = [(a - 2, b) for a, b, *_ in self.palm_spans(y)]
        def free(y, xs):
            return not any(lo <= x <= hi for x in xs for lo, hi in windows.get(y, []))
        lines = {}
        for y in range(top, self.horizon):
            rec = self.records[y]
            sun = rec if rec[0] == "sun" else None
            s0 = self.sun_left + 2 * sun[1] if sun else None
            e0 = s0 + 2 * sun[2] + 3 if sun else None
            ta = min(max(at(L, y, 0), HILL_A_MIN), HILL_B_MAX)
            tb = min(max(at(R, y, 640), HILL_A_MIN), HILL_B_MAX)
            best = None
            for a in sorted(range(HILL_A_MIN, HILL_B_MAX + 1, 2), key=lambda v: (abs(v - ta), v)):
                if sun and s0 - a < 4:
                    continue
                xs = [a - 2, a] + ([] if sun else [a + 4, a + 7])
                if free(y, xs):
                    best = a
                    break
            if best is None:
                raise SceneError(f"scene.hills: no left edge fits line {y}")
            a = best
            s1, e1 = (s0, e0) if sun else (a + 4, a + 7)
            best = None
            for b in sorted(range(HILL_A_MIN, HILL_B_MAX + 1, 2), key=lambda v: (abs(v - tb), -v)):
                if b - e1 - 3 < 0 or (b - e1 - 3) // 2 > 255:
                    continue
                if free(y, [b, b + 2]):
                    best = b
                    break
            if best is None:
                raise SceneError(f"scene.hills: no right edge fits line {y}")
            b = best
            if (s1 - a - 4) // 2 > 255 or (a - 6) // 2 > 255:
                raise SceneError(f"scene.hills: line {y} is too wide for the delays")
            colour_byte = sun[3] if sun else self.sky
            lines[y] = (a, s1, (e1 - s1 - 3) // 2, colour_byte, b, bool(sun))
            self.records[y] = ("hill", a, s1, (e1 - s1 - 3) // 2, colour_byte, b, bool(sun))
        return {"lines": lines, "rim": rim, "top": top,
                "rim_left": (rim & 0x1F) | (self.ground & 0xE0), "rim_right": (rim & 0x1F) | (self.sky & 0xE0)}

    def _title(self, title, colour):
        """A title (engine 2, with the car's cell loop, before the palms): rows
        of 44 cells of 4 pixels from pixel 232, 4 lines a row, one colour a
        row. The loop draws cells 21 and 22 (pixels 316-323) as one cell, so
        they must match."""
        _keys(title, {"rows", "colours", "top", "x"}, "scene.title")
        if not self.palms:
            raise SceneError("scene.title needs scene.palms (engine 2's generated program)")
        rows, cols = title.get("rows"), title.get("colours")
        if not isinstance(rows, list) or not 1 <= len(rows) <= 16:
            raise SceneError("scene.title.rows must be 1 to 16 strings")
        if not isinstance(cols, list) or len(cols) != len(rows):
            raise SceneError("scene.title.colours must give one colour a row")
        out = []
        for i, r in enumerate(rows):
            if not isinstance(r, str) or len(r) != 2 * CAR_HALF or set(r) - set(".#"):
                raise SceneError(f"scene.title.rows[{i}] must be {2 * CAR_HALF} characters of '.', '#'")
            if r[CAR_HALF - 1] != r[CAR_HALF]:
                raise SceneError(f"scene.title.rows[{i}]: cells {CAR_HALF - 1} and {CAR_HALF} (pixels 316-323) "
                                 f"are drawn as one cell: they must match")
            out.append((vga.line_byte(*colour(cols[i])), [c == "#" for c in r]))
        top = int(title.get("top", 40))
        bottom = top + CAR_ROW_LINES * len(rows) - 1
        x = int(title.get("x", CAR_LEFT))       # cell 0's left pixel
        if x % 2 or not 2 <= x <= 640 - 4 * (2 * CAR_HALF + 1):
            raise SceneError(f"scene.title.x must be even, 2 to {640 - 4 * (2 * CAR_HALF + 1)}")
        if top < 1 or bottom > self.palms["first"] - 2:
            raise SceneError(f"scene.title: lines {top}-{bottom} must start at line 1 or below and end 2 lines "
                             f"above the first palm line ({self.palms['first']})")
        for y in range(top, bottom + 1):
            if self.records[y][0] != "sky":
                raise SceneError(f"scene.title: line {y} is not plain sky")
        return {"rows": out, "top": top, "bottom": bottom, "x": x}

    def title_words(self):
        """6 words a title row, bottom row first: [ink, L1, L2, 0, R1, R2] as vga_car's rows."""
        if not self.title:
            return []
        def bits(cells):
            v = 0
            for c in cells:
                v = v << 1 | int(c)
            return v << (16 - len(cells))
        out = []
        for ink, cells in reversed(self.title["rows"]):
            out += [ink, bits(cells[:11]), bits(cells[11:22]), 0, bits(cells[23:34]), bits(cells[34:44] + [False])]
        return out

    def engine2_source(self):
        car = open(os.path.join(os.path.dirname(__file__), "..", "programs", "vga_car.pasm")).read()
        if not self.palms:
            return car
        return palm_source(car, self.palms, len(self.car_words()), self.title,
                           len(self.car_words()) + len(self.palm_words()))

    # ----- to the chip -----

    def source(self):
        """vga_scene, with its kerb lines (;K+) or the plain road's (;K-),
        and one copy of the ground code per kerb width, each in its own page."""
        src = open(os.path.join(os.path.dirname(__file__), "..", "programs", "vga_scene.pasm")).read()
        drop = ";K-" if self.kerb else ";K+"
        hdrop = ";H-" if self.hills else ";H+"
        lines = [line for line in src.split("\n") if drop not in line and hdrop not in line]
        g = lines.index("ground:")
        head, body = lines[:g], lines[g:]
        widths = self.kerb["widths"] if self.kerb else [0]
        table = []
        for k in range(len(widths)):
            if k:
                table += [f"    jmp x--, gk{k}", f"gk{k}:"]
            table.append(f"    ljmp !x, ground_{k}")
        gi = next(i for i, line in enumerate(head) if line.startswith("GROUNDS"))
        head[gi:gi + 1] = table
        labels = [line.split(":")[0] for line in body if re.match(r"^[a-z0-9_]+:", line)]
        out = head
        extra = [blk.replace("RIM", str(self.hills["rim"] & 0x1F)).split("\n") for blk in HILL_BLOCKS] \
            if self.hills else []
        for k, kw in enumerate(widths):
            text = "\n".join(body)
            for lab in labels:
                text = re.sub(rf"\b{lab}\b", f"{lab}_{k}", text)
            if kw:
                kdl, kdr = 2 * kw - 2, 2 * kw - 4      # clocks of the kerb's set and its join
                el, er = max(0, kdl - 30), max(0, kdr - 30)
                kdl, kdr = kdl - el, kdr - er
                text = (text.replace("[KDL]", f"[{kdl}]").replace("[KDL1]", f"[{kdl + 1}]")
                        .replace("[KDR]", f"[{kdr}]").replace("[KDR1]", f"[{kdr + 1}]"))
                # wider than the delays reach: a nop after the join (its 1 clock counted)
                if el:
                    text = text.replace(f"kl_{k}:", f"kl_{k}:\n    nop [{el - 1}]")
                if er:
                    text = text.replace(f"kr_{k}:", f"kr_{k}:\n    nop [{er - 1}]")
                text = text.replace("KERBA ", self.kerb["a"][1] + " ").replace("KERBB ", self.kerb["b"][1] + " ")
            out = self._fill(out, extra) + text.split("\n")
        out = self._fill(out, extra)
        if extra:
            raise SceneError("vga_scene: no room for the hill code")
        return "\n".join(out) + "\n"

    @staticmethod
    def _fill(out, extra):
        """Pad `out` to a page boundary, putting blocks of `extra` (each ends
        in a jump) into the padding first."""
        room = -_words(out) % 64
        for blk in sorted(extra, key=lambda b: -_words(b)):
            if _words(blk) <= room:
                out = out + blk
                room -= _words(blk)
                extra.remove(blk)
        return out + ["    nop"] * room

    def program(self):
        return vga.scene_program(self.source(), self.sun_left, self.grid_lo, self.dash)

    def stream(self):
        words = []
        for y, rec in enumerate(self.records):
            if rec[0] == "sky":
                if y and self.records[y - 1][0] == "sky":
                    words[-1] += 1          # one more line in this sky run
                else:
                    words.append(0)
            elif rec[0] == "sun":
                _, L, W, c = rec
                words += [1 << 14 | L << 8 | c, W << 8]
            elif rec[0] == "hill":
                _, a, s0, W, c, b, _ = rec
                e0 = s0 + 2 * W + 3
                # [000 1 | A 8 | 4 unused] [B 8 | colour 8] [W 8 | D 8]
                words += [1 << 12 | ((a - 6) // 2) << 4, ((s0 - a - 4) // 2) << 8 | c, W << 8 | (b - e0 - 3) // 2]
            else:
                _, depth, L, W = rec
                # fold in TIME at this line, so depth + TIME = depth + (frame's part)
                d = (depth - T0 - LINE_TIME * y) % self.period
                k = 0
                if self.kerb:
                    kw = self.kerb_w[y]
                    k = self.kerb["widths"].index(kw)
                    L -= kw // 2 + 1                        # the left kerb's start
                words += [1 << 15 | k << 12 | d, L << 8 | W]
        n = vga.RAM_WORDS - len(words) - 2      # the ring drops the rest (the car's words too)
        e2 = len(self.car_words()) + len(self.palm_words()) + len(self.title_words())
        if n - e2 < 1:
            raise SceneError(f"the scene needs {len(words) + e2 + 3} packet-RAM words, "
                             f"more than {vga.RAM_WORDS}")
        return words + [1 << 13, n - 1]

    def ram(self):
        """The packet RAM: engine 2's words from 0 (car, palms), then the scene's stream."""
        return self.car_words() + self.palm_words() + self.title_words() + self.stream()

    async def setup(self, b, sync_prog):
        car = self.car_words()
        await vga.setup_scene(b, sync_prog, self.program(), self.ram(), self.sky, self.ground, self.grid,
                              start=len(car) + len(self.palm_words()) + len(self.title_words()), car=self.car_program() if car else None,
                              loopback=bool(self.palms))

    def expected(self, frame):
        """Engine frame `frame` (0 = the frame the engines start in)."""
        sky, ground, grid = self.sky & 0x77, self.ground & 0x77, self.grid & 0x77
        t = FRAME_TIME * frame
        rows = []
        for y, rec in enumerate(self.records):
            if rec[0] == "sky":
                rows.append([sky] * vga.H_VISIBLE)
            elif rec[0] == "hill":
                _, a, s0, W, c, b, _ = rec
                ground_ = self.ground & 0x77
                rl, rr = self.hills["rim_left"] & 0x77, self.hills["rim_right"] & 0x77
                row = [ground_] * vga.H_VISIBLE
                row[a - 2:a] = [rl, rl]
                row[a:b] = [sky] * (b - a)
                row[s0:s0 + 2 * W + 3] = [c & 0x77] * (2 * W + 3)
                row[b:b + 2] = [rr, rr]
                rows.append(row)
            elif rec[0] == "sun":
                _, L, W, c = rec
                x0 = self.sun_left + 2 * L
                row = [sky] * vga.H_VISIBLE
                row[x0:x0 + 2 * W + 3] = [c & 0x77] * (2 * W + 3)
                rows.append(row)
            else:
                _, depth, L, W = rec
                d = (depth + t) % self.period
                side = grid if d < self.period // 16 else ground
                dash = sky if d >= self.period // 2 else (self.dash | self.sky & 0xE0) & 0x77
                x0 = 4 + 2 * L
                half = 2 * W + 5
                row = [side] * vga.H_VISIBLE
                row[x0:x0 + 2] = [grid, grid]
                row[x0 + 2:x0 + 2 + half] = [sky] * half
                row[x0 + 2 + half:x0 + 4 + half] = [dash, dash]
                row[x0 + 4 + half:x0 + 4 + 2 * half] = [sky] * half
                row[x0 + 4 + 2 * half:x0 + 6 + 2 * half] = [grid, grid]
                if self.kerb:
                    kw = self.kerb_w[y]
                    kc = (self.kerb["a"] if d < self.period // 2 else self.kerb["b"])[0] & 0x77
                    row[x0 - kw:x0] = [kc] * kw
                    row[x0 + 6 + 2 * half:x0 + 6 + 2 * half + kw] = [kc] * kw
                rows.append(row[:vga.H_VISIBLE])
        if self.title:
            for y in range(self.title["top"], self.title["bottom"] + 1):
                ink, cells = self.title["rows"][(y - self.title["top"]) // CAR_ROW_LINES]
                for j, c in enumerate(cells):
                    if c:
                        x0 = self.title["x"] + CAR_CELL * j
                        rows[y][x0:x0 + CAR_CELL] = [ink & 0x77] * CAR_CELL
        if self.palms:
            ink = self.palms["ink"] & 0x77
            for y in range(self.palms["first"], self.palms["last"] + 1):
                for _, _, cell, x0, cs in self.palm_spans(y):
                    for j, c in enumerate(cs):
                        if c:
                            rows[y][x0 + cell * j:x0 + cell * (j + 1)] = [ink] * cell
        if self.car:
            k = self.car
            for y in range(k["top"], k["bottom"] + 1):
                lit, cells = k["rows"][(y - k["top"]) // CAR_ROW_LINES]
                ink = (k["light"] if lit else vga.BLANK) & 0x77
                for j, c in enumerate(cells):
                    if c:
                        for x in range(CAR_LEFT + CAR_CELL * j, CAR_LEFT + CAR_CELL * (j + 1)):
                            rows[y][x] = rows[y][639 - x] = ink
        return rows

    def budget(self):
        used = len(self.stream())         # the records, with the 2 for the frame's end
        car = len(self.car_words()) + len(self.palm_words()) + len(self.title_words())
        prog = self.program()
        out = [f"packet RAM: {used + car} / {vga.RAM_WORDS} words: the scene's line records {used} "
               f"(1 a run of sky lines, sun and ground 2 a line, 2 for the frame's end)"
               + (f", the car {len(self.car_words())} (6 a row of 4 lines, 12 more)" if car else "")
            + (f", the palms {len(self.palm_words())} (the bitmap a word a row, 5 a palm)" if self.palms else "")
            + (f", the title {len(self.title_words())} (6 a row)" if self.title else "")]
        if self.car:
            out.append(f"engine 2: {len(self.car_program().code)} / 512 instruction words, the car: "
                       f"{len(self.car['rows'])} rows of 2 x {CAR_HALF} cells of {CAR_CELL} pixels, "
                       f"lines {self.car['top']}-{self.car['bottom']}, inside the road"
                       + (f"; {len(self.palms['list'])} palm(s) a side (cells "
                          + ", ".join(f"{q['cell']} px at pixels {q['left']}-{q['left'] + PALM_WIDTH * q['cell'] - 1}, "
                                      f"lines {q['top']}-{q['foot']}" for q in self.palms["list"])
                          + "; mirrored; pins read back: loopback on)" if self.palms else ""))
        return out + [
                f"engine 0: 64 / 512 instruction words, sync (its line colours are overwritten by engine 1)",
                f"engine 1: {len(prog)} / 512 instruction words, scene: 2 clocks a pixel, colour changes at "
                f"2-pixel steps; sun and road edges cost no pixel time",
                *([f"kerbs: outside each road edge, A/B with the centre line's phase, widths "
                   f"{self.kerb['widths']} px growing with the road (a copy of the ground code each; "
                   f"no RAM)"] if self.kerb else []),
                f"grid: a line every {self.period} depth units, moving {FRAME_TIME % self.period} a frame "
                f"(chip only), colours: all 64"]


# ----- engine 2 with palms: generated from vga_car.pasm + a palm phase -----

E2_WORDS = 512      # engine 2's program memory
PALM_WAKE = 62      # the clock after `wait LINE2` + 62 + 2p is the clock a write shows at pixel p


def _const(v):
    """Instructions that put v (0-65535) in X; ISR is scratch."""
    if v < 32:
        return [f"set x, {v}"]
    parts = []
    while v:
        parts.append(v & 15)
        v >>= 4
    parts.reverse()
    out = [f"set x, {parts[0]}"]
    for d in parts[1:]:
        out += ["mov isr, x", "in null, 4"]
        out += [f"set x, {d}", "mov x, x + isr"] if d else ["mov x, isr"]
    return out


class _Delay:
    n = 0

    @classmethod
    def make(cls, clocks):
        """Instructions taking exactly `clocks` clocks (uses X)."""
        out = []
        while clocks >= 18:
            k = min(31, (clocks - 1) // 16 - 1)
            cls.n += 1
            out += [f"set x, {k}", f"pd{cls.n}: jmp x--, pd{cls.n} [15]"]
            clocks -= 1 + 16 * (k + 1)
        while clocks > 0:
            d = min(clocks, 32)
            out.append(f"nop [{d - 1}]" if d > 1 else "nop")
            clocks -= d
        return out


def _palm_loop(tag, C, out_label):
    """One palm row: 16 cells of C clocks from `<tag>pre` (t0 of cell 0).
    Writes at t3 of a cell; the background is sampled at t0 of each cell
    until the first ink (loopback: 2 pixels before it). Every way out
    reaches `ljmp out_label` at t4 of cell 16 (the label runs at t6)."""
    d = C - 4
    return [
        f"{tag}pre: mov crc, pins",
        f"    out x, 1",
        f"    jmp !x, {tag}pz",
        f"    mov pins, isr",
        f"    jmp y--, {tag}in [{d}]",
        f"    jmp {tag}res",
        f"{tag}pz: jmp y--, {tag}pre [{d}]",
        f"    jmp {tag}none",
        f"{tag}in: out x, 1",
        f"    jmp !x, {tag}iz",
        f"    mov pins, isr",
        f"    jmp y--, {tag}in [{d}]",
        f"    jmp {tag}res",
        f"{tag}iz: mov pins, crc",
        f"    jmp y--, {tag}in [{d}]",
        f"    jmp {tag}res",
        f"{tag}none: nop [1]",
        f"    nop",
        f"    ljmp {out_label}",
        f"{tag}res: nop",
        f"    mov pins, crc",                 # the restore pixel: left + 16 cells
        f"    ljmp {out_label}",
    ]


SLOTS = ("mac.acc0", "mac.acc1", "mac.rdq")


def palm_source(car_src, p, base, title=None, tbase=0):
    """vga_car with a palm phase in front: frame -> palm lines first..last
    (every palm on every line, left to right; out of its rows a palm has no
    ink) -> the car's own frame code (from `carfr`)."""
    old = ("frame:\n    wait 1 flag FRAME\n    clr flag, LINE2             ; stale from the last lines of the frame\n")
    if old not in car_src:
        raise SceneError("vga_car.pasm: frame entry not found")
    car = car_src.replace(old, "frame:\n    ljmp palms\ncarfr:\n")
    if title:
        # the car loop's way out: back to the title while flag 7 is set
        if car.count("    jmp setup\n") != 2:
            raise SceneError("vga_car.pasm: the loop's exits not found")
        car = car.replace("    jmp setup\n", "    jmp cexit\n").replace(
            "frame:\n", "cexit: skip flag 7\n    jmp setup\n    ljmp tnext\nframe:\n")
    from .asm import assemble
    n = len(assemble(car + "\npalms:\ntnext:\n    nop\n").code) - 1
    if n > 128:
        raise SceneError("vga_car is longer than 2 pages")
    code = car.splitlines() + ["    nop"] * (128 - n)
    nrows = len(p["rows"])
    params = base + nrows
    scratch = params + 4 * len(p["list"])

    blocks = []

    def block(lines):
        """A block that must not cross a page; every block ends in a jump, so
        blocks can go in any order (packed into pages below)."""
        if _words(lines) > 64:
            raise SceneError("engine 2: a palm block is longer than a page")
        blocks.append(lines)

    # frame start: the MAC's RES = ACC >> 15, H = the first palm line, skip to it
    if title:
        n = CAR_ROW_LINES * len(title["rows"])
        # frame start: flag 7 (the car loop returns here), RES = ACC >> 2, H = lines left - 1
        block(["palms:", "    wait 1 flag FRAME", "    clr flag, LINE2", "    set flag, 7", "    set x, 2",
               "    mput mac.cfg, x"] + _const(n - 1) + ["    mov crc, x", "    mov crc, crc swap"]
              + _const(title["top"] - 1) + ["tskp: wait 1 flag LINE2", "    jmp x--, tskp", "    ljmp tset"])
        # each title line: the record of row H / 4 (stored bottom row first), then vga_car's own start
        block(["tset: mov crc, crc swap", "    mov x, crc", "    mov crc, crc swap",
               "    mput mac.mula, x", "    set x, 1", "    mput mac.mul, x", "    mget x, mac.res",
               "    mput mac.mula, x", "    set x, 6", "    mput mac.mul, x"] + _const(tbase)
              + ["    mput mac.mula, x", "    set x, 1", "    mput mac.macc, x", "    mget x, mac.acc0",
                 "    mput mac.pa, x", "    set x, 0", "    mput mac.bias, x", "    mget isr, mac.acc0",
                 "    mget osr, mac.acc1", "    mput mac.bias, x", "    mget x, mac.acc0", "    mov crc, x",
                 "    set x, 0", "    mput mac.bias, x",
                 "    wait 1 flag LINE2"] + _Delay.make(520 + 2 * (title["x"] - CAR_LEFT)) + [   # as vga_car's start
                 "    ljmp ic1"])
        block(["tnext: mov crc, crc swap", "    mov x, crc", "    jmp x--, tmore",
                 "    clr flag, 7", "    set x, 15", "    mput mac.cfg, x"] + _const(p["first"])
              + ["    mov crc, x", "    mov crc, crc swap"]
              + _const(p["first"] - title["bottom"] - 2) + ["pskp: wait 1 flag LINE2", "    jmp x--, pskp",
                                                             "    ljmp prow",
                 "tmore: mov crc, x", "    mov crc, crc swap", "    ljmp tset"])
    else:
        block(["palms:", "    wait 1 flag FRAME", "    clr flag, LINE2", "    set x, 15", "    mput mac.cfg, x"]
              + _const(p["first"]) + ["    mov crc, x", "    mov crc, crc swap"]
              + _const(p["first"] - 1) + ["pskp: wait 1 flag LINE2", "    jmp x--, pskp", "    ljmp prow"])
    # segments, left to right: left palms by x, then their mirrors
    segs = [(q, "l", q["left"]) for q in p["order"]] + [(q, "r", q["right"]) for q in reversed(p["order"])]
    prev_end = None
    for k, (q, side, x0) in enumerate(segs):
        C = 2 * q["cell"]
        tag = f"s{k}"
        nxt = f"s{k + 1}" if k + 1 < len(segs) else "pnext"
        head = []
        if k == 0:
            head = ["s0: wait 1 flag LINE2"]
            # wake + D + 3 = t0, write at t0 + 3 = wake + PALM_WAKE + 2 x0
            D = PALM_WAKE + 2 * x0 - 6
        else:
            head = [f"s{k}:"]
            # the label runs at t6 of the last segment's cell 16
            D = 2 * (x0 - prev_x) - 16 * prev_C - 6 - 3
            if D < 0:
                raise SceneError("scene.palms: two palms are too close")
        head += _Delay.make(D) + [f"    mget x, {SLOTS[q['slot']]}",
                                  "    mov osr, x" if side == "l" else "    mov osr, ::x", "    set y, 15"]
        block(head + _palm_loop(tag, C, nxt))
        prev_x, prev_C = x0, C
    # the next line: H = y + 1; past the last palm line, on to the car
    block(["pnext: mov crc, crc swap", "    mov x, crc", "    set y, 1", "    mov x, x + y",
           "    mov crc, x", "    mov crc, crc swap", "    mov y, x"] + _const(p["last"] + 1)
          + ["    skip x!=y", "    jmp pdn", "    ljmp prow", "pdn: ljmp pdone"])
    block(["pdone:"] + _const(p["road"]) + ["    mov y, x", "    ljmp carfr"])   # vga_car keeps the road colour in Y
    # each palm's row for line H: W = bitmap[(H - top) / cell], or 0 off its rows
    rows = ["prow:"] + _const(scratch) + ["    mput mac.pw, x"] + _const(params) + ["    mput mac.pa, x"]
    rows += [f"    set x, {len(p['list']) - 1}", "    mov crc, x",   # V = palms left
             "ploop: set x, 0",
             "    mput mac.bias, x",                 # [-top, lines]
             "    mget isr, mac.acc0",
             "    mget y, mac.acc1",
             "    mov crc, crc swap",
             "    mov x, crc",
             "    mov crc, crc swap",
             "    mov x, x + isr",                   # d = H - top
             "    mput mac.mula, x",
             "    mov osr, x",
             "    set x, 0",
             "    mput mac.bias, x",                 # [2^15 / cell, -]
             "    mget x, mac.acc0",
             "    mput mac.mul, x",                  # RES = d / cell
             "    mov x, osr",
             "    skip x<y",
             "    jmp pzero",
             "    mget x, mac.res",
             "    mov y, x"] + _const(base) + [
             "    mov x, x + y",
             "    mput mac.rd, x",
             "    mget x, mac.rdq",
             "    jmp pwr",
             "pzero: set x, 0",
             "pwr: mput mac.wr, x",
             "    mov x, crc",
             "    jmp x--, pnx",
             "    jmp pfin",
             "pnx: mov crc, x",
             "    jmp ploop",
             "pfin:"]
    blk = []
    tail = _const(scratch) + ["    mput mac.pa, x", "    set x, 0", "    mput mac.bias, x"]
    if len(p["list"]) > 2:
        tail += _const(scratch + 2) + ["    mput mac.rd, x"]
    tail += _const(p["ink"]) + ["    mov isr, x", "    mget x, mac.acc0", "    ljmp s0"]   # (waits for the MAC)
    # split the row code into page-sized blocks joined by ljmp
    pieces = [rows] + blk + [tail]
    cur, k = [], 0
    for piece in pieces:
        if _words(cur) + _words(piece) + 2 > 64:
            k += 1
            block(cur + [f"    ljmp prow{k}"])
            cur = [f"prow{k}:"]
        cur += piece
    block(cur)
    pages = []                  # first fit, largest blocks first
    for b in sorted(blocks, key=lambda b: -_words(b)):
        for pg in pages:
            if _words(pg) + _words(b) <= 64:
                pg.extend(b)
                break
        else:
            pages.append(list(b))
    for pg in pages:
        code.extend(pg + ["    nop"] * (64 - _words(pg)))
    while code[-1] == "    nop":
        code.pop()
    if _words(code) > E2_WORDS:
        raise SceneError(f"engine 2 program: {_words(code)} words, more than 512")
    return "\n".join(code) + "\n"
