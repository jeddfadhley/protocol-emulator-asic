"""SKIP and guarded WAIT evaluate xneg and its negation consistently.

SPEC: isa.md 2.5 and 1 "| 2 | `xneg` | X bit 15 is 1 (X is negative, as a signed number) |"
      "Write `!` before a condition to negate it (`!pin`, `!flag 2`, `!txdata`)."
CONFIDENCE: high
EXPECT: 8000 has bit 15 set and 7FFF clears it. Two SKIPs select marker 2 if true, else 1. True
        WAKE gives marker 3 at t+6. Otherwise GPIO10 satisfies WAIT at t+13, giving marker 3 at
        t+14. Negated WAKE then gives marker 4 at t+17 for false, or after GPIO9 at t+29 for
        true. Pins 8–10 carry the marker. GPIO11 goes low after edge t-4, is captured at t-3 and
        satisfies the gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    # Predicate starts True.
    await bench.write(0x60, 0x0100)  # CTRL
    program = bench.assemble("""
        wait 0 gpio 11
        skip xneg
        set pins, 1
        skip !xneg
        set pins, 2
        wake xneg
        wait 0 gpio 10
        set pins, 3
        wake !xneg
        wait 0 gpio 9
        set pins, 4
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0080)  # E0_PINMAP
    await bench.write(0x43, 0xf030)  # E0_PINCFG
    await bench.write(0x63, 0x0000)  # PIN_OUT
    await bench.write(0x49, 0x8000)  # E0_X
    bench.set_inputs(0xffff)
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    t = bench.now + 512
    def drive_inputs(clock, pins):
        value = 0xffff
        if clock >= t - 4:
            value &= ~(1 << 11)
        if clock >= t + 10:
            value &= ~(1 << 10)
        if clock >= t + 25:
            value &= ~(1 << 9)
        return value

    drive = bench.on_clock(drive_inputs)
    await bench.clocks(550)
    drive.remove()
    rec.stop()
    expected = {
        -1: (0x0000, 0x0000),
        1: (0x0000, 0x0000),
        3: (0x0200, 0x0200),
        5: (0x0200, 0x0200),
        6: (0x0300, 0x0300),
        13: (0x0300, 0x0300),
        14: (0x0300, 0x0300),
        17: (0x0300, 0x0300),
        28: (0x0300, 0x0300),
        29: (0x0400, 0x0400),
    }
    window = {
        clock - t: (first & 0x0700, second & 0x0700)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    await bench.stop()
    bench.set_inputs(0xffff)

    # Predicate starts False.
    await bench.write(0x60, 0x0100)  # CTRL
    await bench.write(0x42, 0x0080)  # E0_PINMAP
    await bench.write(0x43, 0xf030)  # E0_PINCFG
    await bench.write(0x63, 0x0000)  # PIN_OUT
    await bench.write(0x49, 0x7fff)  # E0_X
    bench.set_inputs(0xffff)
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    t = bench.now + 512
    def drive_inputs(clock, pins):
        value = 0xffff
        if clock >= t - 4:
            value &= ~(1 << 11)
        if clock >= t + 10:
            value &= ~(1 << 10)
        if clock >= t + 25:
            value &= ~(1 << 9)
        return value

    drive = bench.on_clock(drive_inputs)
    await bench.clocks(550)
    drive.remove()
    rec.stop()
    expected = {
        -1: (0x0000, 0x0000),
        1: (0x0100, 0x0100),
        3: (0x0100, 0x0100),
        5: (0x0100, 0x0100),
        6: (0x0100, 0x0100),
        13: (0x0100, 0x0100),
        14: (0x0300, 0x0300),
        17: (0x0400, 0x0400),
        28: (0x0400, 0x0400),
        29: (0x0400, 0x0400),
    }
    window = {
        clock - t: (first & 0x0700, second & 0x0700)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    await bench.stop()
    bench.set_inputs(0xffff)
