"""An annulled high-page JMP falls through without decrementing X.

SPEC: isa.md 2.5 and 4 "**`skip cond`** (SET destination 6): when the condition holds, the next
      instruction is **cancelled**: it does nothing (no jump, no register, pin, FIFO or flag
      change, and a cancelled WAIT does not wait), but it still takes its `1 + delay` ticks and
      still drives its side-set."
CONFIDENCE: high
EXPECT: X=1 cancels the high-page decrement jump. X stays 1, fall-through sets Y=7, and the
        low-page park is PC 3.
"""


async def test(bench):
    program = bench.assemble("""
        skip xodd
        jmp x--, 32
        set y, 7
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    program = bench.assemble("""
        jmp 32
    """)
    await bench.load(0, program.code, origin=32)
    await bench.write(0x49, 0x0001)  # E0_X
    await bench.start(1)
    await bench.clocks(12)
    e0_x = await bench.read(0x49)
    assert e0_x == 0x0001, f"e0_x={e0_x:#06x}, expected 0x0001"
    e0_y = await bench.read(0x4a)
    assert e0_y == 0x0007, f"e0_y={e0_y:#06x}, expected 0x0007"
    e0_status = (await bench.read(0x4d)) & 0x981f
    assert e0_status == 0x0003, f"e0_status={e0_status:#06x}, expected 0x0003"
