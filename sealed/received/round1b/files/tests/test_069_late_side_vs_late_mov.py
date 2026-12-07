"""Side-set takes over a previously late pad while the neighbouring MOV bit stays late.

SPEC: isa.md 1 and 3 "When two writes to a pin meet in one clock, the one that wins the value
      also sets the flag." "Any other value write to that pin clears that, even one of the same
      value: a non-late engine write, a host write to `PIN_OUT`, or `PIN_SET`/`PIN_CLR` with that
      pin's bit set." "Within one engine, side-set wins over the instruction's own pin write."
CONFIDENCE: high
EXPECT: First MOV changes both pads on the falling edge, from 0100 to 0200 hex. During its delay
        the host moves SIDE_BASE from 10 to 8. At t+4 side-set raises pin 8 immediately while
        late MOV lowers pin 9 half a clock later. The halves are 0300 and 0100. Only late flag 9
        survives. GPIO11 goes low after edge t-4, is captured at t-3 and satisfies the gate WAIT
        at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        .side_set 1
        wait 0 gpio 11 side 0
        mov pins, x late side 0 [3]
        mov pins, null late side 1
        hold: jmp hold side 1
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0a08)  # E0_PINMAP
    await bench.write(0x43, 0x0082)  # E0_PINCFG
    await bench.write(0x63, 0x0100)  # PIN_OUT
    await bench.write(0x49, 0x0002)  # E0_X
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record(half=True)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 2, 0x42, 0x0808)  # E0_PINMAP
    await bench.clocks(10)
    rec.stop()
    expected = {
        -1: (0x0100, 0x0100),
        0: (0x0100, 0x0200),
        2: (0x0200, 0x0200),
        4: (0x0300, 0x0100),
    }
    window = {
        clock - t: (first & 0x0300, second & 0x0300)
        for clock, first, second in rec.samples
        if clock - t in expected
    }
    assert window == expected, f"masked pad halves by clock: {window!r}, expected {expected!r}"
    pin_late = await bench.read(0x6f)
    assert pin_late == 0x0200, f"pin_late={pin_late:#06x}, expected 0x0200"
    drive.remove()
