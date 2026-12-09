"""VGA output: 640x480 at 60 Hz from the engines.

The pins follow the TinyVGA PMOD, plugged into the bidirectional (uio)
header: uio[0] R1, [1] G1, [2] B1, [3] VSYNC, [4] R0, [5] G0, [6] B0,
[7] HSYNC. Engine 0 (`vga_sync`) makes the sync pulses and gives every line
its own background colour from a 480-line table in the packet RAM. On top,
either engine 1 (`vga_pixels`) draws a 64x32 one-bit picture by adding one
colour wire (the ink), or engines 1 and 2 (`vga_plasma`) draw a moving
64-colour pattern.

`picture()` turns a picture into its 128 words, `line_table()` turns 480
line colours into 240 words, `setup()`/`setup_plasma()` start a demo on any
bench, and `VgaMonitor` + `decode()` check the timing and recover the frames
the way a monitor would. `expected_frame()`/`expected_plasma()` say what a
frame must be. Designs (colours, picture, pattern) come from small JSON
files: see sw/pemu/video.py.
"""

from .host import EngineConfig, ctrl, ctrl2
from .model import A_CTRL, A_CTRL2, A_FLAG_CLR, A_FLAG_SET, A_PIN_CLR, A_PIN_OE

R1, G1, B1, VSYNC, R0, G0, B0, HSYNC = range(8)
WIDTH, HEIGHT = 64, 32          # the picture
CLOCKS_PER_PIXEL = 2            # 50 MHz clock, 25 MHz pixel clock
H_VISIBLE, H_FRONT, H_SYNC, H_BACK = 640, 16, 96, 48
V_VISIBLE, V_FRONT, V_SYNC, V_BACK = 480, 10, 2, 33
H_TOTAL = H_VISIBLE + H_FRONT + H_SYNC + H_BACK         # 800 pixels
V_TOTAL = V_VISIBLE + V_FRONT + V_SYNC + V_BACK         # 525 lines
LINE_CLOCKS = H_TOTAL * CLOCKS_PER_PIXEL                # 1600
FRAME_CLOCKS = LINE_CLOCKS * V_TOTAL                    # 840,000 (59.5 Hz)

# A 5x7 font, just the characters the demo pictures use.
FONT = {
    " ": [0, 0, 0, 0, 0, 0, 0],
    "0": [14, 17, 19, 21, 25, 17, 14], "1": [4, 12, 4, 4, 4, 4, 14],
    "2": [14, 17, 1, 2, 4, 8, 31], "3": [31, 2, 4, 2, 1, 17, 14],
    "4": [2, 6, 10, 18, 31, 2, 2], "5": [31, 16, 30, 1, 1, 17, 14],
    "6": [6, 8, 16, 30, 17, 17, 14], "7": [31, 1, 2, 4, 8, 8, 8],
    "8": [14, 17, 17, 14, 17, 17, 14], "9": [14, 17, 17, 15, 1, 2, 12],
    "A": [14, 17, 17, 31, 17, 17, 17], "B": [30, 17, 17, 30, 17, 17, 30],
    "C": [14, 17, 16, 16, 16, 17, 14], "D": [30, 17, 17, 17, 17, 17, 30],
    "E": [31, 16, 16, 30, 16, 16, 31], "F": [31, 16, 16, 30, 16, 16, 16],
    "G": [14, 17, 16, 23, 17, 17, 15], "H": [17, 17, 17, 31, 17, 17, 17],
    "I": [14, 4, 4, 4, 4, 4, 14], "K": [17, 18, 20, 24, 20, 18, 17],
    "L": [16, 16, 16, 16, 16, 16, 31], "M": [17, 27, 21, 21, 17, 17, 17],
    "N": [17, 17, 25, 21, 19, 17, 17], "O": [14, 17, 17, 17, 17, 17, 14],
    "P": [30, 17, 17, 30, 16, 16, 16], "R": [30, 17, 17, 30, 20, 18, 17],
    "S": [15, 16, 16, 14, 1, 1, 30], "T": [31, 4, 4, 4, 4, 4, 4],
    "U": [17, 17, 17, 17, 17, 17, 14], "V": [17, 17, 17, 17, 17, 10, 4],
    "W": [17, 17, 17, 21, 21, 21, 10], "X": [17, 17, 10, 4, 10, 17, 17], "Y": [17, 17, 10, 4, 4, 4, 4],
    "Z": [31, 1, 2, 4, 8, 16, 31], "!": [4, 4, 4, 4, 4, 0, 4],
    "-": [0, 0, 0, 31, 0, 0, 0], ".": [0, 0, 0, 0, 0, 12, 12],
}


