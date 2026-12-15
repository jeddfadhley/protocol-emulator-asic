"""Disabling AUTOPULL releases a running OUT stalled on an empty TX FIFO.

SPEC: isa.md 2.1 and 2.4 "A stalled instruction runs again on the next tick." "The bits shifted
      into the OSR behind the data are 0, so an `OUT` from an empty OSR (no autopull) gives zeros
      and the count stays 16."
CONFIDENCE: high
EXPECT: OUT at t and subsequent ticks initially needs a TX word. The host disables AUTOPULL at
        t+4. On re-evaluation empty OSR supplies zero on pin 8, SET X,7 executes and STALLED
        clears. The collision edge itself is unconstrained. GPIO11 goes low after edge t-4, is
        captured at t-3 and satisfies the gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        out pins, 1
        set x, 7
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0008)  # E0_PINMAP
    await bench.write(0x43, 0x0001)  # E0_PINCFG
    await bench.write(0x44, 0x0008)  # E0_SHIFT
    await bench.write(0x63, 0x0100)  # PIN_OUT
    await bench.start(1)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 4, 0x44, 0x0000)  # E0_SHIFT
    await bench.clocks(10)
    e0_x = await bench.read(0x49)
    assert e0_x == 0x0007, f"e0_x={e0_x:#06x}, expected 0x0007"
    pin_out = await bench.read(0x63)
    assert pin_out == 0x0000, f"pin_out={pin_out:#06x}, expected 0x0000"
    e0_status = (await bench.read(0x4d)) & 0x0800
    assert e0_status == 0x0000, f"e0_status={e0_status:#06x}, expected 0x0000"
    drive.remove()
