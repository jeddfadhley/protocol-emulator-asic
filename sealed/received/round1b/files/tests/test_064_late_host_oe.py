"""Host PIN_OE releases a late-marked low pad on the rising edge.

SPEC: isa.md 1 "Any other value write to that pin clears that, even one of the same value: a
      non-late engine write, a host write to `PIN_OUT`, or `PIN_SET`/`PIN_CLR` with that pin's
      bit set." "Direction writes leave it alone, and `PIN_OE` is never late."
CONFIDENCE: high
EXPECT: Both bidirectional pads start driven high. A late MOV of zero at t takes both low on the
        falling edge. At t+1 releasing only pin 0 lets its pull-up act in the first half. OE=2,
        PIN_OUT=0 and PIN_LATE=3. GPIO11 goes low after edge t-4, is captured at t-3 and
        satisfies the gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        mov pins, null late
        nop
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x63, 0x0003)  # PIN_OUT
    await bench.write(0x64, 0x0003)  # PIN_OE
    await bench.write(0x42, 0x0000)  # E0_PINMAP
    await bench.write(0x43, 0x0012)  # E0_PINCFG
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 1, 0x64, 0x0002)  # PIN_OE
    await bench.clocks(5)
    rec.stop()
    expected = {
        -1: (0x0003, 0x0003),
        0: (0x0003, 0x0000),
        1: (0x0001, 0x0001),
    }
    window = {
        clock - t: (first & 0x0003, second & 0x0003)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    pin_late = await bench.read(0x6f)
    assert pin_late == 0x0003, f"pin_late={pin_late:#06x}, expected 0x0003"
    pin_out = await bench.read(0x63)
    assert pin_out == 0x0000, f"pin_out={pin_out:#06x}, expected 0x0000"
    pin_oe = await bench.read(0x64)
    assert pin_oe == 0x0002, f"pin_oe={pin_oe:#06x}, expected 0x0002"
    drive.remove()