# The emu in PEMU (the same bird is drawn in metal on the chip), 24 x 27.
EMU = [
    "................###.....",
    "...............#####....",
    "...............#.######.",
    "...............#####....",
    "...............####.....",
    "...............###......",
    "...............###......",
    "...............###......",
    "...............###......",
    "..............####......",
    "..............###.......",
    ".....######...###.......",
    "...###########.##.......",
    "..##.###.###.####.......",
    ".################.......",
    "###.###.###.####........",
    ".###############........",
    "..##.###.###.##.........",
    "...###########..........",
    "....#.#.###.#...........",
    "........#..#............",
    "........#...#...........",
    "........#...#...........",
    ".......#...#............",
    ".......#...#............",
    "......#...#.............",
    ".....###.###............",
]
EMU_LEFT, EMU_TOP = 3, 2


def blank():
    return [[0] * WIDTH for _ in range(HEIGHT)]


def draw_text(img, text, top, scale=1, x0=0, width=WIDTH):
    """Draw `text` centred in columns x0 .. x0 + width, its top at row `top`."""
    w = len(text) * 6 * scale - scale
    left = x0 + (width - w) // 2
    for i, ch in enumerate(text.upper()):
        for r, bits in enumerate(FONT[ch]):
            for c in range(5):
                if bits >> (4 - c) & 1:
                    for dy in range(scale):
                        for dx in range(scale):
                            y, x = top + r * scale + dy, left + (i * 6 + c) * scale + dx
                            if 0 <= y < HEIGHT and 0 <= x < WIDTH:
                                img[y][x] = 1
    return img


def border(img):
    for x in range(WIDTH):
        img[0][x] = img[HEIGHT - 1][x] = 1
    for y in range(HEIGHT):
        img[y][0] = img[y][WIDTH - 1] = 1
    return img


def demo_picture():
    return emu_picture(["CHRO", "NIUM"])


def emu_picture(lines):
    """The emu on the left and up to 3 lines of up to 5 letters beside it
    (the playground draws it the same way)."""
    img = border(blank())
    for r, row in enumerate(EMU):
        for c, ch in enumerate(row):
            if ch == "#":
                img[EMU_TOP + r][EMU_LEFT + c] = 1
    lines = [line.upper()[:5] for line in lines[:3]]
    for line in lines:
        bad = set(line) - set(FONT)
        if bad:
            raise ValueError(f"no picture for {''.join(sorted(bad))!r} in the VGA font")
    lines = [line for line in lines if line]
    x0 = EMU_LEFT + len(EMU[0]) + 1
    top = (HEIGHT - 9 * len(lines) + 2) // 2
    for i, line in enumerate(lines):
        draw_text(img, line, top + 9 * i, x0=x0, width=WIDTH - 1 - x0)
    return img


def text_picture(lines):
    """A bordered picture of up to 3 lines of text (10 characters each).
    A first line of up to 5 letters is drawn twice as big when it is alone
    or has one line under it (the playground draws pictures the same way)."""
    img = border(blank())
    lines = [line.upper()[:10] for line in lines[:3]]
    for line in lines:
        bad = set(line) - set(FONT)
        if bad:
            raise ValueError(f"no picture for {''.join(sorted(bad))!r} in the VGA font")
    lines = [line for line in lines if line]
    if len(lines) == 1 and len(lines[0]) <= 5:
        draw_text(img, lines[0], 9, scale=2)
    elif len(lines) == 2 and len(lines[0]) <= 5:
        draw_text(img, lines[0], 3, scale=2)
        draw_text(img, lines[1], 21)
    else:
        top = (HEIGHT - 9 * len(lines) + 2) // 2
        for i, line in enumerate(lines):
            draw_text(img, line, top + 9 * i)
    return img


