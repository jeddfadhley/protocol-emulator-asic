"""QUARUN receiver, host side. The firmware does the protocol (NOTES.md); the
host reads the status word of each message (engine 1: its length n, after the
framing and the CRC-8 were checked on the chip), then the message's words:
bytes 0-7 from engine 0, bytes 8-15 from engine 2, two bytes to a word."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = 8                    # engine pin 8 = ui_in[0]
FIFO0, STATUS_FIFO, FIFO2, BANK = 0x4F, 0x5F, 0x4F, 0x78
LEVEL0 = 0x4D                # engine 0 STATUS, RX level in bits 10:8

# Clocks between polls of the status FIFO. The FIFOs hold one whole message of
# 16 bytes; if they are full, the next message's first word comes at least
# 1,790 clocks after the last one's end (970 idle, opening flag, 9 symbols).
# Poll period + status read + first pop (220 each over SPI) must stay below.
# When long gaps make the read budget ask for a longer period, the host looks at
# engine 0's FIFO level between messages instead: every message has a word
# there, the first well before it ends, so from an empty FIFO about 2,300
# clocks are safe. Once there is a word, it polls the status every POLL again.
POLL = 1150


async def setup(bench):
    def prog(name):
        return assemble_file(os.path.join(HERE, name))
    await bench.flag_clr(0xFF)
    runs = EngineConfig(in_base=DATA, jmp_pin=DATA)
    await bench.setup(0, prog("runs_a.pasm"), 0, runs)
    await bench.setup(2, prog("runs_b.pasm"), 0, runs)
    await bench.setup(1, prog("check.pasm"), 0, EngineConfig(in_base=DATA, jmp_pin=DATA, out_right=True))
    await bench.start(0b111)
    await bench.run(100)


async def receive(bench, info):
    want = info["messages"]
    t_end = bench.cycles + info["clocks"]
    msgs = []
    last_good = False       # the last report was a good message
    reads = 0
    earned = 64             # host reads allowed so far (4 W + 64)

    async def pop(addr):
        nonlocal reads
        reads += 1
        return await bench.read(addr)

    async def words(k):
        """The k payload words of the frame just reported."""
        out = [await pop(FIFO0) for _ in range(min(k, 4))]
        if k > 4:
            await bench.write(BANK, 1)
            out += [await pop(FIFO2) for _ in range(min(k, 8) - 4)]
            await bench.write(BANK, 0)
        return out

    busy = False            # engine 0 holds words: a message is coming
    looks = 0
    while len(msgs) < want and bench.cycles < t_end + 20_000:
        t0 = bench.cycles
        # Each message still to come allows 20 reads or more and needs about 5
        # beyond its own bytes' share: spread the polls if there are few.
        left = want - len(msgs)
        polls = max(earned + 20 * left - 5 * left - reads - 6, 1)
        period = max(POLL, (t_end - t0) // polls)
        if period > POLL and not busy:
            looks += 1
            reads += 1
            busy = (await bench.read(LEVEL0, pop=False)) >> 8 & 7 > 0
            if not busy and looks % 8:              # (every 8th: errors without words)
                await bench.run(max(t0 + period - bench.cycles, 1))
                continue
        s = await pop(STATUS_FIFO)
        if s:
            busy = False
        if s and not s & 0x8000:                    # a good message of s bytes
            ws = await words((s + 1) // 2)
            msgs.append([b for w in ws for b in (w >> 8, w & 255)][:s])
            earned += 4 * (s + 4)
            last_good = True
            continue
        if s:                                       # an error report
            k = s & 0x1FFF                          # symbols received
            await words(k // 8 if s & 0x4000 else max(k - 1, 0) // 8)   # discard
            if s & 0x2000 and last_good:            # idle too short after that message
                msgs.pop()
            last_good = False
            continue
        # Nothing yet.
        await bench.run(max(t0 + (POLL if busy else period) - bench.cycles, 1))
    return msgs
