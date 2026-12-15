"""A host FIFO append coincident with a PULL preserves the old head and the new tail.

SPEC: isa.md 2.4 and 4 "TX FIFO | 4x16 | host to engine" "write: push to the TX FIFO (dropped and
      `TX_OVERFLOW` set when full)."
CONFIDENCE: high
EXPECT: One TX slot holds 1267. The host appends CAFE on the same edge as PULL. Neither operation
        encounters a full or empty queue. Successive OSR copies into X/Y must be 1267,CAFE. Both
        levels and sticky bits finish zero at relative PC 5. GPIO11 goes low after edge t-4, is
        captured at t-3 and satisfies the gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        pull
        mov x, osr
        pull
        mov y, osr
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x4f, 0x1267)  # E0_FIFO
    await bench.start(1)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 0, 0x4f, 0xcafe)  # E0_FIFO
    await bench.clocks(10)
    e0_x = await bench.read(0x49)
    assert e0_x == 0x1267, f"e0_x={e0_x:#06x}, expected 0x1267"
    e0_y = await bench.read(0x4a)
    assert e0_y == 0xcafe, f"e0_y={e0_y:#06x}, expected 0xcafe"
    e0_status = (await bench.read(0x4d)) & 0xffff
    assert e0_status == 0x0005, f"e0_status={e0_status:#06x}, expected 0x0005"
    drive.remove()
