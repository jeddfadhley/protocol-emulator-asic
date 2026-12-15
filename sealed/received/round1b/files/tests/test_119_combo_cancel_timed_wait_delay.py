"""A cancelled false timed WAIT drives side-set for its full duration and cannot trap.

SPEC: isa.md 2.5 and 2.1 "**`skip cond`** (SET destination 6): when the condition holds, the next
      instruction is **cancelled**: it does nothing (no jump, no register, pin, FIFO or flag
      change, and a cancelled WAIT does not wait), but it still takes its `1 + delay` ticks and
      still drives its side-set."
CONFIDENCE: high
EXPECT: Equal X,Y at t cancel the next WAIT. Flag 6 is clear and TIMEOUT zero, so the same live
        WAIT would trap immediately. Side-set pin 9 goes high at t+1 and stays high through t+4.
        Marker pin 8 rises at t+5, with TIMED_OUT clear and PC 4. GPIO11 goes low after edge t-4,
        is captured at t-3 and satisfies the gate WAIT at t-1. The next instruction executes at
        t.
"""


async def test(bench):
    program = bench.assemble("""
        .side_set 1
        wait 0 gpio 11 side 0
        skip x==y side 0
        wait 1 flag 6 timeout side 1 [3]
        set pins, 1 side 0
        hold: jmp hold side 0
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0980)  # E0_PINMAP
    await bench.write(0x43, 0x0090)  # E0_PINCFG
    await bench.write(0x45, 0x0000)  # E0_TIMEOUT
    await bench.write(0x46, 0x0004)  # E0_TRAP
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.clocks(530)
    rec.stop()
    expected = {
        0: (0x0000, 0x0000),
        1: (0x0200, 0x0200),
        2: (0x0200, 0x0200),
        3: (0x0200, 0x0200),
        4: (0x0200, 0x0200),
        5: (0x0100, 0x0100),
    }
    window = {
        clock - t: (first & 0x0300, second & 0x0300)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    e0_status = (await bench.read(0x4d)) & 0xffff
    assert e0_status == 0x0004, f"e0_status={e0_status:#06x}, expected 0x0004"
    drive.remove()