def picture(img):
    """64x32 rows of 0/1 to the 128 packet-RAM words (4 per row, MSB left)."""
    words = []
    for row in img:
        for w in range(4):
            v = 0
            for b in row[16 * w:16 * w + 16]:
                v = v << 1 | (b & 1)
            words.append(v)
    return words


BLANK = 0x88                    # both syncs idle (high), every colour wire off
TABLE_ADDR = 128                # the line table follows the picture
TABLE_WORDS = V_VISIBLE // 2    # 240: two lines per word
RAM_WORDS = 1024                # engine 0's ring reads all of it each frame
INK_PINS = {"R1": R1, "G1": G1, "B1": B1}


def line_byte(r, g, b):
    """The 8 wires for a line colour (levels 0-3), with both syncs idle."""
    for v in (r, g, b):
        if not 0 <= v <= 3:
            raise ValueError(f"colour level {v} is not 0-3")
    return (r >> 1 | (g >> 1) << 1 | (b >> 1) << 2 | (r & 1) << 4 | (g & 1) << 5
            | (b & 1) << 6 | BLANK)


def line_table(lines):
    """480 line bytes to the 240 table words (the upper byte is the even line)."""
    if len(lines) != V_VISIBLE:
        raise ValueError(f"the line table needs {V_VISIBLE} lines, not {len(lines)}")
    return [lines[2 * i] << 8 | lines[2 * i + 1] for i in range(TABLE_WORDS)]


def ram_image(picture_words, lines):
    """The whole packet RAM: picture at 0, line table at TABLE_ADDR, zeros
    after it (engine 0's ring reads and drops them, and every word a DMA
    reads must be written first: docs/isa.md, clarification 21)."""
    ram = [0] * RAM_WORDS
    ram[:len(picture_words)] = picture_words
    ram[TABLE_ADDR:TABLE_ADDR + TABLE_WORDS] = line_table(lines)
    return ram


# The default background: a sunset, deep blue at the top through purple and
# magenta to orange at the bottom. Stops are (line, (r, g, b)) in levels 0-3;
# green stays below 2 so the picture's ink (G1) adds to every line.
SUNSET = [(0, (0, 0, 1)), (150, (1, 0, 2)), (270, (2, 0, 2)), (370, (3, 0, 1)), (479, (3, 1, 0))]
BAYER4 = (0, 2, 1, 3)           # ordered dither over 4 lines


def gradient(stops, dither="ordered"):
    """480 line colours (levels 0-3) from colour stops, linear in between.
    dither: "ordered" (a 4-line Bayer pattern, so the steps look smooth) or
    "none" (round to the nearest level)."""
    stops = sorted(stops)
    if not stops or stops[0][0] != 0 or stops[-1][0] != V_VISIBLE - 1:
        raise ValueError(f"the stops must start at line 0 and end at line {V_VISIBLE - 1}")
    out = []
    for y in range(V_VISIBLE):
        k = max(i for i, (line, _) in enumerate(stops) if line <= y)
        (y0, c0), (y1, c1) = stops[k], stops[min(k + 1, len(stops) - 1)]
        f = 0 if y1 == y0 else (y - y0) / (y1 - y0)
        t = (BAYER4[y % 4] + 0.5) / 4 if dither == "ordered" else 0.5
        out.append(tuple(min(3, int(a + (b - a) * f + t)) for a, b in zip(c0, c1)))
    return out


def sunset_lines():
    return [line_byte(*c) for c in gradient(SUNSET)]


