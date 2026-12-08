"""Run the Pico self-test with the chip-level SPI pin driver in test/."""
import cocotb
from cocotb.task import bridge, resume

from pemu_host import Pemu
from rtl_bench import RtlBench
from selftest import run


@cocotb.test()
async def pico_selftest(dut):
    bench = RtlBench(dut, half_period=25)  # 50 MHz core, 1 MHz SCK
    await bench.start_clock()

    class Link:
        transfer = staticmethod(resume(bench.transfer))

    assert await bridge(run)(Pemu(Link()))
