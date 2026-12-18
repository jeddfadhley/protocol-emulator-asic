# SPDX-License-Identifier: Apache-2.0
"""Top-level tests: the whole chip, driven through its SPI host interface.

Every protocol scenario from sw/pemu/scenarios.py runs here against real
firmware and device models; the same tests run on the gate-level netlist.
"""

import os
import random

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer, ValueChange
from cocotb.utils import get_sim_time

from pemu.model import (A_FLAGS, A_ID, A_PIN_IN, A_PIN_OE, A_PIN_OUT, A_RAM_ADDR, A_RAM_DATA,
                        A_VERSION, CHIP_ID)
from pemu.scenarios import SCENARIOS
from pin_cases import differential_late_pair, differential_pair_map, differential_remap
from rtl_bench import RtlBench


def ns_timer(t):
    """Timer for t ns, rounded to whole ps (the simulator precision), so a
    clock period like 15.152 ns and its fractions never raise ValueError."""
    return Timer(round(t * 1000), unit="ps")


async def bench(dut):
    b = RtlBench(dut)
    await b.start_clock()
    return b


@cocotb.test()
async def test_ethernet_monitor_clock_origin(dut):
    """The reply monitor and the stimulus count the same clocks after reset."""
    from pemu.periph import EthMonitor
    b = await bench(dut)
    monitor = b.monitor(EthMonitor(0, 1))
    for elapsed in (1, 2):
        await RisingEdge(dut.clk)  # both samples of the preceding clock are in
        assert b.cycles == elapsed
        assert monitor.u == 2 * elapsed


@cocotb.test()
async def test_a7_early_to_late(dut):
    """Both enabled legs change once, on the fall following the early side-set."""
    from pemu import EngineConfig, assemble, ctrl
    from pemu.model import A_CTRL, A_PIN_LATE
    b = await bench(dut)
    program = assemble(".side_set 1\nmov pins, x late side 1")
    await b.setup(0, program, 0, EngineConfig(diff=True, side_base=2, x=1))
    await b.write(A_PIN_OUT, 0b010)
    await b.write(A_PIN_OE, 0b111)
    assert await b.read(A_PIN_LATE) == 0
    assert b.outputs()[:2] == (0b010, 0b111)

    # Watch each transition the simulator can represent, including pulses
    # between the bench's usual two samples per clock.
    edges = [[], [], []]

    async def watch():
        previous = int(dut.uio_out.value)
        while True:
            await ValueChange(dut.uio_out)
            value = int(dut.uio_out.value)
            for bit in range(3):
                if (previous ^ value) & (1 << bit):
                    edges[bit].append((int(dut.clk.value), get_sim_time(unit="ns")))
            previous = value

    monitor = cocotb.start_soon(watch())
    await b.write(A_CTRL, ctrl(step=1))
    monitor.cancel()
    assert b.outputs()[:2] == (0b101, 0b111)
    assert await b.read(A_PIN_LATE) == 0b011
    assert [len(changes) for changes in edges] == [1, 1, 1], edges
    marker_phase, marker_time = edges[2][0]
    assert marker_phase == 1
    for phase, time in (edges[0][0], edges[1][0]):
        assert phase == 0 and 0 < time - marker_time < float(os.getenv("PEMU_CLK_NS", 20)), edges


def gpio_outputs(dut):
    return int(dut.uio_out.value), int(dut.uio_oe.value), int(dut.uo_out.value[6:0])


@cocotb.test()
async def test_a11_differential_pair_map(dut):
    b = await bench(dut)
    await differential_pair_map(b, lambda: gpio_outputs(dut))


@cocotb.test()
async def test_a12_differential_remap(dut):
    b = await bench(dut)
    await differential_remap(b, lambda: gpio_outputs(dut))


@cocotb.test()
async def test_differential_late_pair(dut):
    """Both pins of a pair are late after a late MOV (mutation survivor 180)."""
    b = await bench(dut)
    await differential_late_pair(b, lambda: gpio_outputs(dut))


@cocotb.test()
async def test_a16_reset_drive_to_release(dut):
    """Release all eight high GPIOs on reset and watch GPIO 0 against its pull-up."""
    b = await bench(dut)
    b.ui_drive |= 0x80  # hold the dedicated-output strap high throughout reset
    await b.write(A_PIN_OUT, 0xff)
    await b.write(A_PIN_OE, 0xff)
    assert gpio_outputs(dut) == (0xff, 0xff, 0)
    assert int(dut.uio0_pulled_up.value) == 1

    async def first_low():
        await FallingEdge(dut.uio0_pulled_up)
        return get_sim_time(unit="ns")

    low = cocotb.start_soon(first_low())
    await FallingEdge(dut.clk)
    await ns_timer(2)
    dut.rst_n.value = 0
    await ns_timer(2)
    assert gpio_outputs(dut) == (0xff, 0xff, 0)
    await RisingEdge(dut.clk)
    await ns_timer(5)
    assert gpio_outputs(dut) == (0xff, 0, 0x7f)
    await RisingEdge(dut.clk)
    await ns_timer(5)
    assert gpio_outputs(dut) == (0, 0, 0x7f)
    dut.rst_n.value = 1
    await b.run(3)
    assert gpio_outputs(dut) == (0, 0, 0x7f)
    assert int(dut.uio0_pulled_up.value) == 1
    assert not low.done(), f"GPIO 0 fell at {low.result()} ns"
    low.cancel()