def configs(ink=G1):
    sync = EngineConfig(clkdiv=15, out_base=0, out_count=8, set_base=VSYNC, set_count=5,
                        autopull=True, pull_thresh=16, crc_init=478, x=14, y=BLANK)
    pixels = EngineConfig(clkdiv=1, out_base=ink, set_base=ink, set_count=1, pull_thresh=15)
    return sync, pixels


async def start_sync(b, sync_prog, ram, table=TABLE_ADDR):
    """Pins, engine 0 and the RAM with its ring (from `table`); flags cleared."""
    # Stop every engine and channel and empty their FIFOs, so a demo started
    # after another one begins exactly as on a fresh chip.
    await b.write(A_CTRL, 0)
    await b.write(A_CTRL2, 0)
    for ch in range(3):
        await b.dma_wide(ch, 0, 0)
    await b.write(A_CTRL, ctrl(flush=3))
    await b.write(A_CTRL2, ctrl2(flush=4))
    await b.write(A_PIN_CLR, 0xFF)
    await b.write(A_PIN_OE, 0xFF)
    await b.setup(0, sync_prog, 0, configs()[0])
    await b.ram_write(0, ram)
    await b.dma_wide(0, table, 0x7FF)        # the ring: table first, all 1,024 words
    await b.write(A_FLAG_CLR, 0xFF)


async def setup(b, words, sync_prog, pixel_prog, lines=None, ink=G1):
    """Load both programs, the picture and the line table, then start (any bench).
    lines: 480 line bytes (default the sunset); ink: the pin the picture adds."""
    await start_sync(b, sync_prog, ram_image(words, lines or sunset_lines()))
    await b.setup(1, pixel_prog, 0, configs(ink)[1])
    await b.dma(1, 0, 255)          # engine 1, ring over the picture (words 0-127)
    await b.write(A_FLAG_SET, 1 << 1)   # load the first row at once
    await b.start(3)


PLASMA_HI, PLASMA_LO = R1, R0   # the two engines' 3 wires


def plasma_programs(source):
    """vga_plasma for engine 1 (starts on LINE) and engine 2 (on LINE2, one
    vga_sync tick = 16 clocks earlier, so 16 ticks more delay)."""
    from .asm import assemble
    two = source.replace(".define START 0", ".define START 2").replace(".define LEAD 0", ".define LEAD 16")
    return assemble(source), assemble(two)


def plasma_config(base, c, s):
    return EngineConfig(clkdiv=0, out_base=base, out_count=3, set_base=base, set_count=3,
                        x=c & 0xFFFF, y=s & 0xFFFF, crc_init=s & 0xFFFF)


async def setup_plasma(b, sync_prog, plasma_source, hi, lo, lines=None):
    """The moving pattern: engine 1 drives R1 G1 B1 with (C, S) = hi, engine 2
    R0 G0 B0 with lo. Engine 0 shows `lines` (default black) where neither
    draws. All three engines restart on the same clock, so every frame is
    reproducible from the start."""
    p1, p2 = plasma_programs(plasma_source)
    await start_sync(b, sync_prog, ram_image([], lines or [BLANK] * V_VISIBLE))
    await b.setup(1, p1, 0, plasma_config(PLASMA_HI, *hi))
    await b.setup(2, p2, 0, plasma_config(PLASMA_LO, *lo))
    # Engine 2 is enabled first, waiting for LINE2; then one CTRL write
    # restarts all three (CTRL[10] for engine 2) and enables engines 0 and 1.
    await b.write(A_CTRL2, ctrl2(enable=4))
    await b.write(A_CTRL, ctrl(enable=3, restart=7))


class VgaMonitor:
    """Records the 8 uio wires on every clock (what the VGA cable carries)."""

    def __init__(self):
        self.samples = bytearray()

    def step(self, wires):
        self.samples.append(wires & 0xFF)
        return 0


def hsync_falls(samples):
    hs = [s >> HSYNC & 1 for s in samples]
    return [i for i in range(1, len(hs)) if hs[i - 1] and not hs[i]]


