"""WEAVE-8 receiver (task f13b) for Chronium.

The firmware (weave8_rx.pasm, engine 0) does all of the receiving: it finds
the CLK edges, samples DAT at each, frames by the header, de-interleaves,
corrects and checks every [8,4,4] codeword (with a decode table it builds
itself in packet RAM before it starts), assembles each byte as
16 * hi + lo, and checks the frame's end and the gap after it. Its RX DMA
channel copies every word it pushes into packet RAM, so the host does
nothing while the signal plays.

Words per frame (firmware): N-1, then the N bytes, then a trailer 0x8000
(good) or 0xC000 (error). A header word 0xC000 is an uncorrectable header.
The host reads the words once the signal is over and splits them into
messages; a frame the firmware marked bad is reported as a problem.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import (A_CTRL, A_DMA0_ADDR, A_DMA0_COUNT, A_FLAGS, A_RAM_ADDR,
                        A_RAM_DATA)

HERE = os.path.dirname(os.path.abspath(__file__))
PROG = os.path.join(HERE, "weave8_rx.pasm")

A_MAC_CTRL = 0x7A
A_PC0 = 0x76
OUT_BASE = 256            # packet RAM word where the RX DMA starts writing
TIMEOUT = 66              # stalled evaluations before a CLK wait traps (see NOTES.md)
OK, BAD = 0x8000, 0xC000


class WeaveError(Exception):
    """The capture is invalid (TASK.md, "Errors")."""


async def setup(bench):
    prog = assemble_file(PROG)
    cfg = EngineConfig(clkdiv=0, in_base=9, timeout=TIMEOUT)
    await bench.write(A_CTRL, 0)                      # engines off
    await bench.write(A_MAC_CTRL, 1 << 2 | 0)         # MAC on, owned by engine 0
    await bench.apply(load_writes(0, prog, 0))
    await bench.apply(config_writes(0, prog, 0, cfg))
    await bench.write(A_FLAGS, 0)
    await bench.write(A_DMA0_ADDR, OUT_BASE | 1 << 15)  # RX: FIFO -> packet RAM
    await bench.write(A_DMA0_COUNT, 0x7FF)              # never runs out
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    # the firmware builds its decode table, then waits for the first frame
    wait_at = prog.labels["frame"] + 1
    for _ in range(400):
        await bench.run(500)
        if await bench.read(A_PC0, pop=False) == wait_at:
            return
    raise RuntimeError("firmware did not reach its first wait")


async def receive(bench, info):
    await bench.run(info["clocks"] + 2000)            # the signal, then margin
    end = (await bench.read(A_DMA0_ADDR, pop=False)) & 1023
    n = (end - OUT_BASE) & 1023
    words = []
    if n:
        await bench.write(A_RAM_ADDR, OUT_BASE)
        words = [await bench.read(A_RAM_DATA) for _ in range(n)]
    msgs, problems, i = [], [], 0
    while i < len(words):
        head = words[i]
        i += 1
        if head & 0x8000:
            problems.append(f"frame {len(msgs) + len(problems)}: uncorrectable header")
            continue
        body = []
        while i < len(words) and not words[i] & 0x8000:
            body.append(words[i])
            i += 1
        trailer = words[i] if i < len(words) else None
        i += 1
        if trailer != OK or len(body) != head + 1:
            problems.append(f"frame {len(msgs) + len(problems)}: firmware reported an error")
            continue
        msgs.append(body)
    if problems:
        raise WeaveError("; ".join(problems))
    return msgs
