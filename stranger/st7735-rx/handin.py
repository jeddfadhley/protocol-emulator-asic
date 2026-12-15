"""ST7735 4-line serial receiver (write direction) on Chronium.

Engine 0 (st7735_data.pasm) takes every bit SDA shows at a rising SCL edge
and packs the byte stream, two bytes per word, MSB first; DMA channel 0
streams the words into the packet RAM as a ring.
Engine 1 (st7735_frame.pasm) counts SCL rises and, at the first rise of
each CSX-low frame, pushes the bit position where that frame starts;
DMA channel 1 puts these words in a small report area of the RAM.
The host only copies the words out, splits the byte stream at the
positions engine 1 gives (position >> 3), and takes the first byte of each
frame as "cmd" and the rest as "params".
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.host import ext_writes, start_writes

HERE = os.path.dirname(os.path.abspath(__file__))

RAM_ADDR, RAM_DATA = 0x68, 0x69
DMA0_ADDR, DMA0_COUNT, DMA1_ADDR, DMA1_COUNT = 0x72, 0x73, 0x74, 0x75
E0, E1 = 0x40, 0x50
R_Y, R_ISR = 0x0A, 0x0B
RX = 0x8000
REP_COUNT0 = 2000          # DMA1 COUNT at the start: reports so far = 2000 - COUNT
REP_SLOTS = 16             # size of a report area
MARGIN = 420               # move the report area when ch0 gets this close
CAP = 48                   # data words read per pass
IDLE = 800                 # clocks between passes


async def setup(bench):
    p0 = assemble_file(os.path.join(HERE, "st7735_data.pasm"))
    p1 = assemble_file(os.path.join(HERE, "st7735_frame.pasm"))
    c0 = EngineConfig(in_base=14, autopush=True, push_thresh=16, x=1)
    c1 = EngineConfig(in_base=14, autopush=True, push_thresh=16, x=1, y=0, crc_init=2)
    w = load_writes(0, p0) + config_writes(0, p0, 0, c0)
    w += load_writes(1, p1) + config_writes(1, p1, 0, c1)
    # line decoders on, BITINC 0: they never deliver, so pins 12-14 (the
    # host SPI pins) read as a constant 0 in both engines' jump addresses
    for e in (0, 1):
        w += ext_writes(e, {0: 8})            # RX_PIN 8, EN 0 first
        w += ext_writes(e, {1: 0, 2: 0})      # BITINC 0, SAMPLE 0
        w += ext_writes(e, {0: 8 | 1 << 4})   # EN
    w += [(DMA0_ADDR, 0 | RX), (DMA0_COUNT, 0x7FF),            # ring, forever
          (DMA1_ADDR, (1024 - REP_SLOTS) | RX), (DMA1_COUNT, REP_COUNT0)]
    w += start_writes(0b11)
    await bench.apply(w)


async def receive(bench, info):
    t_end = bench.cycles + info["clocks"]
    st = {"w_abs": 0, "a0": 0, "r_abs": 0, "rep_base": 1024 - REP_SLOTS, "rep_first": 0}
    data, reps = [], []

    async def ram(addr, n):
        return list(await bench.ram_read(addr % 1024, n)) if n else []

    async def poll0():
        a = (await bench.read(DMA0_ADDR, pop=False)) & 1023
        st["w_abs"] += (a - st["a0"]) % 1024
        st["a0"] = a

    async def total_reports():
        return REP_COUNT0 - ((await bench.read(DMA1_COUNT, pop=False)) & 0x7FF)

    async def fetch_reports(upto):
        n = upto - len(reps)
        if n > 0:
            off = len(reps) - st["rep_first"]
            reps.extend(await ram(st["rep_base"] + off, n))

    async def move_reports():
        # the report area is the 16 words just behind what the host has read
        new = (st["r_abs"] - REP_SLOTS) % 1024
        await bench.write(DMA1_ADDR, new | RX)
        while True:                      # a consistent (COUNT, ADDR) pair
            c1 = await total_reports()
            a = (await bench.read(DMA1_ADDR, pop=False)) & 1023
            c2 = await total_reports()
            if c1 == c2:
                break
        moved = (a - new) % 1024         # reports that went to the new area
        await fetch_reports(c1 - moved)  # the rest are in the old area
        st["rep_base"], st["rep_first"] = new, c1 - moved

    async def one_pass(final):
        await poll0()
        if not final and (st["rep_base"] - st["w_abs"]) % 1024 < MARGIN:
            await move_reports()        # before channel 0 can reach the report area
        n = st["w_abs"] - st["r_abs"]
        if not final:
            n = min(n, CAP) if n >= 4 else 0    # fewer RAM_ADDR writes
        if n > 0:
            data.extend(await ram(st["r_abs"], n))
            st["r_abs"] += n
        await fetch_reports(await total_reports())
        return st["w_abs"] - st["r_abs"]

    while bench.cycles < t_end + 300:
        if await one_pass(False) < CAP:     # no backlog: wait a little
            await bench.run(IDLE)
    await one_pass(True)
    await one_pass(True)

    bits = await bench.read(E1 + R_Y, pop=False)
    total = bits >> 3                       # bytes in the stream
    stream = []
    for wd in data:
        stream += [wd >> 8 & 0xFF, wd & 0xFF]
    stream = stream[:total]
    if len(stream) < total:                 # an odd last byte is still in engine 0's ISR
        stream.append((await bench.read(E0 + R_ISR, pop=False)) & 0xFF)
    starts = [r >> 3 for r in reps] + [total]
    msgs = []
    for a, b in zip(starts, starts[1:]):
        if b > a:
            msgs.append({"cmd": stream[a], "params": stream[a + 1:b]})
    return msgs