def read_line(samples, line, problems):
    """The 640 colours of the line whose HSYNC falls at clock `line`, as a
    monitor samples them, counting from that edge. Also checks that each
    pixel holds its colour for both of its clocks and that nothing is lit in
    the blanking, where monitors measure black."""
    x0 = line + (H_SYNC + H_BACK) * CLOCKS_PER_PIXEL
    pixels = []
    for x in range(H_VISIBLE):
        a, b = samples[x0 + CLOCKS_PER_PIXEL * x], samples[x0 + CLOCKS_PER_PIXEL * x + 1]
        if (a ^ b) & 0x77:
            problems.append(f"pixel {x} of the line at clock {line} changes mid-pixel")
        pixels.append(b & 0x77)
    for t in list(range(line, x0)) + list(range(x0 + H_VISIBLE * CLOCKS_PER_PIXEL,
                                                 line + LINE_CLOCKS)):
        if samples[t] & 0x77:
            problems.append(f"colour during blanking at clock {t}")
            break
    return pixels


def check_timing(samples, falls, problems):
    for a, b in zip(falls, falls[1:]):
        if b - a != LINE_CLOCKS:
            problems.append(f"line at clock {a} is {b - a} clocks long")
    for a in falls:
        low = 0
        while a + low < len(samples) and not samples[a + low] >> HSYNC & 1:
            low += 1
        if a + low < len(samples) and low != H_SYNC * CLOCKS_PER_PIXEL:
            problems.append(f"hsync at clock {a} is {low} clocks long")


def decode(samples):
    """Check the sync timing and read back every complete frame, as a monitor
    would. Returns (frames, problems): each frame is 480 rows of 640 colours
    (bits 0-2 = the high R G B bits, bits 4-6 the low ones)."""
    problems = []
    falls = hsync_falls(samples)
    check_timing(samples, falls, problems)
    # Lines whose VSYNC is low at the HSYNC edge are sync lines.
    vs_line = [samples[a] >> VSYNC & 1 for a in falls]
    starts = [i for i in range(1, len(vs_line)) if vs_line[i - 1] and not vs_line[i]]
    for a, b in zip(starts, starts[1:]):
        if b - a != V_TOTAL:
            problems.append(f"frame at line {a} is {b - a} lines")
    frames = []
    for s in starts:
        if s + V_TOTAL > len(falls) - 1:
            break
        if vs_line[s:s + V_SYNC] != [0] * V_SYNC or vs_line[s + V_SYNC] != 1:
            problems.append(f"vsync at line {s} is not {V_SYNC} lines")
        first = s + V_SYNC + V_BACK
        frames.append([read_line(samples, line, problems)
                       for line in falls[first:first + V_VISIBLE]])
    return frames, problems


def first_lines(samples, n):
    """Visible lines 1 to n after a start (line 0 begins before the first
    HSYNC edge): (rows, problems), for checks shorter than a frame."""
    problems = []
    falls = hsync_falls(samples)
    check_timing(samples, falls[:n + 1], problems)
    for a in falls[:n]:
        if not samples[a] >> VSYNC & 1:
            problems.append(f"vsync during visible line at clock {a}")
    return [read_line(samples, a, problems) for a in falls[:n]], problems


def to_rgb(c):
    """A colour from the wires as 8-bit RGB (2 bits per channel)."""
    def ch(hi, lo):
        return 85 * (2 * (c >> hi & 1) + (c >> lo & 1))
    return ch(R1, R0), ch(G1, G0), ch(B1, B0)


