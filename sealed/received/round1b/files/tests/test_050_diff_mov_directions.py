"""MOV PINDIRS, X applies the differential direction mirror across the pin window.

SPEC: isa.md 1 and 3 "With `PINCFG.DIFF` set, every write an engine makes to pin `OUT_BASE`
      (value or direction, from any instruction or side-set) is also applied to pin `(OUT_BASE +
      1) mod 16`: the value inverted, the direction the same." "The mirror is taken after
      side-set has won over the instruction's own write, and it replaces any other write by that
      engine to the pair pin in the same tick."
CONFIDENCE: high
EXPECT: Start from 2472 hex. Place the low bits in sequence modulo 16, then replace the pair bit
        with the same source bit 0. Base/width/data: 15/2/0x1 gives 0xa473.
"""


async def test(bench):
    program = bench.assemble("""
        mov pindirs, x
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x64, 0x2472)  # PIN_OE
    await bench.write(0x42, 0x00ff)  # E0_PINMAP
    await bench.write(0x43, 0x0422)  # E0_PINCFG
    await bench.write(0x44, 0x0002)  # E0_SHIFT
    await bench.write(0x49, 0x0001)  # E0_X
    await bench.start(1)
    await bench.clocks(12)
    pin_oe = await bench.read(0x64)
    assert pin_oe == 0xa473, f"pin_oe={pin_oe:#06x}, expected 0xa473"
    await bench.stop()
