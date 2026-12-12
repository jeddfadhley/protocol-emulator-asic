"""USB Power Delivery (BMC) receiver on Chronium: the host side.

The firmware (pd_rx.pasm, engine 0) does all the receiving: it finds the
edges, recovers the bits, finds the end of the preamble, identifies the
ordered set, decodes 4b5b and packs nibbles into 16-bit words. Per packet
it pushes, in order:
    0x10 | sop_id                       (sop_id 1..7, see SOPS)
    header                              (not for Hard/Cable Reset)
    data object k: low half, high half  (count = header bits 14..12)
    CRC-32: low half, high half         (dropped here)
RX DMA channel 0 moves every word into the packet RAM. The host waits for
the signal to end, then reads how many words arrived and reads them; it
only splits the word stream into messages and joins the data halves.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.host import start_writes

HERE = os.path.dirname(os.path.abspath(__file__))

SOPS = {1: "SOP", 2: "SOP'", 3: "SOP''", 4: "SOP'_Debug", 5: "SOP''_Debug",
        6: "Hard_Reset", 7: "Cable_Reset"}
MARK = 0x10
RAM_BASE, RAM_WORDS = 0, 1000

A_CTRL, A_FLAG_CLR, A_RAM_ADDR, A_RAM_DATA = 0x60, 0x6D, 0x68, 0x69
A_DMA0_ADDR, A_DMA0_COUNT = 0x72, 0x73
CC_PIN = 8                     # ui_in[0] is engine pin 8
TIMEOUT = 300                  # clocks with no edge = end of packet (UI is 151..185)


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "pd_rx.pasm"))
    cfg = EngineConfig(clkdiv=0, in_base=CC_PIN, jmp_pin=CC_PIN, in_right=True,
                       autopush=True, push_thresh=16, pull_thresh=5, timeout=TIMEOUT,
                       x=0, y=1)
    await bench.write(A_CTRL, 0)                                  # engines off
    await bench.apply(load_writes(0, prog, 0))
    await bench.apply(config_writes(0, prog, 0, cfg))
    await bench.write(A_FLAG_CLR, 0xFF)
    await bench.write(0x40 + 0xD, 0x7000)                          # clear sticky status bits
    await bench.write(A_DMA0_ADDR, RAM_BASE | 0x8000)              # RX: FIFO -> RAM
    await bench.write(A_DMA0_COUNT, RAM_WORDS)
    await bench.apply(start_writes(1))                             # enable + restart engine 0


def split(words):
    """The word stream -> messages (fields only: no line decoding here)."""
    msgs, i = [], 0
    while i < len(words):
        w = words[i]
        i += 1
        if w & ~7 != MARK or not w & 7:
            continue                    # not a packet start (should not happen)
        sop = SOPS[w & 7]
        if sop in ("Hard_Reset", "Cable_Reset"):
            msgs.append({"sop": sop, "header": None, "data": []})
            continue
        if i >= len(words):
            break
        header = words[i]
        i += 1
        n = (header >> 12) & 7
        body = words[i:i + 2 * n]
        data = [body[2 * k] | body[2 * k + 1] << 16 for k in range(len(body) // 2)]
        i += 2 * n + 2                  # data, then the CRC's two words
        msgs.append({"sop": sop, "header": header, "data": data})
    return msgs


async def receive(bench, info):
    await bench.run(info["clocks"] + 2000)          # the signal plays; the chip works alone
    left = (await bench.read(A_DMA0_COUNT, pop=False)) & 0x7FF
    n = RAM_WORDS - left
    words = await bench.ram_read(RAM_BASE, n) if n else []
    return split(list(words))
