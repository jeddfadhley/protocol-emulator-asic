"""Differential pindirs mirror the winning side-set at OUT_BASE 15.

SPEC: isa.md 1 "With `PINCFG.DIFF` set, every write an engine makes to pin `OUT_BASE` (value or
      direction, from any instruction or side-set) is also applied to pin `(OUT_BASE + 1) mod
      16`: the value inverted, the direction the same." "The mirror is taken after side-set has
      won over the instruction's own write, and it replaces any other write by that engine to the
      pair pin in the same tick."
CONFIDENCE: high
EXPECT: SET requests zeros on 15 and 0. Side-set replaces bit 15 with one, so pin 0 gets 1 in
        PIN_OE. Its physical pad goes high to low at t when the zero latch is driven. GPIO11 goes
        low after edge t-4, is captured at t-3 and satisfies the gate WAIT at t-1. The next
        instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        .side_set 1 pindirs
        wait 0 gpio 11 side 0
        set pindirs, 0 side 1
        hold: jmp hold side 1
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0fff)  # E0_PINMAP
    await bench.write(0x43, 0x06a2)  # E0_PINCFG
    await bench.write(0x63, 0x0000)  # PIN_OUT
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.clocks(530)
    rec.stop()
    expected = {
        -1: (0x0001, 0x0001),
        0: (0x0000, 0x0000),
    }
    window = {
        clock - t: (first & 0x0001, second & 0x0001)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    pin_oe = await bench.read(0x64)
    assert pin_oe == 0x8001, f"pin_oe={pin_oe:#06x}, expected 0x8001"
    drive.remove()
