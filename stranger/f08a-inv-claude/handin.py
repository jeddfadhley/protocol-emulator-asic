"""OTQ-4 (Odd-Toggle Quad) receiver for Chronium: host side.

The firmware does the receiving:
  engine 2  edge.pasm   finds every event (first edge on any wire), strobes
                        flags 0 and 1, checks each interval (42..58 or >= 250)
  engine 0  words.pasm  on flag 0: mask by XOR, parity, digits -> 12-bit
                        words, event count, closing levels; pushes the words
                        of each message and then the marker 0xFFFF
  engine 1  check.pasm  on flag 1: the same digits, the mod-509 check
Engine 0's RX FIFO goes to the packet RAM through RX DMA channel 0.
Problems found by the firmware are sticky flags 2..7.

The host only waits for the signal to end, reads FLAGS, the DMA address and
the words, and splits the words at the markers into messages.
"""
import os
import sys

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.host import ext_writes, start_writes
from pemu.model import A_DMA0_ADDR, A_FLAG_CLR, A_FLAGS

HERE = os.path.dirname(os.path.abspath(__file__))

IN_BASE = 14            # pins 13, 12, P(11), A2(10), A1(9), A0(8) at bits 15..10
CRC_X = 8               # extension register offset of CRC_X (H)
LINECFG = 0             # extension register offset of LINECFG
LINE_ON = 0x10          # decoder enabled, NRZ, BITINC 0: pins 12-14 read constant
TIMEOUT_WORDS = 120     # engine 0 traps about 150 ticks after a message's last event
TIMEOUT_CHECK = 108     # engine 1 likewise
MARKER = 0xFFFF

ERRORS = {
    2: "timing: an interval between events outside 42..58 and below 250",
    3: "an event toggling 2 or 4 wires (or none)",
    4: "a message whose event count is not 8..44 in steps of 4",
    5: "wires not all 0 after a message's last event",
    6: "check mismatch",
    7: "the first sample is not all 0",
}


def _prog(name):
    return assemble_file(os.path.join(HERE, name))


async def setup(bench):
    words, check, edge = _prog("words.pasm"), _prog("check.pasm"), _prog("edge.pasm")
    assert words.labels["table"] == 64, "parity table must start at word 64"
    await bench.write(A_FLAG_CLR, 0xFF)

    cfg0 = EngineConfig(in_base=IN_BASE, crc_out=True, crc_poly=0x0001,
                        push_thresh=12, timeout=TIMEOUT_WORDS)
    cfg1 = EngineConfig(in_base=IN_BASE, crc_out=True, crc_poly=0x0001, out_right=True,
                        timeout=TIMEOUT_CHECK, crc_init_x=165)
    cfg2 = EngineConfig(in_base=IN_BASE, crc_init_x=191)
    for eng, prog, cfg in ((0, words, cfg0), (1, check, cfg1), (2, edge, cfg2)):
        await bench.apply(load_writes(eng, prog, 0))
        await bench.apply(config_writes(eng, prog, 0, cfg))
        await bench.apply(ext_writes(eng, {LINECFG: LINE_ON}))

    await bench.dma_wide(0, 0, 0x7FF, rx=True)      # engine 0's RX FIFO -> RAM ring from 0
    await bench.apply(start_writes(0b111))
    await bench.run(200)


async def receive(bench, info):
    # the firmware does everything while the signal plays; wait for its end
    # (plus the end-of-message timeout and the last marker)
    await bench.run(info["clocks"] + 1000)
    flags = await bench.read(A_FLAGS, pop=False)
    n = (await bench.read(A_DMA0_ADDR, pop=False)) & 0x3FF
    data = await bench.ram_read(0, n) if n else []

    msgs, cur = [], []
    for w in data:
        if w == MARKER:
            msgs.append(cur)
            cur = []
        else:
            cur.append(w)

    problems = [text for bit, text in ERRORS.items() if flags >> bit & 1]
    if cur:
        problems.append("words after the last end-of-message marker")
    if len(msgs) != info["messages"]:
        problems.append(f"{len(msgs)} messages received, {info['messages']} expected")
    for p in problems:
        print("OTQ-4 receiver: problem:", p, file=sys.stderr)
    return msgs
