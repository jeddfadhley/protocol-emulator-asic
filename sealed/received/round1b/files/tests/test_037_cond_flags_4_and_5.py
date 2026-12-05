"""SKIP and guarded WAIT distinguish flags 4 and 5 in both polarities.

SPEC: isa.md 2.5 and 1 "| 8-15 | `flag n` | event flag n (0-7) is set. The flag is not cleared.
      |" "Write `!` before a condition to negate it (`!pin`, `!flag 2`, `!txdata`)."
CONFIDENCE: high
EXPECT: Each flag is exercised alone set, then alone clear. Every neighbouring flag has the
        opposite value. Two SKIPs select marker 2 if true, else 1. True WAKE gives marker 3 at
        t+6. Otherwise GPIO10 satisfies WAIT at t+13, giving marker 3 at t+14. Negated WAKE then
        gives marker 4 at t+17 for false, or after GPIO9 at t+29 for true. Pins 8–10 carry the
        marker. GPIO11 goes low after edge t-4, is captured at t-3 and satisfies the gate WAIT at
        t-1. The next instruction executes at t.
"""


async def test(bench):
    # Predicate starts True.
    await bench.write(0x60, 0x0100)  # CTRL
    program = bench.assemble("""
        wait 0 gpio 11
        skip flag 4
        set pins, 1
        skip !flag 4
        set pins, 2
        wake flag 4
        wait 0 gpio 10
        set pins, 3
        wake !flag 4
        wait 0 gpio 9
        set pins, 4
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0080)  # E0_PINMAP
    await bench.write(0x43, 0xf030)  # E0_PINCFG
    await bench.write(0x63, 0x0000)  # PIN_OUT
    await bench.write(0x61, 0x0010)  # FLAGS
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
    flags = await bench.read(0x61)
    assert flags == 0x0010, f"flags={flags:#06x}, expected 0x0010"
    await bench.stop()
    bench.set_inputs(0xffff)

    # Predicate starts False.
    await bench.write(0x60, 0x0100)  # CTRL
    await bench.write(0x42, 0x0080)  # E0_PINMAP
    await bench.write(0x43, 0xf030)  # E0_PINCFG
    await bench.write(0x63, 0x0000)  # PIN_OUT
    await bench.write(0x61, 0x00ef)  # FLAGS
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
    flags = await bench.read(0x61)
    assert flags == 0x00ef, f"flags={flags:#06x}, expected 0x00ef"
    await bench.stop()
    bench.set_inputs(0xffff)

    # Predicate starts True.
    await bench.write(0x60, 0x0100)  # CTRL
    program = bench.assemble("""
        wait 0 gpio 11
        skip flag 5
        set pins, 1
        skip !flag 5
        set pins, 2
        wake flag 5
        wait 0 gpio 10
        set pins, 3
        wake !flag 5
        wait 0 gpio 9
        set pins, 4
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0080)  # E0_PINMAP
    await bench.write(0x43, 0xf030)  # E0_PINCFG
    await bench.write(0x63, 0x0000)  # PIN_OUT
    await bench.write(0x61, 0x0020)  # FLAGS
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
    flags = await bench.read(0x61)
    assert flags == 0x0020, f"flags={flags:#06x}, expected 0x0020"
    await bench.stop()
    bench.set_inputs(0xffff)

    # Predicate starts False.
    await bench.write(0x60, 0x0100)  # CTRL
    await bench.write(0x42, 0x0080)  # E0_PINMAP
    await bench.write(0x43, 0xf030)  # E0_PINCFG
    await bench.write(0x63, 0x0000)  # PIN_OUT
    await bench.write(0x61, 0x00df)  # FLAGS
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
    flags = await bench.read(0x61)
    assert flags == 0x00df, f"flags={flags:#06x}, expected 0x00df"
    await bench.stop()
    bench.set_inputs(0xffff)
