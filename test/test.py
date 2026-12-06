# SPDX-License-Identifier: Apache-2.0
"""Top-level tests: the whole chip, driven through its SPI host interface.

Every protocol scenario from sw/pemu/scenarios.py runs here against real
firmware and device models; the same tests run on the gate-level netlist.
"""

import os
import random

import cocotb

from pemu.model import (A_FLAGS, A_ID, A_PIN_IN, A_PIN_OE, A_PIN_OUT, A_RAM_ADDR, A_RAM_DATA,
                        A_VERSION, CHIP_ID)
from pemu.scenarios import SCENARIOS
from rtl_bench import RtlBench


async def bench(dut):
    b = RtlBench(dut)
    await b.start_clock()
    return b


@cocotb.test()
async def test_reset_state(dut):
    """Outputs are quiet after reset; host pins read back the chip ID."""
    b = await bench(dut)
    assert int(dut.uio_oe.value) == 0
    assert int(dut.uio_out.value) == 0
    assert int(dut.uo_out.value) & 0x7F == 0
    assert await b.read(A_ID) == CHIP_ID


@cocotb.test()
async def test_power_up_quiet(dut):
    """v5: the SRAMs power up with arbitrary contents (docs/isa.md, v5
    clarification 21). Before the host writes anything, the disabled engines
    fetch those words every clock; that must change no register. Every
    readable register of both banks, read over SPI, equals the model's reset
    value (the bench fails on any X bit, so with PEMU_MEMINIT=x this shows
    no unwritten word leaks into a register). RAM_DATA is skipped: it reads
    the RAM, which is undefined. PIN_IN is read but not compared."""
    from pemu.model import Core
    b = await bench(dut)
    await b.run(300)
    model = Core()
    for bank in (0, 1):
        await b.write(0x78, bank)
        model.clock(we=True, addr=0x78, wdata=bank)
        for addr in range(0x40, 0x80):
            if addr == A_RAM_DATA:
                continue
            got = await b.read(addr)
            if addr != A_PIN_IN:  # the bench's idle-high pins, not modelled here
                assert got == model.read(addr), \
                    f"bank {bank} reg {addr:#x}: {got:#06x} != {model.read(addr):#06x}"
    assert int(dut.uio_oe.value) == 0 and int(dut.uio_out.value) == 0


@cocotb.test()
async def test_reset_strap(dut):
    """v4: ui_in[7] high during reset starts the dedicated outputs high (the
    idle level of UART, CAN TXD and chip selects); they stay high after
    reset is released, until something writes them."""
    b = RtlBench(dut)
    await b.start_clock(strap=1)
    assert int(dut.uo_out.value) & 0x7F == 0x7F
    assert int(dut.uio_oe.value) == 0
    await b.run(20)
    assert int(dut.uo_out.value) & 0x7F == 0x7F
    assert await b.read(A_PIN_OUT) == 0x7F00
    assert await b.read(A_VERSION) == 5
    await b.write(A_PIN_OUT, 0)
    assert int(dut.uo_out.value) & 0x7F == 0


@cocotb.test()
async def test_spi_registers(dut):
    """Register write/read, burst auto-increment, and a streaming port burst."""
    b = await bench(dut)
    await b.write(A_FLAGS, 0xA5)
    assert await b.read(A_FLAGS) == 0xA5
    rng = random.Random(7)
    words = [rng.randrange(1 << 16) for _ in range(64)]
    await b.write(A_RAM_ADDR, 0)
    await b.write_burst(A_RAM_DATA, words)        # packet RAM: the port stays put
    await b.write(A_RAM_ADDR, 0)
    assert await b.read_burst(A_RAM_DATA, 64) == words
    # A burst crosses from PIN_OUT into PIN_OE
    await b.write_burst(A_PIN_OUT, [0x1234, 0x00F0])
    assert await b.read_burst(A_PIN_OUT, 2) == [0x1234, 0x00F0]
    assert int(dut.uio_oe.value) == 0xF0
    assert int(dut.uio_out.value) == 0x34
    assert int(dut.uo_out.value) & 0x7F == 0x12


@cocotb.test()
async def test_fifo_port_burst(dut):
    """Bursts at a FIFO port stay on the port (no address increment)."""
    b = await bench(dut)
    # Engine 0, loopback-free: an IN/PUSH program is not needed; use the TX
    # FIFO -> OSR -> ISR path with a two-instruction program:
    #   pull ; mov isr, osr ; push   (wraps)
    from pemu import assemble, EngineConfig
    prog = assemble("pull\nmov isr, osr\npush")
    await b.setup(0, prog, 0, EngineConfig())
    await b.write_burst(0x4F, [0x1111, 0x2222, 0x3333])
    await b.start(1)
    await b.run(50)
    assert await b.read_burst(0x4F, 3) == [0x1111, 0x2222, 0x3333]


@cocotb.test()
async def test_v5_pages_and_wide_ram(dut):
    """v5 1b: a 100-word program over two pages, a far jump (ljmp), PC0, and
    the packet RAM beyond v4's 128 words through the 10-bit RAM_ADDR."""
    from pemu import assemble, EngineConfig
    b = await bench(dut)
    prog = assemble("set x, 7\nljmp far\n" + "set x, 1\n" * 80 + "far: mov y, x\nloop: jmp loop\n")
    assert len(prog) > 64
    await b.setup(0, prog, 0, EngineConfig())
    await b.start(1)
    await b.run(40)
    assert await b.read(0x4A) == 7                   # Y: the far jump skipped the 80 words
    assert await b.read(0x76) == prog.labels["loop"]  # PC0, a page-1 address
    words = [0x1234, 0xBEEF, 0x0F0F]
    await b.write(A_RAM_ADDR, 900)
    await b.write_burst(A_RAM_DATA, words)
    await b.write(A_RAM_ADDR, 900)
    assert await b.read_burst(A_RAM_DATA, 3) == words
    assert await b.read(A_RAM_ADDR) == 903
    assert await b.read(0x7D) == 0x001F             # FEATURES: CRC32 (S2), MAC (S3), three engines (S4), LINE (S5)


def _scenario_test(scenario):
    async def run(dut):
        b = await bench(dut)
        await scenario(b)

    run.__name__ = run.__qualname__ = f"test_{scenario.__name__}"
    run.__doc__ = scenario.__doc__
    return cocotb.test()(run)


for _s in SCENARIOS:
    globals()[f"test_{_s.__name__}"] = _scenario_test(_s)


@cocotb.test(skip=os.environ.get("VGA_FRAME") is None)
async def test_vga_frame(dut):
    """A whole VGA frame from the RTL (about 3 minutes, so only when VGA_FRAME
    is set; it names a PNG file for the picture, or is empty)."""
    from pemu import vga
    from pemu.scenarios import program
    b = await bench(dut)
    img = vga.demo_picture()
    await vga.setup(b, vga.picture(img), program("vga_sync"), program("vga_pixels"))
    mon = b.monitor(vga.VgaMonitor())
    await b.run(2 * vga.FRAME_CLOCKS)
    frames, problems = vga.decode(mon.samples)
    assert not problems, problems[:5]
    assert len(frames) == 1 and frames[0] == vga.expected_frame(img)
    if os.environ["VGA_FRAME"]:
        from PIL import Image
        im = Image.new("RGB", (640, 480))
        im.putdata([vga.to_rgb(c) for row in frames[0] for c in row])
        im.save(os.environ["VGA_FRAME"])