@cocotb.test()
async def test_gpio_data_held_on_release(dut):
    """Observe raw pad data throughout each release half-cycle, even with OE skew."""
    from pemu import EngineConfig, assemble, ctrl
    from pemu.model import A_CTRL

    b = await bench(dut)
    program = assemble(".side_set 1 pindirs\nmov pins, x side 0")
    for bit in range(8):
        mask = 1 << bit
        for old in (0, 1):
            await b.setup(0, program, 0, EngineConfig(
                out_base=bit, out_count=1, side_base=bit, x=1 - old))
            await b.write(A_PIN_OUT, old << bit)
            await b.write(A_PIN_OE, mask)
            assert gpio_outputs(dut)[:2] == (old << bit, mask)

            # If data runs ahead of the OE path, even a zero-time excursion
            # at release is significant. Watch data from before the command
            # until the falling edge following release.
            async def data_changed():
                while True:
                    await ValueChange(dut.uio_out)
                    if bool(int(dut.uio_out.value) & mask) != bool(old):
                        return get_sim_time(unit="ns")

            watch = cocotb.start_soon(data_changed())

            async def check_release():
                await ValueChange(dut.uio_oe)
                assert int(dut.uio_oe.value) & mask == 0
                await FallingEdge(dut.clk)
                assert not watch.done(), f"GPIO {bit} left {old} at {watch.result()} ns"
                assert int(dut.uio_out.value) & mask == old << bit
                watch.cancel()

            release = cocotb.start_soon(check_release())
            await b.write(A_CTRL, ctrl(step=1))
            assert release.done(), f"GPIO {bit} did not release"
            await release
            assert gpio_outputs(dut)[:2] == ((1 - old) << bit, 0)
            assert await b.read(A_PIN_OUT) == (1 - old) << bit


@cocotb.test()
async def test_reset_state(dut):
    """Outputs are quiet after reset; host pins read back the chip ID."""
    b = await bench(dut)
    assert int(dut.uio_oe.value) == 0
    assert int(dut.uio_out.value) == 0
    assert int(dut.uo_out.value) & 0x7F == 0
    assert await b.read(A_ID) == CHIP_ID


@cocotb.test()
async def test_a4_warm_reset_retains_srams(dut):
    """Step the pre-reset instruction in each engine and read back packet RAM."""
    from pemu import assemble, ctrl
    from pemu.host import ctrl2
    from pemu.model import A_CTRL, A_CTRL2, A_IMEM_SEL

    b = await bench(dut)
    for engine in range(3):
        await b.write(A_IMEM_SEL, 1 << engine)
        await b.write(0, assemble(f"set flag, {engine}").code[0])
    await b.ram_write(900, [0xBEEF])
    await b.write(A_FLAGS, 0x80)

    dut.rst_n.value = 0  # only pulse reset: start_clock() also fills the SRAMs
    await b.run(10)
    dut.rst_n.value = 1
    await b.run(10)
    assert await b.read(A_FLAGS) == 0
    assert await b.read(A_RAM_ADDR) == 0
    await b.write(A_CTRL, ctrl(step=3))
    await b.write(A_CTRL2, ctrl2(step=4))
    assert await b.read(A_FLAGS) == 7
    assert await b.ram_read(900, 1) == [0xBEEF]


@cocotb.test()
async def test_a6_scalar_mac_operand_width(dut):
    from pemu import assemble, EngineConfig
    from pemu.model import A_MAC_ACC0, A_MAC_CTRL

    b = await bench(dut)
    prog = assemble("""
        mput mac.cfg, x
        mput mac.mula, y
        pull block
        mov x, osr
        mput mac.mul, x
        pull block
        mov x, osr
        mput mac.macc, x
        done: jmp done
    """)
    await b.setup(0, prog, 0, EngineConfig(x=0x60, y=0x0102))
    await b.write(A_MAC_CTRL, 4)  # enable, engine 0 owns the MAC
    await b.start(1)
    results = []
    for word in (0x0103, 0xFF03):
        await b.push(0, word)
        await b.run(10)
        lo, hi = await b.read_burst(A_MAC_ACC0, 2)
        results.append(hi << 16 | lo)
    assert results == [258 * 259, 258 * 259 + 258 * (-253)]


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


async def _strap_scenario(b):
    """A program's test asking for the strap, then working: the same call
    sequence as sw/tests/test_bench_api.py strapped_scenario."""
    from pemu import EngineConfig, assemble
    from pemu.model import A_PIN_CLR
    await b.reset(strap=1)
    await b.run(10)
    await b.write(A_PIN_CLR, 1 << 9)
    await b.setup(0, assemble(".wrap_target\nset pins, 1 [3]\nset pins, 0 [3]\n.wrap"), 0,
                  EngineConfig(set_base=10, set_count=1))
    await b.start(1)
    await b.run(40)


async def _model_trace(scenario):
    from pemu.bench import ModelBench
    from pemu.sigrok import Trace
    m = ModelBench()
    tr = m.monitor(Trace(m))
    await scenario(m)
    return tr.samples


@cocotb.test()
async def test_bench_reset_strap_model_and_rtl(dut):
    """bench.reset(strap=1), the documented way for a program's test to ask
    for the reset strap (docs/programming.md, "Test bench"), gives the same
    pins on the model bench and on the RTL from clock 0, and the stranger
    harness's lockstep model is reset the same way: the RTL's pins equal the
    model's on every clock of the run."""
    from pemu.sigrok import Trace
    from rtl_bench import meminit_mode
    from test_stranger_rtl import StrangerBench
    gates = os.environ.get("GATES") == "yes"
    # no lockstep model at gate level, nor with PEMU_MEMINIT=x (the model has
    # no X memory words to start from); the pin checks below still run there
    lockstep = not gates and meminit_mode()[0] != "x"
    b = StrangerBench(dut, lockstep=lockstep, cap=0)
    tr = b.monitor(Trace(b))
    await b.start_clock()
    await _strap_scenario(b)
    model = await _model_trace(_strap_scenario)
    rtl = tr.samples
    # before the first host write lands, the RTL trace equals the model's
    # clock for clock (the host is slower over SPI after that)
    assert rtl[:10] == model[:10], (rtl[:10], model[:10])
    assert (rtl[0] >> 8) & 0x7F == 0x7F
    assert not (rtl[-1] >> 9) & 1 and not (model[-1] >> 9) & 1
    assert {(v >> 10) & 1 for v in rtl[-20:]} == {0, 1}
    if lockstep:
        assert b.mismatch is None, b.mismatch
        assert b.compared == len(rtl)
    with_error = None
    try:
        await b.reset(strap=1)
    except RuntimeError as e:
        with_error = e
    assert with_error is not None, "reset after clock 0 must be refused"


