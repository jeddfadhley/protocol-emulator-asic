#!/usr/bin/env python3
"""Generate pemu_demos.py: pre-assembled demo setups for the MicroPython driver.

MicroPython on the demo board's RP2040 can't run the assembler (it needs
dataclasses and full regex support), so demos are assembled here into plain
lists of register writes.

    python3 sw/board/gen_demos.py > sw/board/pemu_demos.py
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pemu.host import EngineConfig, config_writes, load_writes  # noqa: E402
from pemu.ethhost import MAX_RX_BYTES  # noqa: E402
from pemu import music, vga  # noqa: E402
from pemu.model import (A_DMA0, A_DMA1, A_FLAG_SET, A_PIN_OE, A_RAM_ADDR,  # noqa: E402
                        A_RAM_DATA, dma_word)
from pemu.scenarios import (ETH_RD, ETH_TD,  # noqa: E402
                            LED_PIN, SCL, SDA, UART_TX_PIN, USB_DP, USB_RX_DP, eth_rx_cfg,
                            eth_tx_cfg, i2c_cfg, program, usb_rx_cfg, usb_tx_cfg)

CLK_HZ = 50_000_000
BAUD = 115_200
UART_DIV = round(CLK_HZ / (8 * BAUD)) - 1  # 53 -> 115,741 baud (+0.5%)


def setup(engine, prog, origin, cfg):
    return load_writes(engine, prog, origin) + config_writes(engine, prog, origin, cfg)


def demos():
    tx, rx = program("uart_tx"), program("uart_rx")
    uart_tx_cfg = EngineConfig(clkdiv=UART_DIV, out_base=UART_TX_PIN, set_base=UART_TX_PIN,
                               set_count=1, out_right=True, x=7)
    yield "UART_LOOPBACK", (
        "Engine 0 transmits 8N1 on OUT12 (uo_out[4]); engine 1 receives it via "
        "internal loopback. Needs no external hardware.",
        setup(0, tx, 0, uart_tx_cfg)
        + setup(1, rx, 0, EngineConfig(clkdiv=UART_DIV, in_base=UART_TX_PIN,
                                             jmp_pin=UART_TX_PIN, in_right=True)),
        0x3, True, 1 << UART_TX_PIN)
    yield "UART_TX", (
        "8N1 at 115200 baud on OUT12 (uo_out[4]), the demo board's UART RX pin.",
        setup(0, tx, 0, uart_tx_cfg), 0x1, False, 1 << UART_TX_PIN)
    yield "WS2812", (
        "WS2812/NeoPixel data on OUT13 (uo_out[5]); push one GRB byte per word, in bits [15:8].",
        setup(0, program("ws2812"), 0, EngineConfig(clkdiv=round(CLK_HZ / 8e6) - 1,
                                                    side_base=LED_PIN, autopull=True,
                                                    pull_thresh=8)),
        0x1, False, 0)
    i2c = i2c_cfg()
    i2c.clkdiv = round(CLK_HZ / (10 * 100_000)) - 1  # ~100 kHz
    i2c.timeout = 2000
    etx, erx = program("eth_tx"), program("eth_rx")
    yield "ETHERNET", (
        f"10BASE-T: TD+/TD- on GPIO{ETH_TD}/GPIO{ETH_TD + 1}, receive comparator on "
        f"IN{ETH_RD} (ui_in[{ETH_RD - 8}]). Needs a 50 MHz clock.",
        setup(0, etx, 0, eth_tx_cfg())
        + setup(1, erx, 0, eth_rx_cfg(ETH_RD, MAX_RX_BYTES)),
        0x3, False, 0)
    yield "ETH_LOOPBACK", (
        "10BASE-T on-chip: engine 1 receives what engine 0 transmits.",
        setup(0, etx, 0, eth_tx_cfg())
        + setup(1, erx, 0, eth_rx_cfg(ETH_TD, MAX_RX_BYTES)),
        0x3, True, 0)
    yield "USB_SNIFF", (
        f"USB low-speed sniffer: D+ on IN{USB_RX_DP} (ui_in[{USB_RX_DP - 8}]), D- on "
        f"IN{USB_RX_DP + 1} (ui_in[{USB_RX_DP - 7}]). Engine 1, ring-buffer DMA into the packet RAM.",
        setup(1, program("usb_ls_rx"), 0, usb_rx_cfg()), 0x2, False, 0)
    yield "USB_LOOPBACK", (
        "USB low speed on-chip: engine 0 sends on GPIO6/7, engine 1 records it.",
        setup(0, program("usb_ls_tx"), 0, usb_tx_cfg())
        + setup(1, program("usb_ls_rx"), 0, usb_rx_cfg(USB_DP)), 0x3, True, 0)
    yield "I2C", (
        f"I2C master at ~100 kHz, SDA on GPIO{SDA}, SCL on GPIO{SCL} (needs pull-ups).",
        setup(0, program("i2c_master"), 0, i2c), 0x1, False, 0)
    sync, pixels = vga.configs()
    words = vga.picture(vga.demo_picture())
    yield "VGA", (
        "640x480 60 Hz VGA on uio[7:0] in TinyVGA Pmod order: a 64x32 picture from the "
        "packet RAM (replace it with ram_write(0, 128 words) at any time).",
        [(A_PIN_OE, 0xFF)] + setup(0, program("vga_sync"), 0, sync)
        + setup(1, program("vga_pixels"), 0, pixels)
        + [(A_RAM_ADDR, 0)] + [(A_RAM_DATA, w) for w in words]
        + [(A_DMA1, dma_word(0, 255, False)), (A_FLAG_SET, 1 << 1)],
        0x3, False, 0)
    # Record and replay, on-chip (see replay_selftest in pemu_board.py)
    rec = EngineConfig(clkdiv=0, in_base=9, autopush=True, push_thresh=16)
    yield "RECORD_UART", (
        "Engine 1 sends UART on OUT9 (uo_out[1]); engine 0 records it into the packet RAM. "
        "Loopback, no wiring.",
        setup(1, tx, 0, EngineConfig(clkdiv=3, out_base=9, set_base=9, set_count=1,
                                     out_right=True, x=7))
        + setup(0, program("record"), 0, rec)
        + [(A_DMA0, dma_word(0, 60, True))],
        0x3, True, 1 << 9)
    rec.in_base = 10
    yield "REPLAY", (
        "Engine 1 replays RAM words 0.. on OUT10 (uo_out[2]); engine 0 records that into "
        "RAM 64... Loopback, no wiring. Set DMA1's count to the recording's length.",
        setup(1, program("replay"), 0, EngineConfig(out_base=10, out_count=1, out_right=True,
                                                    autopull=True))
        + setup(0, program("record"), 0, rec)
        + [(A_DMA0, dma_word(64, 60, True))],
        0x3, True, 1 << 10)
    song = music.song_words(music.ODE_TO_JOY)
    yield "MUSIC", (
        f"Music box: Ode to Joy from the packet RAM on uio[{music.SPEAKER_PIN}] (a speaker "
        "through a resistor), timed by engine 0 and played by engine 1, with no host help.",
        [(A_PIN_OE, 1 << music.SPEAKER_PIN)]
        + setup(0, program("conductor"), 0, music.conductor_config())
        + setup(1, program("tone"), 0, music.tone_config())
        + [(A_RAM_ADDR, 0)] + [(A_RAM_DATA, w) for w in song]
        + [(A_DMA0, dma_word(0, len(song), False)), (A_DMA1, dma_word(0, len(song), False)),
           (A_FLAG_SET, 1 << music.NEXT)],
        0x3, False, 0)


def main():
    out = ['"""Pre-assembled PEMU demos. Generated by gen_demos.py - do not edit."""', ""]
    out.append(f"CLK_HZ = {CLK_HZ}")
    out.append(f"ETH_RX_X = {eth_rx_cfg(ETH_RD, MAX_RX_BYTES).x}  # eth_rx bit budget")
    out.append("")
    out.append("# name: (description, register writes, engine enable mask, loopback, PIN_SET mask)")
    out.append("DEMOS = {")
    for name, (desc, writes, en, lb, pinset) in demos():
        out.append(f"    {name!r}: (")
        out.append(f"        {desc!r},")
        out.append("        (")
        for i in range(0, len(writes), 6):
            out.append("            " + " ".join(f"({a:#04x}, {v:#06x})," for a, v in writes[i:i + 6]))
        out.append("        ),")
        out.append(f"        {en:#x}, {lb}, {pinset:#06x}),")
    out.append("}")
    print("\n".join(out))


if __name__ == "__main__":
    main()
