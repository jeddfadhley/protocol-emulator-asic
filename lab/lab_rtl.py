"""SPI-load the chip RTL and sample uo_out[2:0] at 500 MSa/s.

Use the README command for 50 MHz. For 60 MHz set PEMU_CLK_NS=16.666
(the testbench resolution is 1 ps). LAB_RTL_OUT overrides the CSV directory.
"""
import csv
import os
from pathlib import Path

import cocotb
from cocotb.triggers import Timer

from compare import main as compare
from rtl_bench import RtlBench
from session import CASES, LAB, registers


async def record(dut, path):
    # Capture long enough for the SPI START transfer and the longest frame.
    # Sparse digital CSV retains the first sample, every change and the end.
    old = None
    with path.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(("time_ns", "D0", "D1", "D2"))
        for t in range(0, 16002, 2):
            levels = int(dut.uo_out.value[2:0])
            if levels != old or t == 16000:
                writer.writerow((t, levels & 1, levels >> 1 & 1, levels >> 2 & 1))
            old = levels
            await Timer(2, unit="ns")


@cocotb.test()
async def pin_frames(dut):
    period = float(os.environ.get("PEMU_CLK_NS", "20"))
    mhz = round(1000 / period)
    assert mhz in (50, 60), "the lab tables cover 50 and 60 MHz"
    out = Path(os.environ.get("LAB_RTL_OUT", LAB / f"rtl{mhz}"))
    out.mkdir(parents=True, exist_ok=True)
    clock = "basys3" if mhz == 50 else "chip60"
    bench = RtlBench(dut)
    await bench.start_clock()
    for case in CASES:
        paths = []
        for dataset in "AB":
            dut.rst_n.value = 0
            await bench.run(10)
            dut.rst_n.value = 1
            await bench.run(10)
            setup, start = registers(case, dataset)
            await bench.apply(setup)
            await bench.run(32)  # setup complete, DMA FIFO primed
            path = out / f"{case}-{dataset}.csv"
            paths.append(path)
            recording = cocotb.start_soon(record(dut, path))
            await bench.apply(start)
            await recording
        assert compare([case, *map(str, paths), "--clock", clock]) == 0
