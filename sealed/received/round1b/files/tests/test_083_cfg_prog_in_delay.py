"""Updating PROG during a delay relocates the next fetch and changes its wrap destination.

SPEC: isa.md 2.1 "Otherwise the instruction at `(ORIGIN + PC) mod 64` in the engine's own
      instruction memory executes." "**Next PC:** if the instruction does not jump and `PC ==
      WRAP_TOP`, the next PC is `WRAP_BOTTOM`." "If the delay counter is non-zero it decrements,
      and nothing else happens."
CONFIDENCE: high
EXPECT: NOP at t holds PC 2 for three delay ticks. PROG changes at t+2 to origin 16, top 2,
        bottom 1. Physical 18 emits 1 at t+4. The wrap fetches a jump at physical 17 at t+5, then
        physical 21 emits 2 at t+6. Relative PC parks at 6. GPIO11 goes low after edge t-4, is
        captured at t-3 and satisfies the gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        nop [3]
        set pins, 7
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    program = bench.assemble("""
        set pins, 3
        jmp 5
        set pins, 1
        set pins, 3
        nop
        set pins, 2
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=16)
    await bench.write(0x42, 0x0080)  # E0_PINMAP
    await bench.write(0x43, 0x0030)  # E0_PINCFG
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 2, 0x41, 0x0814)  # E0_PROG
    await bench.clocks(12)
    rec.stop()
    expected = {
        1: (0x0000, 0x0000),
        2: (0x0000, 0x0000),
        3: (0x0000, 0x0000),
        4: (0x0100, 0x0100),
        5: (0x0100, 0x0100),
        6: (0x0200, 0x0200),
        7: (0x0200, 0x0200),
    }
    window = {
        clock - t: (first & 0x0700, second & 0x0700)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    e0_status = (await bench.read(0x4d)) & 0x801f
    assert e0_status == 0x0006, f"e0_status={e0_status:#06x}, expected 0x0006"
    drive.remove()
