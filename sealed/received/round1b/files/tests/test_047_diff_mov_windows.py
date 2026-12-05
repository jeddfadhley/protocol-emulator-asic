"""MOV PINS, X applies the differential value mirror across the pin window.

SPEC: isa.md 1 and 3 "With `PINCFG.DIFF` set, every write an engine makes to pin `OUT_BASE`
      (value or direction, from any instruction or side-set) is also applied to pin `(OUT_BASE +
      1) mod 16`: the value inverted, the direction the same." "The mirror is taken after
      side-set has won over the instruction's own write, and it replaces any other write by that
      engine to the pair pin in the same tick."
CONFIDENCE: high
EXPECT: Start from 2472 hex. Place the low bits in sequence modulo 16, then replace the pair bit
        with the inverted source bit 0. Base/width/data: 15/1/0x1 gives 0xa472, 8/2/0x3 gives
        0x2572, 10/5/0x1b gives 0x6472, 15/16/0x5a5b gives 0xad2c.
"""


async def test(bench):
    program = bench.assemble("""
        mov pins, x
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x63, 0x2472)  # PIN_OUT
    await bench.write(0x42, 0x00ff)  # E0_PINMAP
    await bench.write(0x43, 0x0411)  # E0_PINCFG
    await bench.write(0x44, 0x0002)  # E0_SHIFT
    await bench.write(0x49, 0x0001)  # E0_X
    await bench.start(1)
    await bench.clocks(12)
    pin_out = await bench.read(0x63)
    assert pin_out == 0xa472, f"pin_out={pin_out:#06x}, expected 0xa472"
    await bench.stop()

    program = bench.assemble("""
        mov pins, x
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x63, 0x2472)  # PIN_OUT
    await bench.write(0x42, 0x0088)  # E0_PINMAP
    await bench.write(0x43, 0x0422)  # E0_PINCFG
    await bench.write(0x44, 0x0002)  # E0_SHIFT
    await bench.write(0x49, 0x0003)  # E0_X
    await bench.start(1)
    await bench.clocks(12)
    pin_out = await bench.read(0x63)
    assert pin_out == 0x2572, f"pin_out={pin_out:#06x}, expected 0x2572"
    await bench.stop()

    program = bench.assemble("""
        mov pins, x
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x63, 0x2472)  # PIN_OUT
    await bench.write(0x42, 0x00aa)  # E0_PINMAP
    await bench.write(0x43, 0x0455)  # E0_PINCFG
    await bench.write(0x44, 0x0002)  # E0_SHIFT
    await bench.write(0x49, 0x001b)  # E0_X
    await bench.start(1)
    await bench.clocks(12)
    pin_out = await bench.read(0x63)
    assert pin_out == 0x6472, f"pin_out={pin_out:#06x}, expected 0x6472"
    await bench.stop()

    program = bench.assemble("""
        mov pins, x
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x63, 0x2472)  # PIN_OUT
    await bench.write(0x42, 0x00ff)  # E0_PINMAP
    await bench.write(0x43, 0x0450)  # E0_PINCFG
    await bench.write(0x44, 0x0002)  # E0_SHIFT
    await bench.write(0x49, 0x5a5b)  # E0_X
    await bench.start(1)
    await bench.clocks(12)
    pin_out = await bench.read(0x63)
    assert pin_out == 0xad2c, f"pin_out={pin_out:#06x}, expected 0xad2c"
    await bench.stop()