@cocotb.test(skip=os.environ.get("PEMU_MEMINIT", "").strip().lower() == "x")
async def test_bench_reset_strap_lockstep_control(dut):
    """Negative control for the test above: strap the RTL but not the
    lockstep model, and the lockstep must catch it at clock 0. Skipped with
    PEMU_MEMINIT=x: the lockstep model cannot start from X memory words."""
    if os.environ.get("GATES") == "yes":
        return  # no lockstep model at gate level
    from test_stranger_rtl import StrangerBench
    b = StrangerBench(dut, lockstep=True, cap=0)
    await b.start_clock()
    await RtlBench.reset(b, strap=1)   # the RTL only
    await b.run(5)
    assert b.mismatch is not None and b.mismatch[0] == 0, b.mismatch


@cocotb.test()
async def test_bench_reset_strap_rtl_bench(dut):
    """bench.reset(strap=1) on the plain RtlBench, as start_clock(strap=1)
    in test_reset_strap: pins 8-14 high, PIN_OUT reads 0x7F00."""
    b = await bench(dut)
    await b.reset(strap=1)
    assert b.cycles == 0
    assert int(dut.uo_out.value) & 0x7F == 0x7F
    await b.run(20)
    assert int(dut.uo_out.value) & 0x7F == 0x7F
    c0 = b.cycles
    assert await b.read(A_PIN_OUT) == 0x7F00
    # docs/programming.md "Test bench": a read or a write is 204 clocks here
    assert b.cycles - c0 == 204
    c0 = b.cycles
    await b.write(A_PIN_OUT, 0x7F00)
    assert b.cycles - c0 == 204


@cocotb.test()
async def test_uart_print_115200(dut):
    """Run the board driver's synchronous SPI transactions on the chip pins."""
    from types import SimpleNamespace
    from cocotb.task import bridge, resume
    from pemu.fpga import pemu_board
    from pemu.periph import UartSink
    from pemu.sigrok import Trace

    b = await bench(dut)
    rx = b.monitor(UartSink(12, round(50_000_000 / 115200)))
    trace = b.monitor(Trace(b))
    chip = pemu_board.Pemu(SimpleNamespace(transfer=resume(b.transfer)))
    message = "U\x96"
    await bridge(chip.uart_print)(message)
    await b.run(2 * 10 * 434)
    assert not rx.errors and bytes(rx.bytes) == message.encode("latin1")

    # Starting at the first falling edge after idle, check every system
    # clock of two back-to-back 8N1 frames, including the stop bits.
    tx = [s >> 12 & 1 for s in trace.samples]
    start = tx.index(0, tx.index(1))
    for ch in message:
        bits = [0, *(ord(ch) >> i & 1 for i in range(8)), 1]
        for bit in bits:
            assert tx[start:start + 432] == [bit] * 432
            start += 432
    assert all(tx[start:])


@cocotb.test()
async def test_spi_address_wrap(dut):
    from pemu import assemble, ctrl
    from pemu.model import A_CTRL, R_CLKDIV, R_X, engine_base

    b = await bench(dut)
    # IMEM reads as zero. Continue the read through the whole page to a
    # distinctive CLKDIV at 0x40 so a stuck or off-by-one address fails.
    clkdiv = engine_base(0) + R_CLKDIV
    await b.write(clkdiv, 0x1234)
    assert await b.read_burst(0x7F, 66) == [0] * 65 + [0x1234]

    # A burst write also wraps. Execute its second word, at address zero.
    await b.write(0, assemble("set x, 1").code[0])
    await b.write_burst(0x7F, [0, assemble("set x, 23").code[0]])
    await b.write(A_CTRL, ctrl(step=1))
    assert await b.read(engine_base(0) + R_X) == 23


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
    is set; it names a PNG file for the picture, or is empty). VGA_DESIGN
    names a design file (default sw/designs/sunset.json; plasma.json is the
    moving pattern on all three engines): the frame must be what the design
    asks and, when the design stores frame hashes, have the stored hash (the
    same frame as model.py and pemu.js)."""
    from pemu import video, vga
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    d = video.Design.load(os.environ.get("VGA_DESIGN") or os.path.join(root, "sw", "designs", "sunset.json"))
    b = await bench(dut)
    await d.setup(b)
    mon = b.monitor(vga.VgaMonitor())
    await b.run(2 * vga.FRAME_CLOCKS)
    frames, problems = vga.decode(mon.samples)
    assert not problems, problems[:5]
    assert len(frames) == 1 and frames[0] == d.expected(0)
    check = d.data.get("check")
    if check:
        assert video.frame_hash(frames[0]) == check["sha256"][0]
    if os.environ["VGA_FRAME"]:
        video.to_image(frames[0]).save(os.environ["VGA_FRAME"])


# ---------------------------------------------------------------------------
# Tests added after the automated mutation campaign (test/MUTATION_AUTO_RESULTS.md).
# Each one closes a gap that a surviving Yosys `mutate` mutant showed.

async def _transfer_timed(b, tx, low, high, flip=None):
    """An SPI transaction like RtlBench.transfer, but bit i holds SCK low for
    low(i) clocks and high for high(i). flip = (bit, clocks, mosi): during
    bit `bit`'s low phase, `clocks` in, MOSI is set to `mosi`."""
    from rtl_bench import CS_BIT, SCK_BIT, MOSI_BIT
    rx, i = [], 0
    b._set(CS_BIT, 0)
    await b._wait(4)
    for byte in tx:
        r = 0
        for k in range(7, -1, -1):
            b._set(MOSI_BIT, (byte >> k) & 1)
            b._set(SCK_BIT, 0)
            if flip and flip[0] == i:
                await b._wait(flip[1])
                b._set(MOSI_BIT, flip[2])
                await b._wait(low(i) - flip[1])
            else:
                await b._wait(low(i))
            b._set(SCK_BIT, 1)
            await b._wait(1)
            r = (r << 1) | b.outputs()[2]
            await b._wait(high(i) - 1)
            i += 1
        rx.append(r)
    b._set(SCK_BIT, 0)
    await b._wait(4)
    b._set(CS_BIT, 1)
    await b._wait(4)
    return rx


