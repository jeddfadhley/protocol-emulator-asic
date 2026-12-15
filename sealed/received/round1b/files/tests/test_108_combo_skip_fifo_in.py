"""A cancelled autopushing IN leaves CRC, ISR and RX level untouched.

SPEC: isa.md 2.5 and 4 "**`skip cond`** (SET destination 6): when the condition holds, the next
      instruction is **cancelled**: it does nothing (no jump, no register, pin, FIFO or flag
      change, and a cancelled WAIT does not wait), but it still takes its `1 + delay` ticks and
      still drives its side-set."
CONFIDENCE: high
EXPECT: X=3 makes XODD true. A live one-bit IN would feed CRC and autopush (threshold 1). After
        cancellation ISR=3, CRC=4000, RX level zero and PC=3.
"""


async def test(bench):
    program = bench.assemble("""
        mov isr, x
        skip xodd
        in x, 1
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x49, 0x0003)  # E0_X
    await bench.write(0x48, 0x4000)  # E0_CRC
    await bench.write(0x47, 0x1021)  # E0_CRCPOLY
    await bench.write(0x44, 0x1014)  # E0_SHIFT
    await bench.start(1)
    await bench.clocks(12)
    e0_isr = await bench.read(0x4b)
    assert e0_isr == 0x0003, f"e0_isr={e0_isr:#06x}, expected 0x0003"
    e0_crc = await bench.read(0x48)
    assert e0_crc == 0x4000, f"e0_crc={e0_crc:#06x}, expected 0x4000"
    e0_status = (await bench.read(0x4d)) & 0x971f
    assert e0_status == 0x0003, f"e0_status={e0_status:#06x}, expected 0x0003"
