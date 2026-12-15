"""The first instruction after a delay uses the updated E0_SHIFT.

SPEC: isa.md 2.1, 2.4 and 3 "If the delay counter is non-zero it decrements, and nothing else
      happens." "Writing n bits at base b sets pin `(b + k) mod 16` to bit k of the value."
CONFIDENCE: high
EXPECT: NOP [3] at t gives three delay ticks. Write E0_SHIFT=0x0002 at t+2. At t+4 OUT takes the
        low bit of 0001, driving pin 8 high. GPIO11 goes low after edge t-4, is captured at t-3
        and satisfies the gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        mov osr, x
        wait 0 gpio 11
        nop [3]
        out pins, 1
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0088)  # E0_PINMAP
    await bench.write(0x43, 0x0010)  # E0_PINCFG
    await bench.write(0x49, 0x0001)  # E0_X
    await bench.write(0x44, 0x0000)  # E0_SHIFT
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 2, 0x44, 0x0002)  # E0_SHIFT
    await bench.clocks(10)
    rec.stop()
    expected = {
        0: (0x0000, 0x0000),
        2: (0x0000, 0x0000),
        3: (0x0000, 0x0000),
        4: (0x0100, 0x0100),
    }
    window = {
        clock - t: (first & 0x0100, second & 0x0100)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    e0_shift = await bench.read(0x44)
    assert e0_shift == 0x0002, f"e0_shift={e0_shift:#06x}, expected 0x0002"
    drive.remove()
