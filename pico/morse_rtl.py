"""From test/: PYTHONPATH=../pico make COCOTB_TEST_MODULES=morse_rtl"""
import cocotb
from cocotb.task import bridge, resume

from morse_board import prepare, transmit
from pemu_host import Pemu
from rtl_bench import RtlBench
from test_morse_board import MESSAGE, check_waveform


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def morse_on_jb1(dut):
    bench = RtlBench(dut, half_period=25)  # XIAO's 1 MHz SPI, 50 MHz core
    await bench.start_clock()
    levels = bytearray()

    class Key:
        def step(self, wires):
            levels.append((wires >> 8) & 1)

    class Link:
        transfer = staticmethod(resume(bench.transfer))

    bench.monitor(Key())
    div = 31  # wide enough to stream over SPI, short enough for simulation
    await bridge(transmit)(Pemu(Link()), *prepare(MESSAGE, div))
    check_waveform(levels, div)