@cocotb.test()
async def test_spi_uneven_sck(dut):
    """SCK is not a multiple of the system clock on a real board: writes and
    reads stay intact when each SCK half lasts 4 to 7 clocks at random (an
    odd period too), not only the bench's exact 8-clock period."""
    b = await bench(dut)
    rng = random.Random(11)
    jit = [rng.randrange(4, 8) for _ in range(4096)]
    low, high = (lambda i: jit[2 * i % 4096]), (lambda i: jit[(2 * i + 1) % 4096])
    for period in ((4, 5), (5, 4), (4, 7), None):
        lo, hi = (low, high) if period is None else ((lambda i, p=period: p[0]), (lambda i, p=period: p[1]))
        words = [rng.randrange(1 << 16) for _ in range(8)]
        await _transfer_timed(b, [A_RAM_ADDR, 0, 0], lo, hi)
        tx = [A_RAM_DATA]
        for w in words:
            tx += [w >> 8, w & 0xFF]
        await _transfer_timed(b, tx, lo, hi)
        await b.write(A_RAM_ADDR, 0)
        assert await b.read_burst(A_RAM_DATA, 8) == words, period
        await b.write(A_RAM_ADDR, 0)
        rx = await _transfer_timed(b, [0x80 | A_RAM_DATA] + [0, 0] * 8, lo, hi)
        assert [rx[1 + 2 * k] << 8 | rx[2 + 2 * k] for k in range(8)] == words, period


@cocotb.test()
async def test_spi_read_snapshot(dut):
    """A read word is the register's value at the falling SCK edge that
    starts the word: a change after that edge (here MOSI, which PIN_IN shows
    as pin 14, half way through that SCK low phase) is not in the word."""
    b = await bench(dut)
    hold = lambda i: 40 if i == 8 else 4  # noqa: E731
    for before, after in ((0, 1), (1, 0)):
        # A_PIN_IN's command byte ends in bit 0 = 0; the first data bit's low
        # phase starts with MOSI = `before` and switches to `after` 20 clocks in.
        tx = [0x80 | A_PIN_IN, before << 7, 0]
        rx = await _transfer_timed(b, tx, hold, lambda i: 4, flip=(8, 20, after))
        word = rx[1] << 8 | rx[2]
        assert (word >> 14) & 1 == before, hex(word)


async def _check_a2_ram_read(dut, low, high):
    b = await bench(dut)
    await b.write(A_RAM_ADDR, 0)
    await b.write_burst(A_RAM_DATA, [0x1357, 0x2468, 0xA55A, 0x3CC3])
    await b.write(A_RAM_ADDR, 0)
    assert await b.read(A_RAM_DATA) == 0x1357
    await b.write(A_RAM_ADDR, 2)  # both words differ from the old read-ahead output
    rx = await _transfer_timed(b, [0x80 | A_RAM_DATA, 0, 0, 0, 0],
                               lambda i: low, lambda i: high)
    assert rx[1:] == [0xA5, 0x5A, 0x3C, 0xC3]
    assert await b.read(A_RAM_ADDR) == 4


@cocotb.test()
async def test_a2_ram_read_at_max_sck(dut):
    """At clk/8, each RAM pre-read returns fresh data and advances RAM_ADDR."""
    await _check_a2_ram_read(dut, low=4, high=4)


@cocotb.test(expect_fail=True)
async def test_a2_ram_read_short_sck_high(dut):
    """SCK high is 1 clock, below the 4 in docs/isa.md#spi-timing-requirements."""
    await _check_a2_ram_read(dut, low=7, high=1)


async def _check_a2_ram_miso_at_physical_rise(dut, phases):
    from cocotb.triggers import FallingEdge, ReadOnly, Timer
    from rtl_bench import CS_BIT, HOST_MASK, MOSI_BIT, SCK_BIT

    b = await bench(dut)
    period = float(os.environ.get("PEMU_CLK_NS", "20"))
    await b.write_burst(A_RAM_DATA, [0xA55A, 0x0000, 0x0000])

    def drive(cs, sck=0, mosi=0):
        b.spi_bits = cs << CS_BIT | sck << SCK_BIT | mosi << MOSI_BIT
        dut.ui_in.value = (int(dut.ui_in.value) & ~HOST_MASK) | b.spi_bits

    samples = {}
    for low, high in phases:
        await b.write(A_RAM_ADDR, 1)
        assert await b.read(A_RAM_DATA) == 0  # clear the last SRAM read-ahead
        await b.write(A_RAM_ADDR, 0)
        await FallingEdge(dut.clk)
        await ns_timer(2)  # SPI edges fall between core clock edges
        drive(0)
        await ns_timer(4 * period)
        before = at_rise = 0
        for i in range(24):
            mosi = ((0x80 | A_RAM_DATA) >> (7 - i)) & 1 if i < 8 else 0
            drive(0, 0, mosi)
            await ns_timer(low * period - 1)
            if i >= 8:
                before = (before << 1) | b.outputs()[2]
            await ns_timer(1)
            drive(0, 1, mosi)
            await ReadOnly()
            if i >= 8:
                at_rise = (at_rise << 1) | b.outputs()[2]
            await ns_timer(high * period)
        drive(0)
        await ns_timer(4 * period)
        drive(1)
        await ns_timer(4 * period)
        samples[low, high] = (hex(before), hex(at_rise))
    assert all(pair == ("0xa55a", "0xa55a") for pair in samples.values()), samples


