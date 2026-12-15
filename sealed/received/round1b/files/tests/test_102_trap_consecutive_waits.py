"""Completing a partially spent WAIT gives the immediately following WAIT a fresh budget.

SPEC: isa.md 2.2 "The counter and the edge-armed bit clear whenever any instruction completes."
      "The trap therefore fires on evaluation number `TIMEOUT + 1`."
CONFIDENCE: high
EXPECT: First WAIT stalls t..t+2, then sees the host flag and completes at t+3. Second WAIT first
        evaluates at t+4 and traps on its fifth evaluation, t+8. Handler emits 5 at t+9, with no
        earlier marker. GPIO11 goes low after edge t-4, is captured at t-3 and satisfies the gate
        WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        wait 1 flag 2 timeout
        wait 1 flag 3 timeout
        set pins, 2
        hold: jmp hold
        handler: set pins, 5
        jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0080)  # E0_PINMAP
    await bench.write(0x43, 0x0030)  # E0_PINCFG
    await bench.write(0x45, 0x0004)  # E0_TIMEOUT
    await bench.write(0x46, 0x0005)  # E0_TRAP
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 2, 0x6c, 0x0004)  # FLAG_SET
    await bench.clocks(16)
    rec.stop()
    expected = {
        3: (0x0000, 0x0000),
        7: (0x0000, 0x0000),
        8: (0x0000, 0x0000),
        9: (0x0500, 0x0500),
    }
    window = {
        clock - t: (first & 0x0700, second & 0x0700)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    e0_status = (await bench.read(0x4d)) & 0x981f
    assert e0_status == 0x1004, f"e0_status={e0_status:#06x}, expected 0x1004"
    flags = await bench.read(0x61)
    assert flags == 0x0000, f"flags={flags:#06x}, expected 0x0000"
    drive.remove()
