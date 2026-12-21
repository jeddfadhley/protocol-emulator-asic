"""Chronium Change Portrait receiver."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
END = 1 << 0
DONE = 1 << 6
ERROR = 1 << 7
_write_lead = 0


async def setup(bench):
    global _write_lead
    for i, (name, timeout) in enumerate((
        ("portrait", 500), ("rate", 3000), ("guard", 0)
    )):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        cfg = EngineConfig(in_base=8, jmp_pin=8, timeout=timeout)
        await bench.setup(i, program, 0, cfg)
    await bench.write(0x7A, 4)  # enable MAC with engine 0 as owner

    # Measure bus call lengths for scheduling the end-of-input strobe.
    # With the 1-clock write / 3-clock read API (plus any common
    # pre-delay), writes land on their last clock. On SPI the write
    # can't land until the 24th rising edge, at least 23 periods in.
    t = bench.cycles
    await bench.flag_clr(0xff)
    w = bench.cycles - t
    t = bench.cycles
    await bench.flags()
    read_clocks = bench.cycles - t
    _write_lead = w - 1 if read_clocks == w + 2 else min(w - 1, 23 * 8)
    await bench.start(7)


async def receive(bench, info):
    # The runner includes the lead-in in clocks. Allow one playback
    # clock and two synchronizer clocks. The flag becomes visible one
    # tick after the write, at or after the first excluded sample.
    await bench.run(max(0, info["clocks"] + 2 - _write_lead))
    await bench.flag_set(END)
    for _ in range(60):
        await bench.run(20000)
        flags = await bench.flags()
        if flags & ERROR:
            return []
        if flags & DONE:
            count = await bench.pop(0)
            words = await bench.ram_read(0, count)
            return [{"earlier": word & 15, "later": (word >> 4) & 15}
                    for word in words]
    raise TimeoutError("receiver did not finish")
