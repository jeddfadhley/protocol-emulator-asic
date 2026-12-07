"""A falling edge WAIT with TIMEOUT 2 reaches the relocated handler on schedule.

SPEC: isa.md 2.2 and 3 "On a stall tick where the counter equals `TIMEOUT`, the engine jumps to
      `TRAP` (relative address) with no delay, and sets the sticky `TIMED_OUT` status bit." "The
      trap therefore fires on evaluation number `TIMEOUT + 1`."
CONFIDENCE: high
EXPECT: The gate finishes at t-1. WAIT at relative PC 1 first evaluates at t and stays false.
        Load at t+2 sees PC 1, STALLED set, sticky clear. Trap is evaluation 3. Its [7] delay is
        discarded, so physical address 24 (origin 20 + 4) emits marker 5 at t+3. Sticky persists
        at park PC 3. GPIO11 goes low after edge t-4, is captured at t-3 and satisfies the gate
        WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        wait 0 edge 1 timeout [7]
        set pins, 2
        park: jmp park
        handler: set pins, 5
        jmp park
    """)
    await bench.load(0, program.code, origin=20)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 5)
    await bench.write(0x42, 0xe080)  # E0_PINMAP
    await bench.write(0x43, 0x0030)  # E0_PINCFG
    await bench.write(0x45, 0x0002)  # E0_TIMEOUT
    await bench.write(0x46, 0x0004)  # E0_TRAP
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    before_trap = await bench.read_at(t + 2, 0x4d)
    assert before_trap == 0x0801, f"before_trap={before_trap:#06x}, expected 0x0801"
    rec.stop()
    expected = {
        -1: (0x0000, 0x0000),
        2: (0x0000, 0x0000),
        3: (0x0500, 0x0500),
    }
    window = {
        clock - t: (first & 0x0700, second & 0x0700)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    e0_status = (await bench.read(0x4d)) & 0x981f
    assert e0_status == 0x1003, f"e0_status={e0_status:#06x}, expected 0x1003"
    drive.remove()
