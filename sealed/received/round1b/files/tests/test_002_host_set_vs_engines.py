"""PIN_SET resolves a simultaneous two-engine pin update.

SPEC: isa.md 3, Pin writes and 1 "Across engines, engine 1 wins over engine 0, and a host write
      to `PIN_OUT`/`PIN_OE` wins over both." "Any other value write to that pin clears that, even
      one of the same value: a non-late engine write, a host write to `PIN_OUT`, or
      `PIN_SET`/`PIN_CLR` with that pin's bit set."
CONFIDENCE: low [concurrent masked host write, see NOTES.md]
EXPECT: E0 and E1 execute at t, affecting pins 8–9. Apply their writes in order, then host
        PIN_SET=0x500. Latch goes from 0x300 to 0x500. Both halves of the pad sample show the
        winning bits. GPIO11 goes low after edge t-4, is captured at t-3 and satisfies the gate
        WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        set pins, 0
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
    await bench.write(0x42, 0x0880)  # E0_PINMAP
    await bench.write(0x43, 0x0020)  # E0_PINCFG
    await bench.write(0x52, 0x0080)  # E1_PINMAP
    await bench.write(0x53, 0x0010)  # E1_PINCFG
    await bench.write(0x63, 0x0300)  # PIN_OUT
    await bench.start(3)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 0, 0x66, 0x0500)  # PIN_SET
    await bench.clocks(5)
    rec.stop()
    expected = {
        -1: (0x0300, 0x0300),
        0: (0x0500, 0x0500),
    }
    window = {
        clock - t: (first & 0x0700, second & 0x0700)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    pin_out = await bench.read(0x63)
    assert pin_out == 0x0500, f"pin_out={pin_out:#06x}, expected 0x0500"
    drive.remove()
