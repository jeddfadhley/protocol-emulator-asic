"""PIN_OUT updates the correct per-pin late flags after a late MOV.

SPEC: isa.md 1 "Any other value write to that pin clears that, even one of the same value: a
      non-late engine write, a host write to `PIN_OUT`, or `PIN_SET`/`PIN_CLR` with that pin's
      bit set." "Direction writes leave it alone, and `PIN_OE` is never late."
CONFIDENCE: high
EXPECT: At t a late MOV of 3 on pins 8–9 produces halves (0,0300 hex). At t+1 PIN_OUT gives pad
        mask 0x300 on both halves. Its value-write mask leaves PIN_LATE=0x000. GPIO11 goes low
        after edge t-4, is captured at t-3 and satisfies the gate WAIT at t-1. The next
        instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        mov pins, x late
        nop
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0088)  # E0_PINMAP
    await bench.write(0x43, 0x0012)  # E0_PINCFG
    await bench.write(0x49, 0x0003)  # E0_X
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 1, 0x63, 0x0300)  # PIN_OUT
    await bench.clocks(5)
    rec.stop()
    expected = {
        -1: (0x0000, 0x0000),
        0: (0x0000, 0x0300),
        1: (0x0300, 0x0300),
    }
    window = {
        clock - t: (first & 0x0300, second & 0x0300)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    pin_late = await bench.read(0x6f)
    assert pin_late == 0x0000, f"pin_late={pin_late:#06x}, expected 0x0000"
    pin_out = await bench.read(0x63)
    assert pin_out == 0x0300, f"pin_out={pin_out:#06x}, expected 0x0300"
    drive.remove()
