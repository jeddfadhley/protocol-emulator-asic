"""Cancelling PUSH on a full FIFO preserves a fifth ISR word and avoids overflow.

SPEC: isa.md 2.5 and 4 "**`skip cond`** (SET destination 6): when the condition holds, the next
      instruction is **cancelled**: it does nothing (no jump, no register, pin, FIFO or flag
      change, and a cancelled WAIT does not wait), but it still takes its `1 + delay` ticks and
      still drives its side-set."
CONFIDENCE: high
EXPECT: Four zero pushes fill RX. X=7 loads ISR and selects cancellation. The fifth push leaves
        ISR=7, level four, RX_OVERFLOW clear and PC 7.
"""


async def test(bench):
    program = bench.assemble("""
        push
        push
        push
        push
        mov isr, x
        skip xodd
        push noblock
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x49, 0x0007)  # E0_X
    await bench.start(1)
    await bench.clocks(12)
    e0_isr = await bench.read(0x4b)
    assert e0_isr == 0x0007, f"e0_isr={e0_isr:#06x}, expected 0x0007"
    e0_status = (await bench.read(0x4d)) & 0xbf1f
    assert e0_status == 0x0407, f"e0_status={e0_status:#06x}, expected 0x0407"
