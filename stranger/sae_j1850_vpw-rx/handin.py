"""SAE J1850 VPW 1X receiver (bus monitor) on Chronium: host side.

The firmware (j1850_rx.pasm, engine 0) finds the edges, times and classifies
every VPW symbol, assembles the bytes, checks the CRC and pushes one RX word
per byte (0x00XX) and one marker word per frame (0xFFFF good CRC, 0x3BFF bad
CRC). DMA channel 0 moves the RX FIFO into the packet RAM (ring over all
1,024 words), so the host never has to empty the FIFO quickly. The host only
follows the DMA address, reads the new words, splits them at the markers and
arranges the bytes as header / data (dropping the CRC byte).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes, ctrl
from pemu.model import A_DMA0_ADDR, A_DMA0_COUNT, A_RAM_ADDR, A_RAM_DATA, A_CTRL

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
GOOD, BAD = 0xFFFF, 0x3BFF
POLL = 50_000            # clocks between DMA-address polls (1 ms)
TAIL = 60_000            # clocks after the signal before the last poll (EOF needs ~10,000)


def _config(prog):
    return EngineConfig(clkdiv=49, in_base=8, jmp_pin=8,
                        autopush=True, push_thresh=8,
                        crc_in=True, crc_poly=0x1D00, crc_init=0xFF00,
                        timeout=185)


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "j1850_rx.pasm"))
    writes = load_writes(ENGINE, prog) + config_writes(ENGINE, prog, 0, _config(prog))
    for a, v in writes:
        await bench.write(a, v)
    await bench.write(A_RAM_ADDR, 0)
    await bench.write(A_DMA0_ADDR, 0 | 1 << 15)      # RX, word 0
    await bench.write(A_DMA0_COUNT, 0x7FF)           # forever: ring over 1,024 words
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


class _Clock:
    """Clock count: bench.cycles where the bench has it, else our own tally
    of run() calls (host accesses then add a little unseen time)."""

    def __init__(self, bench):
        self.bench, self.own = bench, 0

    def now(self):
        c = getattr(self.bench, "cycles", None)
        return c if isinstance(c, int) else self.own

    async def run(self, n):
        self.own += n
        await self.bench.run(n)


def _messages(words):
    out, cur = [], []
    for w in words:
        if w == GOOD:
            if len(cur) >= 5:                        # 3 header + >= 1 data + CRC
                out.append({"header": cur[:3], "data": cur[3:-1]})
            cur = []
        elif w == BAD or w > 0xFF:
            cur = []
        else:
            cur.append(w)
    return out


async def receive(bench, info):
    clk = _Clock(bench)
    t0 = clk.now()
    end = t0 + info["clocks"] + TAIL
    want = info["messages"]
    rd = 0                                           # words read so far (RAM_ADDR follows)
    words = []
    while True:
        last = clk.now() >= end
        head = (await bench.read(A_DMA0_ADDR, pop=False)) & 1023
        n = (head - rd) % 1024
        for _ in range(n):
            words.append(await bench.read(A_RAM_DATA) & 0xFFFF)
        rd = head
        msgs = _messages(words)
        if last or (len(msgs) >= want and clk.now() >= t0 + info["clocks"]):
            return msgs
        await clk.run(POLL)
