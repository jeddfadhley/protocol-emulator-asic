"""Cancelling PULL preserves the TX head and the previous OSR.

SPEC: isa.md 2.5 and 4 "**`skip cond`** (SET destination 6): when the condition holds, the next
      instruction is **cancelled**: it does nothing (no jump, no register, pin, FIFO or flag
      change, and a cancelled WAIT does not wait), but it still takes its `1 + delay` ticks and
      still drives its side-set."
CONFIDENCE: high
EXPECT: MOV primes OSR=3, and XODD cancels PULL. TX retains its word at level one and PC=3.
"""


async def test(bench):
    program = bench.assemble("""
        mov osr, x
        skip xodd
        pull
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x49, 0x0003)  # E0_X
    await bench.write(0x4f, 0xcafe)  # E0_FIFO
    await bench.start(1)
    await bench.clocks(12)
    e0_osr = await bench.read(0x4c)
    assert e0_osr == 0x0003, f"e0_osr={e0_osr:#06x}, expected 0x0003"
    e0_status = (await bench.read(0x4d)) & 0xf8ff
    assert e0_status == 0x0023, f"e0_status={e0_status:#06x}, expected 0x0023"
