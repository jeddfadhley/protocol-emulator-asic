"""A cancelled OUT leaves an available autopull word and the CRC untouched.

SPEC: isa.md 2.5 and 4 "**`skip cond`** (SET destination 6): when the condition holds, the next
      instruction is **cancelled**: it does nothing (no jump, no register, pin, FIFO or flag
      change, and a cancelled WAIT does not wait), but it still takes its `1 + delay` ticks and
      still drives its side-set."
CONFIDENCE: high
EXPECT: X=Y=0 cancels OUT. TX remains at level 1, OSR zero, pin 8 low, CRC=4000 and PC=2.
"""


async def test(bench):
    program = bench.assemble("""
        skip x==y
        out pins, 1
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x4f, 0x8000)  # E0_FIFO
    await bench.write(0x48, 0x4000)  # E0_CRC
    await bench.write(0x44, 0x2008)  # E0_SHIFT
    await bench.write(0x42, 0x0008)  # E0_PINMAP
    await bench.start(1)
    await bench.clocks(12)
    pin_out = await bench.read(0x63)
    assert pin_out == 0x0000, f"pin_out={pin_out:#06x}, expected 0x0000"
    e0_osr = await bench.read(0x4c)
    assert e0_osr == 0x0000, f"e0_osr={e0_osr:#06x}, expected 0x0000"
    e0_crc = await bench.read(0x48)
    assert e0_crc == 0x4000, f"e0_crc={e0_crc:#06x}, expected 0x4000"
    e0_status = (await bench.read(0x4d)) & 0xf8ff
    assert e0_status == 0x0022, f"e0_status={e0_status:#06x}, expected 0x0022"
