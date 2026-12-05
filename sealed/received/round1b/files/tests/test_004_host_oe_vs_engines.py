"""PIN_OE resolves a simultaneous two-engine pin update.

SPEC: isa.md 3, Pin writes and 1 "Across engines, engine 1 wins over engine 0, and a host write
      to `PIN_OUT`/`PIN_OE` wins over both."
CONFIDENCE: high
EXPECT: E0 and E1 execute at t, affecting pins 0–1. Apply their writes in order, then host
        PIN_OE=0x004. Latch goes from 0x000 to 0x004. All three low pads initially pull high.
        Enabling only pin 2 makes them 011. GPIO11 goes low after edge t-4, is captured at t-3
        and satisfies the gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        set pindirs, 3
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    program = bench.assemble("""
        wait 0 gpio 11
        set pindirs, 1
        hold: jmp hold
    """)
    await bench.load(1, program.code, origin=0)
    await bench.write(0x51, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0000)  # E0_PINMAP
    await bench.write(0x43, 0x0020)  # E0_PINCFG
    await bench.write(0x52, 0x0000)  # E1_PINMAP
    await bench.write(0x53, 0x0010)  # E1_PINCFG
    await bench.write(0x64, 0x0000)  # PIN_OE
    await bench.start(3)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 0, 0x64, 0x0004)  # PIN_OE
    await bench.clocks(5)
    rec.stop()
    expected = {
        -1: (0x0007, 0x0007),
        0: (0x0003, 0x0003),
    }
    window = {
        clock - t: (first & 0x0007, second & 0x0007)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    pin_oe = await bench.read(0x64)
    assert pin_oe == 0x0004, f"pin_oe={pin_oe:#06x}, expected 0x0004"
    drive.remove()
