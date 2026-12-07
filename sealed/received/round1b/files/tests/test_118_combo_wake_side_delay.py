"""A WAKE survives its delay and repeated WAIT stalls, with independent side-set and WAIT delay.

SPEC: isa.md 2.5 and 2.1 "The armed condition is dropped when the next instruction completes or
      traps, and by restart; a stalled WAIT keeps it." "**Side-set** pins are written on every
      tick on which the instruction is evaluated, including stalled ticks."
CONFIDENCE: high
EXPECT: WAKE at t drives side pin 9 high for 3 ticks. WAIT first evaluates at t+3 (side low).
        Flag 3 written t+5 wakes it at t+6. After three delay ticks, marker and side rise
        together at t+10. Flag 3 remains set, with no timeout. GPIO11 goes low after edge t-4, is
        captured at t-3 and satisfies the gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        .side_set 1
        wait 0 gpio 11 side 0
        wake flag 3 side 1 [2]
        wait 1 flag 4 timeout side 0 [3]
        set pins, 1 side 1
        hold: jmp hold side 1
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0980)  # E0_PINMAP
    await bench.write(0x43, 0x0090)  # E0_PINCFG
    await bench.write(0x45, 0x000c)  # E0_TIMEOUT
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 5, 0x6c, 0x0008)  # FLAG_SET
    await bench.clocks(14)
    rec.stop()
    expected = {
        -1: (0x0000, 0x0000),
        0: (0x0200, 0x0200),
        2: (0x0200, 0x0200),
        3: (0x0000, 0x0000),
        6: (0x0000, 0x0000),
        9: (0x0000, 0x0000),
        10: (0x0300, 0x0300),
    }
    window = {
        clock - t: (first & 0x0300, second & 0x0300)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    flags = await bench.read(0x61)
    assert flags == 0x0008, f"flags={flags:#06x}, expected 0x0008"
    e0_status = (await bench.read(0x4d)) & 0x1000
    assert e0_status == 0x0000, f"e0_status={e0_status:#06x}, expected 0x0000"
    drive.remove()
