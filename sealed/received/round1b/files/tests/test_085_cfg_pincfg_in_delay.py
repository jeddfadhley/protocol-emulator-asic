"""The first instruction after a delay uses the updated E0_PINCFG.

SPEC: isa.md 2.1, 2.4 and 3 "If the delay counter is non-zero it decrements, and nothing else
      happens." "Writing n bits at base b sets pin `(b + k) mod 16` to bit k of the value."
CONFIDENCE: high
EXPECT: NOP [3] at t gives three delay ticks. Write E0_PINCFG=0x0030 at t+2. At t+4 SET drives
        three bits (8–10) high. GPIO11 goes low after edge t-4, is captured at t-3 and satisfies
        the gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        nop [3]
        set pins, 7
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0088)  # E0_PINMAP
    await bench.write(0x43, 0x0010)  # E0_PINCFG
    await bench.write(0x49, 0x0001)  # E0_X
    await bench.write(0x43, 0x0010)  # E0_PINCFG
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 2, 0x43, 0x0030)  # E0_PINCFG
    await bench.clocks(10)
    rec.stop()
    expected = {
        0: (0x0000, 0x0000),
        2: (0x0000, 0x0000),
        3: (0x0000, 0x0000),
        4: (0x0700, 0x0700),
    }
    window = {
        clock - t: (first & 0x0700, second & 0x0700)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    e0_pincfg = await bench.read(0x43)
    assert e0_pincfg == 0x0030, f"e0_pincfg={e0_pincfg:#06x}, expected 0x0030"
    drive.remove()