@cocotb.test()
async def test_a2_ram_miso_at_physical_rise(dut):
    """Sample RAM_DATA on mode-0 pad edges at the phase limits and with uneven SCK."""
    await _check_a2_ram_miso_at_physical_rise(dut, ((4, 4), (4, 5), (5, 4)))


@cocotb.test(expect_fail=True)
async def test_a2_ram_miso_at_physical_rise_short_phase(dut):
    """Both duty cycles violate the 4-clock phases in docs/isa.md#spi-timing-requirements."""
    await _check_a2_ram_miso_at_physical_rise(dut, ((7, 1), (1, 7)))


async def _check_a3_cs_gap(dut, gap_clocks):
    from cocotb.triggers import RisingEdge, Timer
    from rtl_bench import CS_BIT, MOSI_BIT, SCK_BIT

    b = await bench(dut)
    # Drive CS directly at the pad so the short example fits between edges.
    # Update the bench's pin state too, for pulses that span a falling edge.
    async def pulse_cs():
        await RisingEdge(dut.clk)
        period = float(os.environ.get("PEMU_CLK_NS", "20"))
        await ns_timer(period / 10)
        pins = int(dut.ui_in.value)
        b._set(CS_BIT, 1)
        dut.ui_in.value = pins | (1 << CS_BIT)
        await ns_timer(gap_clocks * period)
        b._set(CS_BIT, 0)
        dut.ui_in.value = pins

    async def frame_bits(data, pulse_before_first_rise=False):
        b._set(CS_BIT, 0)
        await b._wait(4)
        rx = 0
        for n, byte in enumerate(data):
            for bit in range(7, -1, -1):
                b._set(MOSI_BIT, (byte >> bit) & 1)
                b._set(SCK_BIT, 0)
                await b._wait(4)
                if pulse_before_first_rise and n == 0 and bit == 7:
                    await pulse_cs()
                b._set(SCK_BIT, 1)
                await b._wait(1)
                rx = (rx << 1) | b.outputs()[2]
                await b._wait(3)
        b._set(SCK_BIT, 0)
        await b._wait(4)
        return rx

    results = {}
    for adjacent in (False, True):
        await b.write(A_PIN_OUT, 0x4321)
        await frame_bits([A_PIN_OUT, 0x12])
        if not adjacent:
            await pulse_cs()
        rx = await frame_bits([0x80 | A_ID, 0, 0], pulse_before_first_rise=adjacent)
        b._set(CS_BIT, 1)
        await b._wait(4)
        results[adjacent] = (await b.read(A_PIN_OUT), rx & 0xFFFF)
    assert all(pair == (0x4321, CHIP_ID) for pair in results.values()), results


@cocotb.test()
async def test_a3_cs_gap_one_clock(dut):
    """A one-clock CS-high gap ends a partial PIN_OUT write before an ID read."""
    await _check_a3_cs_gap(dut, gap_clocks=1)


@cocotb.test(expect_fail=True)
async def test_a3_cs_gap_between_sampling_edges(dut):
    """CS high is 1/5 clock, below the 1 in docs/isa.md#spi-timing-requirements."""
    await _check_a3_cs_gap(dut, gap_clocks=0.2)


@cocotb.test()
async def test_a10_banked_streaming_ports(dut):
    b = await bench(dut)
    for bank in (2, 1, 3):
        await b.write(0x78, bank)
        await b.write(0x60, 4)
        assert await b.read_burst(0x5F, 2) == [0, 4]
        await b.write_burst(0x5F, [0xFFFF, 0])
        assert await b.read(0x60) == 0
    # BANK=1 still maps a real FIFO at 0x4F (engine 2).
    await b.write(0x78, 1)
    await b.write_burst(0x4F, [0x1234, 0x5678])
    assert (await b.read(0x4D) >> 5) & 7 == 2
    # BANK=2 maps extension registers in the next block after 0x4F.
    await b.write(0x78, 2)
    await b.write_burst(0x4F, [0xFFFF, 0x10])
    assert await b.read_burst(0x4F, 2) == [0, 0x10]


@cocotb.test(skip=os.environ.get("GATES") == "yes")
async def test_a14_synchronized_ram_pre_read(dut):
    """Compare the RAM request with SCK sampled independently at the pad."""
    from cocotb.triggers import RisingEdge, ReadOnly
    from rtl_bench import SCK_BIT

    b = await bench(dut)
    await b.write(A_RAM_DATA, 0xA55A)
    await b.write(A_RAM_ADDR, 0)
    samples = []

    async def monitor():
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            top = dut.user_project
            samples.append((int(dut.ui_in.value) >> SCK_BIT & 1,
                            int(top.bus_pre.value), int(top.bus_re.value)))

    watcher = cocotb.start_soon(monitor())
    assert await b.read(A_RAM_DATA) == 0xA55A
    watcher.cancel()
    requests = [i for i, (_, pre, _) in enumerate(samples) if pre]
    assert len(requests) == 2  # word zero and the uncommitted read-ahead
    for i in requests:
        # After edge i, stage two reflects SCK sampled at i-1.
        assert (samples[i-2][0], samples[i-1][0]) == (1, 0)
        assert samples[i+1][2] == 1


