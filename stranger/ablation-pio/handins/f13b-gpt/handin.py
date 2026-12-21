"""WEAVE-8. The host buffers the frames and transposes their bit planes."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_BANK, R_Y, engine_base


HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    capture = assemble_file(os.path.join(HERE, "capture.pasm"))
    decode = assemble_file(os.path.join(HERE, "decode.pasm"))
    check = assemble_file(os.path.join(HERE, "check.pasm"))
    await bench.setup(0, capture, 0, EngineConfig(
        in_base=9, jmp_pin=8, autopush=True, push_thresh=8))
    await bench.setup(1, decode, 0, EngineConfig(
        out_base=15, jmp_pin=15, pull_thresh=4, autopush=True, push_thresh=8))
    await bench.setup(2, check, 0, EngineConfig(
        in_base=15, set_base=15, set_count=1, jmp_pin=8, y=5,
        out_right=True, pull_thresh=4))
    await bench.start(0b101)


async def _capture(bench, info):
    # A pop returns zero on an empty FIFO. All real records have a marker
    # bit. Leave room for several final pops after the end of playback.
    deadline = bench.cycles + info["clocks"] + 4000
    await bench.run(2000)
    frames = []
    octets = bytearray()
    # After nonempty pops and decoder reads, the budget for empty
    # probes is 62 + 12 per frame + 1 per payload byte. Initially
    # credit only the guaranteed one byte per frame.
    probes = 62 + 13 * info["messages"]
    while len(frames) < info["messages"] and bench.cycles < deadline:
        t = bench.cycles
        word = await bench.pop(0)
        if not word:
            probes -= 1
            if probes == 0:
                return None
        elif word >= 0xff00:
            if not octets:
                return None
            frames.append((octets, word))
            octets = bytearray()
        else:
            octets.append(word & 255)
            if len(octets) > 3 and len(octets) % 2:
                probes += 1
        # Keep the polling periods the same on the fast and SPI benches.
        period = 240 if word else 750
        await bench.run(max(0, period - (bench.cycles - t)))
    return frames if len(frames) == info["messages"] else None


async def _start_decoder(bench):
    # Restart keeps X and Y. Engine 0 is waiting with X=11, which
    # selects length verification. Y=3 selects decoding on engine 2.
    await bench.write(A_BANK, 1)
    await bench.write(engine_base(2) + R_Y, 3)
    await bench.write(A_BANK, 0)
    await bench.start(0b111, loopback=True)
    await bench.run(20)
    await bench.flag_clr(1 << 2)  # discard the startup acknowledgement


async def _byte(bench, pair):
    await bench.push(1, pair)
    await bench.run(240)  # two bounded nibble passes, no other TX queued
    result = await bench.pop(1)
    if result & 256:
        return result & 255
    return None


async def receive(bench, info):
    if not info["messages"]:
        return []
    frames = await _capture(bench, info)
    if frames is None or (await bench.flags()) & (1 << 4):
        return []
    await _start_decoder(bench)

    messages = []
    for octets, count in frames:
        # Prefix a zero codeword to use the same two-nibble hardware path.
        length_code = await _byte(bench, octets[0])
        if length_code is None:
            return []
        # Route the measured pair count and the corrected length field
        # to the comparison loop in capture.pasm.
        await bench.push(0, count)
        await bench.push(0, length_code << 11)
        await bench.run(10)
        if (await bench.flags()) & ((1 << 3) | (1 << 4)):
            return []
        bits = "".join(f"{b:08b}" for b in octets[1:])
        columns = 2 * (length_code + 1)
        message = []
        for i in range(0, columns, 2):
            # Host help: gather the two encoded columns for this byte.
            pair = int(bits[i::columns] + bits[i + 1::columns], 2)
            byte = await _byte(bench, pair)
            if byte is None:
                return []
            message.append(byte)
        messages.append(message)
    if (await bench.flags()) & (1 << 3):
        return []
    return messages
