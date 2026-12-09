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

from . import vga

FRAME_TIME = vga.FRAME_CLOCKS          # TIME (1 tick a clock) moves on this much a frame
LINE_TIME = vga.LINE_CLOCKS
# TIME at vga_scene's `mov x, x + time` in line 0 of the frame the engines
# start in (measured on the model; checked by every frame comparison).
T0 = 304
ROAD_SUM = 154          # L + W puts the centre line on pixels 319-320
ROAD_MAX = 150          # W: the road is 4W + 16 pixels, edges included
SPEEDS = {"slow": 8, "medium": 7, "fast": 6}   # GRID_LO: the grid's period is 2^(GRID_LO + 4)
SCENE_KEYS = {"horizon", "sky", "ground", "sun", "road", "grid", "silhouettes", "car"}
CAR_CELL = 4            # vga_car: 4-pixel cells (8 clocks)
CAR_HALF = 22           # cells in each half
CAR_LEFT = 320 - CAR_HALF * CAR_CELL    # pixel 232
CAR_ROW_LINES = 4       # each row is drawn on 4 lines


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
        _keys(road, {"width", "vanish", "dash"}, "scene.road")
        road_w = int(road.get("width", 360))         # at the bottom line, edges included
        vanish = int(road.get("vanish", 320))
        if vanish % 2 or not 160 <= vanish <= 480:
            raise SceneError("scene.road.vanish must be an even x from 160 to 480")
        self.dash = self._dash(road.get("dash"), colour)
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
            self.records.append(("ground", depth, L, w))
        self.car = self._car(data.get("car"), colour, vanish) if data.get("car") is not None else None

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
        words = [self.car["top"] - 1, 0, 0, 0, 0, 0]
        for lit, cells in self.car["rows"]:
            ink = self.car["light"] if lit else vga.BLANK
            words += [ink, bits(cells[:11]), bits(cells[11:]), 0,
                      bits(cells[20:9:-1]), bits(cells[9::-1] + [False])]
        return words + [0] * 6

    def car_program(self):
        from .asm import assemble
        return assemble(open(os.path.join(os.path.dirname(__file__), "..", "programs", "vga_car.pasm")).read())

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

    # ----- to the chip -----

    def source(self):
        return open(os.path.join(os.path.dirname(__file__), "..", "programs", "vga_scene.pasm")).read()

    def program(self):
        return vga.scene_program(self.source(), self.sun_left, self.grid_lo, self.dash)

    def stream(self):
        words = []
        for y, rec in enumerate(self.records):
            if rec[0] == "sky":
                words.append(0)
            elif rec[0] == "sun":
                _, L, W, c = rec
                words += [1 << 14 | L << 8 | c, W << 8]
            else:
                _, depth, L, W = rec
                # fold in TIME at this line, so depth + TIME = depth + (frame's part)
                d = (depth - T0 - LINE_TIME * y) % self.period
                words += [2 << 14 | d, L << 8 | W]
        n = vga.RAM_WORDS - len(words) - 2      # the ring drops the rest (the car's words too)
        if n - len(self.car_words()) < 1:
            raise SceneError(f"the scene needs {len(words) + len(self.car_words()) + 3} packet-RAM words, "
                             f"more than {vga.RAM_WORDS}")
        return words + [3 << 14, n - 1]

    def ram(self):
        """The packet RAM: vga_car's words from 0, then the scene's stream."""
        return self.car_words() + self.stream()

    async def setup(self, b, sync_prog):
        car = self.car_words()
        await vga.setup_scene(b, sync_prog, self.program(), self.ram(), self.sky, self.ground, self.grid,
                              start=len(car), car=self.car_program() if car else None)

    def expected(self, frame):
        """Engine frame `frame` (0 = the frame the engines start in)."""
        sky, ground, grid = self.sky & 0x77, self.ground & 0x77, self.grid & 0x77
        t = FRAME_TIME * frame
        rows = []
        for rec in self.records:
            if rec[0] == "sky":
                rows.append([sky] * vga.H_VISIBLE)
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
                rows.append(row[:vga.H_VISIBLE])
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
        used = sum(1 if r[0] == "sky" else 2 for r in self.records) + 2
        car = len(self.car_words())
        prog = self.program()
        out = [f"packet RAM: {used + car} / {vga.RAM_WORDS} words: the scene's line records {used} "
               f"(sky 1, sun and ground 2 a line, 2 for the frame's end)"
               + (f", the car {car} (6 a row of 4 lines, 12 more)" if car else "")]
        if self.car:
            out.append(f"engine 2: {len(self.car_program().code)} / 512 instruction words, the car: "
                       f"{len(self.car['rows'])} rows of 2 x {CAR_HALF} cells of {CAR_CELL} pixels, "
                       f"lines {self.car['top']}-{self.car['bottom']}, inside the road")
        return out + [
                f"engine 0: 64 / 512 instruction words, sync (its line colours are overwritten by engine 1)",
                f"engine 1: {len(prog)} / 512 instruction words, scene: 2 clocks a pixel, colour changes at "
                f"2-pixel steps; sun and road edges cost no pixel time",
                f"grid: a line every {self.period} depth units, moving {FRAME_TIME % self.period} a frame "
                f"(chip only), colours: all 64"]
