# SPDX-License-Identifier: Apache-2.0
"""Power workloads for the gate-level power estimate (docs/power.md).

Each test sets the chip up through its SPI host interface, then sets
tb.dump_on: from that clock to the end of the test, tb_power.v writes every
net and cell pin of the chip to a VCD, which OpenSTA's read_vcd turns into
switching activity for report_power (.github/workflows/power.yaml). The host
is quiet during the window, so the numbers are the chip running by itself.
Run one test per simulation (power.mk, COCOTB_TEST_FILTER): one VCD each.

    idle         after reset, engines stopped, clock running
    uart_tx      engine 0 sends 115200 baud 8N1, fed from packet RAM by DMA
    three        VGA 640x480 (engines 0 and 1, DMA ring) + WS2812 stream
                 (engine 2, DMA channel 2 forever): all three engines busy
    eth_loopback engine 0 sends a 10BASE-T frame, engine 1 receives it on-chip

POWER_US overrides the window length (microseconds).
"""

import os

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

from pemu import vga
from pemu.host import EngineConfig
from pemu.model import A_FLAG_SET, A_PIN_OE, A_PIN_SET
from pemu.periph import PulseRecorder, UartSink
from pemu.scenarios import (ETH_TD, LED_PIN, UART_CPB, UART_DIV, UART_TX_PIN, eth_hello,
                            eth_rx_cfg, eth_send, eth_tx_cfg, program)
from pemu import eth
from rtl_bench import RtlBench


async def window(b, us):
    us = float(os.environ.get("POWER_US", us))
    b.dut.dump_on.value = 1
    b.dut._log.info(f"power window: {us} us from {get_sim_time('ns')} ns")
    await Timer(round(us * 1000), unit="ns")


async def bench(dut):
    b = RtlBench(dut)
    await b.start_clock()
    return b


@cocotb.test()
async def power_idle(dut):
    b = await bench(dut)
    await b.run(200)
    await window(b, 100)


@cocotb.test()
async def power_uart_tx(dut):
    b = await bench(dut)
    msg = b"The quick brown fox jumps over the lazy dog 0123456789 Chronium\r\n"
    sink = b.monitor(UartSink(UART_TX_PIN, UART_CPB))
    await b.setup(0, program("uart_tx"), 0,
                  EngineConfig(clkdiv=UART_DIV, out_base=UART_TX_PIN, set_base=UART_TX_PIN,
                               set_count=1, out_right=True, x=7))
    await b.write(A_PIN_SET, 1 << UART_TX_PIN)
    await b.ram_write(0, list(msg))
    await b.dma(0, 0, len(msg))
    await b.start(1)
    await b.run(100)
    await window(b, 300)
    got = bytes(sink.bytes)
    dut._log.info(f"UART bytes in the window: {got!r}")
    assert len(got) >= 3 and msg.startswith(got) and not sink.errors, (got, sink.errors)


LED_RAM = 600


@cocotb.test()
async def power_three(dut):
    b = await bench(dut)
    led = b.monitor(PulseRecorder(LED_PIN))
    mon = b.monitor(vga.VgaMonitor())
    # engine 2: WS2812 bytes from packet RAM, DMA channel 2 with COUNT 0x7FF (forever)
    await b.setup(2, program("ws2812"), 0,
                  EngineConfig(clkdiv=0, side_base=LED_PIN, autopull=True, pull_thresh=8))
    await b.ram_write(LED_RAM, [((0x5A + 37 * i) & 255) << 8 for i in range(48)])
    await b.dma(2, LED_RAM, 0x7FF)
    # engines 0 and 1: the VGA picture (vga.setup, but one start for all three)
    sync, pixels = vga.configs()
    await b.write(A_PIN_OE, 0xFF)
    await b.setup(0, program("vga_sync"), 0, sync)
    await b.setup(1, program("vga_pixels"), 0, pixels)
    await b.ram_write(0, vga.picture(vga.demo_picture()))
    await b.dma(1, 0, 255)
    await b.write(A_FLAG_SET, 1 << 1)
    await b.start(7)
    await b.run(100)
    await window(b, 200)
    hs = sum(1 for i in range(1, len(mon.samples)) if mon.samples[i] != mon.samples[i - 1])
    dut._log.info(f"VGA pin changes {hs}, LED runs {len(led.runs)}")
    # the window is in the frame's first lines (mostly blank): hsync alone gives ~12 changes
    assert hs >= 10 and len(led.runs) > 100, (hs, len(led.runs))


@cocotb.test()
async def power_eth_loopback(dut):
    b = await bench(dut)
    frame = eth.with_fcs(eth_hello())
    await b.setup(0, program("eth_tx"), 0, eth_tx_cfg(timeout=300, nlp_div=1))
    await b.setup(1, program("eth_rx"), 0, eth_rx_cfg(ETH_TD, len(frame)))
    await b.dma(1, 64, 64, rx=True)
    await b.start(3, loopback=True)
    await eth_send(b, eth_hello())
    await window(b, 100)