def expected_frame(img, lines=None, ink=G1):
    """The 640x480 screen a picture over a line table should give."""
    lines = lines or sunset_lines()
    rows = []
    for y in range(V_VISIBLE):
        src = img[y // (V_VISIBLE // HEIGHT)]
        bg = lines[y] & 0x77
        rows.append([bg | (1 << ink if src[x // (H_VISIBLE // WIDTH)] else 0)
                     for x in range(H_VISIBLE)])
    return rows


def _plasma_bits(x):
    """X's top 3 bits as the wires show them: bit 15 on the first (R) pin."""
    return (x >> 15 & 1) | (x >> 14 & 1) << 1 | (x >> 13 & 1) << 2


def plasma_lines(c, s, frame):
    """One engine's 480 lines of frame `frame` (0 = the frame the engines
    start in): rows of 320 3-bit values."""
    per_frame = sum(s + c * n for n in range(V_VISIBLE))
    p = (per_frame * frame) & 0xFFFF
    rows = []
    for n in range(V_VISIBLE):
        y = (s + c * n) & 0xFFFF
        rows.append([_plasma_bits((p + i * y) & 0xFFFF) for i in range(H_VISIBLE // 2)])
        p = (p + y) & 0xFFFF
    return rows


def expected_plasma(hi, lo, frame):
    """The 640x480 screen of the pattern in frame `frame` after the start."""
    a, b = plasma_lines(*hi, frame), plasma_lines(*lo, frame)
    return [[ra[x // 2] | rb[x // 2] << 4 for x in range(H_VISIBLE)] for ra, rb in zip(a, b)]


# ----- the scene (vga_scene on engine 1) -----

SCENE_KINDS = {"sky": 0, "sun": 1, "ground": 2, "end": 3}


SUN_MIN = 12                    # the leftmost L = 0 sun edge vga_scene can place


def sun_base(left):
    """(BASE, LEFT_DELAY) that put the sun's L = 0 edge at pixel `left`
    (SUN_MIN or more); the edge for L is left + 2L."""
    if left < SUN_MIN:
        raise ValueError(f"the sun's left edge must be at pixel {SUN_MIN} or more")
    base = (left - 4) // 8 - 1
    return base, 2 * (left - 4 - 8 * (base + 1))


def scene_program(source, sun_left=SUN_MIN, grid_lo=8, dash=27):
    """vga_scene with the host's settings: where the sun's L = 0 edge is,
    and the 4 bits of depth + TIME that make a grid line."""
    from .asm import assemble
    base, delay = sun_base(sun_left)
    src = source.replace(".define LEFT_DELAY 0 ", f".define LEFT_DELAY {delay} ")
    src = src.replace(".define BASE 0 ", f".define BASE {base} ")
    src = src.replace(".define GRID_HI 4", f".define GRID_HI {12 - grid_lo}")
    src = src.replace(".define GRID_LO 8", f".define GRID_LO {grid_lo}")
    src = src.replace(".define GRID_REST 11 ", f".define GRID_REST {grid_lo + 3} ")
    src = src.replace(".define DASHV 27 ", f".define DASHV {dash} ")
    return assemble(src)


def scene_config(sky, ground, grid):
    return EngineConfig(clkdiv=0, out_base=0, out_count=8, set_base=0, set_count=5,
                        autopull=True, pull_thresh=16, x=ground, y=sky, crc_init=grid)


CAR_MAC = 0x7A          # MAC_CTRL


def car_config(road):
    return EngineConfig(clkdiv=0, out_base=0, out_count=8, autopull=False, pull_thresh=11, y=road)


async def setup_scene(b, sync_prog, scene_prog, ram, sky, ground, grid, start=0, car=None, loopback=False):
    """Engine 0 (sync) and engine 1 (the scene) both read the ring from word
    `start` (the scene's stream); engine 1 wins every pixel it writes. With
    `car`, engine 2 runs vga_car over it (its words are RAM 0 .. start-1)."""
    ram = (list(ram) + [0] * RAM_WORDS)[:RAM_WORDS]
    await start_sync(b, sync_prog, ram, table=start)
    await b.setup(1, scene_prog, 0, scene_config(sky, ground, grid))
    await b.dma_wide(1, start, 0x7FF)
    if car is not None:
        await b.setup(2, car, 0, car_config(sky))
        await b.write(CAR_MAC, 2 | 4)       # MAC owner engine 2, enabled
    await b.start(7 if car is not None else 3, loopback=loopback)