@cocotb.test(skip=os.environ.get("GATES") == "yes")
async def test_ram_read_arbitration_slot(dut):
    """Check what SRAM samples at each rising clk, including the trailing load."""
    from cocotb.triggers import FallingEdge, Timer
    from rtl_bench import SCK_BIT

    b = await bench(dut)
    await b.write(A_RAM_DATA, 0xA55A)
    await b.write(A_RAM_ADDR, 0)
    samples = []
    quarter = float(os.environ.get("PEMU_CLK_NS", "20")) / 4

    async def monitor():
        while True:
            await FallingEdge(dut.clk)
            await ns_timer(quarter)  # pins and strobes settled before rising clk
            top = dut.user_project
            samples.append((int(dut.ui_in.value) >> SCK_BIT & 1,
                            int(top.bus_pre.value), int(top.bus_re.value)))

    watcher = cocotb.start_soon(monitor())
    try:
        assert await b.read(A_RAM_DATA) == 0xA55A
    finally:
        watcher.cancel()
    falls = [i for i in range(1, len(samples)) if samples[i-1][0] and not samples[i][0]]
    assert len(falls) == 24
    # At each word boundary clk first samples the physical fall, grants SRAM
    # on the next rising edge, then loads the shifter on the following edge.
    boundaries = (falls[7], falls[23])
    assert [i for i, (_, pre, _) in enumerate(samples) if pre] == [f + 1 for f in boundaries]
    assert [i for i, (_, _, re) in enumerate(samples) if re] == [f + 2 for f in boundaries]


@cocotb.test()
async def test_spi_engine1_bursts(dut):
    """Burst reads and writes through both engines' register blocks (engine
    1's addresses have bit 4 set) and through engine 1's FIFO port."""
    from pemu import assemble, EngineConfig
    from pemu.model import engine_base
    b = await bench(dut)
    rng = random.Random(5)
    for e in (0, 1):
        base = engine_base(e)
        vals = [rng.randrange(1 << 16) for _ in range(4)]      # CRCPOLY, CRC, X, Y
        await b.write_burst(base + 7, vals)
        assert await b.read_burst(base + 7, 4) == vals, e
        for k, v in enumerate(vals):
            assert await b.read(base + 7 + k) == v, (e, k)
    prog = assemble("pull\nmov isr, osr\npush")
    await b.setup(1, prog, 0, EngineConfig())
    await b.write_burst(0x5F, [0x1111, 0x2222, 0x3333])
    await b.start(2)
    await b.run(50)
    assert await b.read_burst(0x5F, 3) == [0x1111, 0x2222, 0x3333]


@cocotb.test()
async def test_pin_register_isolation(dut):
    """Each PIN_OUT / PIN_OE bit reaches exactly its own pad and no other,
    including bits 8-15 of PIN_OE and bit 15 (no pad), which must change
    nothing on the pins."""
    b = await bench(dut)
    for k in range(16):
        for v in (1 << k, 0xFFFF ^ (1 << k)):
            await b.write(A_PIN_OUT, v)
            await b.write(A_PIN_OE, v)
            assert int(dut.uio_oe.value) == v & 0xFF, (k, hex(v))
            assert int(dut.uio_out.value) == v & 0xFF, (k, hex(v))
            assert int(dut.uo_out.value) & 0x7F == (v >> 8) & 0x7F, (k, hex(v))
            assert await b.read(A_PIN_OUT) == v and await b.read(A_PIN_OE) == v
    await b.write(A_PIN_OE, 0)


async def _engine_corner_cases(b):
    """Engine corner cases whose results the RTL must match the Python model
    on (test_engine_corners runs it on both). Returns the register readbacks."""
    from pemu import assemble, EngineConfig
    from pemu.model import A_CTRL, R_X, R_Y, engine_base
    out = []
    base = engine_base(0)
    # MOV to the pins with OUT_BASE 0: all 16 pins, and 8 pins (pin 15 kept)
    prog = assemble("mov pins, x\nmov pindirs, x")
    for count, x, pre in ((16, 0x8041, 0x0000), (8, 0x00FF, 0x8000), (7, 0x0040, 0x8000)):
        await b.write(A_PIN_OUT, pre)
        await b.write(A_PIN_OE, pre)
        await b.setup(0, prog, 0, EngineConfig(out_base=0, out_count=count, x=x))
        await b.start(1)
        await b.run(40)
        await b.write(A_CTRL, 0)
        out += [await b.read(A_PIN_OUT), await b.read(A_PIN_OE)]
    # A differential pair at OUT_BASE 13 (pins 13/14) while the same write
    # also covers pins 15 and 0-9
    for count in (13, 16):
        await b.write(A_PIN_OUT, 0)
        await b.write(A_PIN_OE, 0)
        prog = assemble("mov pins, x\nmov pindirs, x")
        await b.setup(0, prog, 0, EngineConfig(out_base=13, out_count=count, diff=True, x=0xFFFF))
        await b.start(1)
        await b.run(40)
        await b.write(A_CTRL, 0)
        out += [await b.read(A_PIN_OUT), await b.read(A_PIN_OE)]
    await b.write(A_PIN_OE, 0)
    # JMP !x / !y / x!=y with every one-bit value (and 0)
    prog = assemble("""
        jmp !x, zx
        set y, 1
        jmp done
    zx: set y, 2
    done:
        jmp done
    """)
    await b.setup(0, prog, 0, EngineConfig())
    for v in [0] + [1 << k for k in range(16)]:
        await b.write(base + R_X, v)
        await b.write(base + R_Y, 0)
        await b.start(1)
        await b.run(20)
        await b.write(A_CTRL, 0)
        out.append(await b.read(base + R_Y))
    return out


@cocotb.test()
async def test_engine_corners(dut):
    """MOV to all 16 pins at OUT_BASE 0, a differential pair at the top of
    the pin range, and JMP !x on every one-bit X: the RTL gives the same
    register readbacks as the Python model."""
    from pemu.bench import ModelBench
    want = await _engine_corner_cases(ModelBench())
    got = await _engine_corner_cases(await bench(dut))
    assert got == want, [(i, hex(g), hex(w)) for i, (g, w) in enumerate(zip(got, want)) if g != w]


