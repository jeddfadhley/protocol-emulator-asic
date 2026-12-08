"""UART glitch position × width, measured with replay/uart_rx and displayed by VGA."""

from . import vga
from .host import ctrl
from .model import A_CTRL
from .more import program
from .more.xray import PemuLink, Stim, Wave, uart_wave

BAUD = 115200
BIT_CLOCKS = 50_000_000 / BAUD
POSITIONS = range(0, 88, 3)  # percent into data bit 3 of an 0xFF frame
WIDTHS = range(4, 45, 4)     # percent of one nominal bit


def stimulus(byte, position=0, width=0):
    wave = Wave(1)
    start = round(2 * BIT_CLOCKS)
    uart_wave(wave, start, byte, BIT_CLOCKS)
    if width:
        glitch = start + (4 + position / 100) * BIT_CLOCKS
        wave.invert(glitch, glitch + width / 100 * BIT_CLOCKS)
    return Stim(1, wave.edges())


async def measure_and_display(bench, log, *, simulated):
    link = PemuLink(bench)
    # The model echoes in hardware. Allow 5 ms extra for MicroPython on the board.
    tail = round(22 * BIT_CLOCKS) + (0 if simulated else 250_000)
    rx_div = round(BIT_CLOCKS / 8) - 1

    async def echoes(byte, position=0, width=0):
        response = await link.shot(stimulus(byte, position, width), "uart",
                                   rx_div=rx_div, tail=tail, resp_cap=8)
        return response.bytes == [byte] and not response.framing

    async def check_echo():
        if not await echoes(0xA5):
            raise RuntimeError("clean 0xA5 echo failed at 115200 8N1. Check XIAO main.py, "
                               "JB1 to D7, D6 to JC1 and common ground.")

    await check_echo()
    log("Clean echo OK. Sweeping glitch start (left to right) and width (top to bottom).")
    img = vga.draw_text(vga.blank(), "X-RAY", top=1)
    passed = 0
    for iy, width in enumerate(WIDTHS):
        row = [await echoes(0xFF, position, width) for position in POSITIONS]
        passed += sum(row)
        # One physical shot per 2x2 picture cell.
        pixels = [bit for bit in row for _ in range(2)]
        for y in (9 + 2 * iy, 10 + 2 * iy):
            img[y][2:2 + len(pixels)] = pixels
        log(f"Glitch width {width:2}% of a bit: {sum(row)}/{len(row)} passed")
    await check_echo()

    # uart_rx DMA remains armed after the last shot. Stop DMA, empty FIFOs
    # and clear its framing flag (VGA reuses flag 0 as its line strobe).
    await bench.dma(0, 0, 0)
    await bench.dma(1, 0, 0)
    await bench.write(A_CTRL, ctrl(flush=3))
    await bench.flag_clr(3)
    await vga.setup(bench, vga.picture(img), program("vga_sync"), program("vga_pixels"))
    if await bench.read(A_CTRL) != ctrl(enable=3):
        raise RuntimeError("VGA engines did not start")
    total = len(WIDTHS) * len(POSITIONS)
    log(f"{passed}/{total} cells passed. Green = exact echo, dark blue = failed echo.")
    return img


async def capture(bench, img, path):
    """Decode a full monitor frame and save one RGB pixel per picture cell."""
    from PIL import Image

    mon = bench.monitor(vga.VgaMonitor())
    await bench.run(2 * vga.FRAME_CLOCKS)
    frames, problems = vga.decode(mon.samples)
    if problems:
        raise RuntimeError(f"VGA timing error: {problems[0]}")
    if len(frames) != 1 or frames[0] != vga.expected_frame(img):
        raise RuntimeError("decoded VGA frame differs from the measured picture")
    frame = frames[0]
    dx, dy = vga.H_VISIBLE // vga.WIDTH, vga.V_VISIBLE // vga.HEIGHT
    png = Image.new("RGB", (vga.WIDTH, vga.HEIGHT))
    png.putdata([vga.to_rgb(pixel) for row in frame[::dy] for pixel in row[::dx]])
    png.save(path, format="PNG")
