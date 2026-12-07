"""The other engine can win just the pair pin of a differential write.

SPEC: isa.md 1 and 3 "With `PINCFG.DIFF` set, every write an engine makes to pin `OUT_BASE`
      (value or direction, from any instruction or side-set) is also applied to pin `(OUT_BASE +
      1) mod 16`: the value inverted, the direction the same." "The other engine and the host can
      still write the pair pin, with the usual priority (see Pin writes)."
CONFIDENCE: high
EXPECT: E0 sets bit 8 at t and mirrors zero to 9. The simultaneous higher-priority write to pin 9
        supplies one. Both bits rise at t and the latch reads 0300. GPIO11 goes low after edge
        t-4, is captured at t-3 and satisfies the gate WAIT at t-1. The next instruction executes
        at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        set pins, 1
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    program = bench.assemble("""
        wait 0 gpio 11
        set pins, 1
        hold: jmp hold
    """)
    await bench.load(1, program.code, origin=0)
    await bench.write(0x51, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0088)  # E0_PINMAP
    await bench.write(0x43, 0x0411)  # E0_PINCFG
    await bench.write(0x52, 0x0090)  # E1_PINMAP
    await bench.write(0x53, 0x0010)  # E1_PINCFG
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
        0: (0x0300, 0x0300),
    }
    window = {
        clock - t: (first & 0x0300, second & 0x0300)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    pin_out = await bench.read(0x63)
    assert pin_out == 0x0300, f"pin_out={pin_out:#06x}, expected 0x0300"
    drive.remove()
