"""The higher-priority engine determines pad phase on overlapping writes with a partly masked late MOV.

SPEC: isa.md 1 and 3 "When two writes to a pin meet in one clock, the one that wins the value
      also sets the flag." "Across engines, engine 1 wins over engine 0, and a host write to
      `PIN_OUT`/`PIN_OE` wins over both."
CONFIDENCE: high
EXPECT: The higher-priority clear wins bit 8. Only bit 9 rises at t+0.5, and
        PIN_LATE=PIN_OUT=0200. GPIO11 goes low after edge t-4, is captured at t-3 and satisfies
        the gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        mov pins, x late
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    program = bench.assemble("""
        wait 0 gpio 11
        set pins, 0
        hold: jmp hold
    """)
    await bench.load(1, program.code, origin=0)
    await bench.write(0x51, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0088)  # E0_PINMAP
    await bench.write(0x52, 0x0088)  # E1_PINMAP
    await bench.write(0x43, 0x0012)  # E0_PINCFG
    await bench.write(0x53, 0x0012)  # E1_PINCFG
    await bench.write(0x49, 0x0003)  # E0_X
    await bench.write(0x59, 0x0003)  # E1_X
    await bench.start(3)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.clocks(530)
    rec.stop()
    expected = {
        -1: (0x0000, 0x0000),
        0: (0x0000, 0x0200),
    }
    window = {
        clock - t: (first & 0x0300, second & 0x0300)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    pin_late = await bench.read(0x6f)
    assert pin_late == 0x0200, f"pin_late={pin_late:#06x}, expected 0x0200"
    pin_out = await bench.read(0x63)
    assert pin_out == 0x0200, f"pin_out={pin_out:#06x}, expected 0x0200"
    drive.remove()
