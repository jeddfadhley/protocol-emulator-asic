"""A timed WAIT uses E0_TIMEOUT changed during an earlier stall.

SPEC: isa.md 2.1 and 2.2 "A stalled instruction runs again on the next tick." "On a stall tick
      where the counter equals `TIMEOUT`, the engine jumps to `TRAP` (relative address) with no
      delay, and sets the sticky `TIMED_OUT` status bit."
CONFIDENCE: low [live register versus a value retained on WAIT entry, see NOTES.md]
EXPECT: WAIT starts at t with counter zero. E0_TIMEOUT changes at t+3, away from the deadline. At
        evaluation 9 (t+8) counter 8 traps to relative 5. At t+9 that handler emits 5. Sticky
        timeout remains at parked PC 2. GPIO11 goes low after edge t-4, is captured at t-3 and
        satisfies the gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        wait 1 flag 0 timeout
        hold: jmp hold
        old: set pins, 3
        jmp hold
        new: set pins, 5
        jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x45, 0x001e)  # E0_TIMEOUT
    await bench.write(0x46, 0x0005)  # E0_TRAP
    await bench.write(0x42, 0x0080)  # E0_PINMAP
    await bench.write(0x43, 0x0030)  # E0_PINCFG
    await bench.start(1)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    rec = bench.record(half=True)
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 3, 0x45, 0x0008)  # E0_TIMEOUT
    await bench.clocks(20)
    rec.stop()
    expected = {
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
    assert e0_status == 0x1002, f"e0_status={e0_status:#06x}, expected 0x1002"
    drive.remove()