async def _engine_corner_cases_2(b):
    """More engine corners, added after the lock commit's Yosys campaign
    (test/MUTATION_AUTO_RESULTS.md, survivors 18 and 172). Returns the
    PIN_OUT / PIN_OE readbacks; test_engine_corners_2 compares RTL and model."""
    from pemu import assemble, EngineConfig
    from pemu.model import A_CTRL
    out = []
    # A differential pair at OUT_BASE 5 (pins 5/6) while the same MOV covers
    # pins 7-15 and wraps to 0-1: pin 1's direction must still be written.
    for count in (13, 16):
        for x in (0xFFFF, 0x0022):
            await b.write(A_PIN_OUT, 0)
            await b.write(A_PIN_OE, 0)
            prog = assemble("mov pins, x\nmov pindirs, x")
            await b.setup(0, prog, 0, EngineConfig(out_base=5, out_count=count, diff=True, x=x))
            await b.start(1)
            await b.run(40)
            await b.write(A_CTRL, 0)
            out += [await b.read(A_PIN_OUT), await b.read(A_PIN_OE)]
    # Side-set to a pin direction (pin 11) in the same instruction as a MOV
    # to pin directions 0-7: both must land.
    for side_base in (11, 3, 7):
        for x in (0x00FF, 0x0008):
            await b.write(A_PIN_OE, 0)
            prog = assemble(".side_set 1 pindirs\nmov pindirs, x side 1\nhold: jmp hold side 1")
            await b.setup(0, prog, 0, EngineConfig(out_base=0, out_count=8, side_base=side_base, x=x))
            await b.start(1)
            await b.run(40)
            await b.write(A_CTRL, 0)
            out.append(await b.read(A_PIN_OE))
    await b.write(A_PIN_OE, 0)
    return out


@cocotb.test()
async def test_engine_corners_2(dut):
    """A differential pair at OUT_BASE 5 with a MOV that wraps to pins 0-1,
    and side-set to a pin direction together with MOV pindirs: the RTL gives
    the same PIN_OUT / PIN_OE as the Python model."""
    from pemu.bench import ModelBench
    want = await _engine_corner_cases_2(ModelBench())
    got = await _engine_corner_cases_2(await bench(dut))
    assert got == want, [(i, hex(g), hex(w)) for i, (g, w) in enumerate(zip(got, want)) if g != w]


@cocotb.test()
async def test_pin_input_isolation(dut):
    """Each input pad reaches exactly its own PIN_IN bit: uio_in[k] is pin k,
    ui_in[k] is pin 8 + k (survivor 250 of the lock commit's Yosys campaign
    mixed ui_in[0] into pin 0). The SPI pins ui_in[4:6] are the host's and
    are not compared."""
    b = await bench(dut)

    class _Pull:   # an open-drain device that pulls the chosen uio pins low
        low = 0

        def step(self, wires):
            return self.low

    pull = b.gpio(_Pull())
    levels = {k: b.ui(_Level(0), k) for k in (0, 1, 2, 3, 7)}
    await b.write(A_PIN_OE, 0)
    host = 0x7 << 12          # pins 12-14 = ui_in[4:6], the SPI pins
    patterns = [(u, i) for u in (0x00, 0xFF) for i in (0x00, 0x8F)]
    patterns += [(0xFF ^ (1 << k), 0) for k in range(8)] + [(0xFF, 1 << k) for k in (0, 1, 2, 3, 7)]
    patterns += [(1 << k, 0x8F) for k in range(8)] + [(0, 0x8F ^ (1 << k)) for k in (0, 1, 2, 3, 7)]
    for uio, ui in patterns:
        pull.low = 0xFF & ~uio
        for k, lv in levels.items():
            lv.v = ui >> k & 1
        await b.run(6)
        got = await b.read(A_PIN_IN)
        assert got & ~host == (uio | ui << 8) & ~host, (hex(uio), hex(ui), hex(got))


@cocotb.test()
async def test_spi_write_burst_wraps_into_imem(dut):
    """A write across read-only and unmapped words wraps into IMEM at 0x00."""
    from pemu import assemble
    from pemu.host import start_writes
    from pemu.model import A_FEATURES, A_IMEM_SEL, A_MAC_ACC0, Core, R_X, R_Y, engine_base

    b = await bench(dut)
    model = Core()
    await b.write(A_IMEM_SEL, 1)
    model.clock(we=True, addr=A_IMEM_SEL, wdata=1)

    # 0x7b..0x7f: ACC0, ACC1, FEATURES, two holes. The next three
    # words must land at instruction addresses 0, 1 and 2 in one CS frame.
    words = [0xffff, 0x1234, 0x5678, 0xabcd, 0x9abc]
    words += assemble("set x, 23\nset y, 17\nhold: jmp hold").code
    await b.write_burst(A_MAC_ACC0, words)
    for i, word in enumerate(words):
        model.clock(we=True, addr=(A_MAC_ACC0 + i) & 0x7f, wdata=word)
    assert await b.read_burst(A_MAC_ACC0, 8) == [model.read((A_MAC_ACC0 + i) & 0x7f) for i in range(8)]
    assert model.read(A_FEATURES) == 0x1f
    for addr, word in start_writes(1):
        await b.write(addr, word)
        model.clock(we=True, addr=addr, wdata=word)
    for _ in range(5):
        model.clock()
    base = engine_base(0)
    assert await b.read(base + R_X) == model.read(base + R_X) == 23
    assert await b.read(base + R_Y) == model.read(base + R_Y) == 17


