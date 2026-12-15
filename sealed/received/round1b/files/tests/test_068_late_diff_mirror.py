"""Both differential wires reverse together on the falling edge of a late MOV.

SPEC: isa.md 1 "Side-set writes are never late, and the `DIFF` mirror copies the late flag."
CONFIDENCE: high
EXPECT: Pin 9 starts high, pin 8 low. A late MOV of 1 reverses both. Pad halves are 0200,0100 hex
        at t and PIN_LATE marks both bits. GPIO11 goes low after edge t-4, is captured at t-3 and
        satisfies the gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        mov pins, x late
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x63, 0x0200)  # PIN_OUT
    await bench.write(0x42, 0x0008)  # E0_PINMAP
    await bench.write(0x43, 0x0401)  # E0_PINCFG
    await bench.write(0x49, 0x0001)  # E0_X
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.clocks(530)
    rec.stop()
    expected = {
        -1: (0x0200, 0x0200),
        0: (0x0200, 0x0100),
    }
    window = {
        clock - t: (first & 0x0300, second & 0x0300)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    pin_late = await bench.read(0x6f)
    assert pin_late == 0x0300, f"pin_late={pin_late:#06x}, expected 0x0300"
    drive.remove()
