"""A flag becoming visible on the deadline completes the WAIT normally.

SPEC: isa.md 2.2 and 3 "On a stall tick where the counter equals `TIMEOUT`, the engine jumps to
      `TRAP` (relative address) with no delay, and sets the sticky `TIMED_OUT` status bit." "When
      pol = 1, the flag is cleared as the wait completes."
CONFIDENCE: high
EXPECT: At t+4 the counter equals 4, but the flag written at t+3 now satisfies WAIT. Normal
        marker 1 appears at t+5, the flag clears and TIMED_OUT stays clear. GPIO11 goes low after
        edge t-4, is captured at t-3 and satisfies the gate WAIT at t-1. The next instruction
        executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        wait 1 flag 0 timeout
        set pins, 1
        hold: jmp hold
        handler: set pins, 2
        jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x45, 0x0004)  # E0_TIMEOUT
    await bench.write(0x46, 0x0004)  # E0_TRAP
    await bench.write(0x42, 0x0080)  # E0_PINMAP
    await bench.write(0x43, 0x0020)  # E0_PINCFG
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 3, 0x6c, 0x0001)  # FLAG_SET
    await bench.clocks(12)
    rec.stop()
    expected = {
        4: (0x0000, 0x0000),
        5: (0x0100, 0x0100),
    }
    window = {
        clock - t: (first & 0x0300, second & 0x0300)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    e0_status = (await bench.read(0x4d)) & 0x1000
    assert e0_status == 0x0000, f"e0_status={e0_status:#06x}, expected 0x0000"
    flags = await bench.read(0x61)
    assert flags == 0x0000, f"flags={flags:#06x}, expected 0x0000"
    drive.remove()