@cocotb.test()
async def test_spi_ignored_banked_writes(dut):
    """A write to an extension hole must leave the corresponding ordinary register alone."""
    from pemu.model import A_BANK, A_CTRL, A_PC0, A_PC1, A_PIN_LATE, Core, R_TIME, bank_of, engine_base

    b = await bench(dut)
    model = Core()
    async def write(addr, data):
        await b.write(addr, data)
        model.clock(we=True, addr=addr, wdata=data)

    # With all engines stopped, loopback supplies stable PIN_IN readback.
    await write(A_CTRL, 4)
    await write(A_PIN_OUT, 0xa55a)
    await write(A_PIN_OE, 0xff)
    for addr in (A_PIN_IN, A_ID, A_VERSION, A_PIN_LATE, A_PC0, A_PC1):
        await write(addr, 0xffff)
        assert await b.read(addr) == model.read(addr), hex(addr)

    for engine in range(3):
        base, bank = engine_base(engine), bank_of(engine)
        await write(A_BANK, bank)
        await write(base + R_TIME, 0xffff)
        assert await b.read(base + R_TIME) == model.read(base + R_TIME) == 0
        # SHIFT, TIMEOUT, TRAP, X and Y all have storage in the ordinary
        # bank and read zero in the extension bank.
        for off in (4, 5, 6, 9, 10):
            await write(base + off, 0x2100 + 16 * engine + off)
        await write(A_BANK, bank | 2)
        for off in (4, 5, 6, 9, 10, 11, 12, 13, 14, 15):
            await write(base + off, 0xd00d)
            assert await b.read(base + off) == model.read(base + off) == 0, (engine, off)
        await write(A_BANK, bank)
        for off in (4, 5, 6, 9, 10):
            assert await b.read(base + off) == model.read(base + off), (engine, off)
        assert await b.read(base + 13) == model.read(base + 13) == 0, engine  # FIFO levels


class _Level:
    """A ui_in input the test sets at any time (the bench re-drives it at
    every falling edge from `v`)."""

    def __init__(self, v):
        self.v = v

    def step(self, wires):
        return self.v


@cocotb.test()
async def test_reflex_latency_band(dut):
    """The reflex program (sw/programs/reflex.pasm; formal/lat_reflex.v)
    with IN falling at a random time inside the clock: OUT rises 3 clocks
    after the edge that samples IN low, so 3 to 4 clocks after IN falls, a
    band one clock wide, while the host keeps SPI busy with packet RAM,
    engine 0's own FIFO and registers, and engine 1's program memory. On
    the timed gate-level run (sdf.mk) the pads' and cells' delays shift
    the band and do not widen it. REFLEX_TRIALS sets the number of edges."""
    from cocotb.triggers import ClockCycles
    from pemu import reflexbench as rb
    b = await bench(dut)
    period = round(float(os.environ.get("PEMU_CLK_NS", "20")) * 1000)   # ps
    in_bit, out_bit = rb.IN_PIN - 8, rb.OUT_PIN - 8
    inp = b.ui(_Level(1), in_bit)
    for a, v in rb.setup_writes():
        await b.write(a, v)

    async def traffic():
        rng = random.Random(5)
        while True:
            words = [rng.randrange(1 << 16) for _ in range(8)]
            await b.write(A_RAM_ADDR, 0)
            await b.write_burst(A_RAM_DATA, words)
            await b.write(A_RAM_ADDR, 0)                  # read back words written (meminit X: others are X)
            await b.read_burst(A_RAM_DATA, 2)
            await b.write_burst(0x4F, words[:2])          # engine 0's TX FIFO port
            await b.write_burst(0x49, words[2:4])         # engine 0's X and Y
            await b.read(0x4D)                            # engine 0's STATUS
            await b.write_burst(rb.UNUSED, words[4:6])    # engine 1's program memory

    def set_in(v):
        # now at the pin, and in what the bench drives from the next falling
        # edge on (it drives the level its devices gave at the edge before)
        inp.v = v
        b.ui_drive = (b.ui_drive & ~(1 << in_bit)) | v << in_bit
        dut.ui_in.value = (int(dut.ui_in.value) & ~(1 << in_bit)) | v << in_bit

    cocotb.start_soon(traffic())
    rng = random.Random(11)
    delays = []
    for _ in range(int(os.environ.get("REFLEX_TRIALS", "200"))):
        await RisingEdge(dut.clk)
        await Timer(rng.randrange(1, period), unit="ps")
        set_in(0)
        t0 = get_sim_time("ps")
        while not int(dut.uo_out.value[out_bit]):
            await ValueChange(dut.uo_out)
        delays.append(round(get_sim_time("ps") - t0))
        await ClockCycles(dut.clk, 2)
        set_in(1)
        while int(dut.uo_out.value[out_bit]):
            await ValueChange(dut.uo_out)
        await ClockCycles(dut.clk, rng.randrange(1, 4))
    lo, hi = min(delays), max(delays)
    bins = [0] * 10
    for d in delays:
        bins[min(9, (d - lo) * 10 // period)] += 1
    dut._log.info(f"reflex: {len(delays)} falling edges, IN to OUT {lo / 1000:.3f} to "
                  f"{hi / 1000:.3f} ns (band {(hi - lo) / 1000:.3f} ns, clock {period / 1000} ns); "
                  f"histogram in tenths of a clock from {lo / 1000:.3f} ns: {bins}")
    assert lo > 3 * period and hi - lo <= period + 100, (lo, hi)
    assert hi - lo > 0.8 * period, (lo, hi)   # the asynchronous input really moved


@cocotb.test()
async def test_dmx_bridge(dut):
    """DMX512 in (engine 0), WS2812 out (engine 1), the channels passed
    through the packet RAM with no host after setup (docs/bridge.md): 2
    frames, the strip's bytes and every latency inside the window, and on
    the RTL the WS2812 line equal to the model's to the clock."""
    from pemu import dmx_bridge as D
    b = await bench(dut)
    lat, matched = await D.case_on(b, 101, 2)
    dut._log.info(f"latencies {lat}, window {D.latency_window()}, model match {matched}")
    assert matched or os.environ.get("GATES") == "yes"
