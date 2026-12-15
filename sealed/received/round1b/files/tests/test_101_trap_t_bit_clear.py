"""An untimed flag WAIT outlasts a short TIMEOUT and keeps its completion delay.

SPEC: isa.md 2.2 and 3 "A WAIT with the `T` bit set gives up after a bounded time." "Both engines
      evaluate their instructions with the flags as they were before the clock, so engine 1 does
      not see a flag that engine 0 changes in the same clock."
CONFIDENCE: high
EXPECT: TIMEOUT=2. Host sets flag 1 at t+12. WAIT first sees it at t+13, clears it and spends
        t+14..17 in delay. Marker rises at t+18. TIMED_OUT stays clear. GPIO11 goes low after
        edge t-4, is captured at t-3 and satisfies the gate WAIT at t-1. The next instruction
        executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        wait 1 flag 1 [4]
        set pins, 1
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0080)  # E0_PINMAP
    await bench.write(0x43, 0x0010)  # E0_PINCFG
    await bench.write(0x45, 0x0002)  # E0_TIMEOUT
    await bench.write(0x46, 0x0003)  # E0_TRAP
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 12, 0x6c, 0x0002)  # FLAG_SET
    await bench.clocks(20)
    rec.stop()
    expected = {
        2: (0x0000, 0x0000),
        12: (0x0000, 0x0000),
        17: (0x0000, 0x0000),
        18: (0x0100, 0x0100),
    }
    window = {
        clock - t: (first & 0x0100, second & 0x0100)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    flags = await bench.read(0x61)
    assert flags == 0x0000, f"flags={flags:#06x}, expected 0x0000"
    e0_status = (await bench.read(0x4d)) & 0x1000
    assert e0_status == 0x0000, f"e0_status={e0_status:#06x}, expected 0x0000"
    drive.remove()
