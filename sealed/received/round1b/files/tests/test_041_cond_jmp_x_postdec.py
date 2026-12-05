"""Both JMP opcodes implement the x-- branch.

SPEC: isa.md 3, JMP conditions "| 2 | `x--` | X != 0 (X is decremented either way) |" "Opcodes
      000 and 110 are the same JMP; the opcode supplies bit 5 of the target, so a jump reaches
      any of the 64 words."
CONFIDENCE: high
EXPECT: Targets 12 and 32 write marker 2. Fall-through writes 1. X=1 branches and becomes zero.
        Zero falls through and becomes FFFF.
"""


async def test(bench):
    program = bench.assemble("""
        branch: jmp x--, 12
        set pins, 1
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    program = bench.assemble("""
        set pins, 2
        jmp 13
    """)
    await bench.load(0, program.code, origin=12)
    await bench.write(0x42, 0x0080)  # E0_PINMAP
    await bench.write(0x43, 0xf020)  # E0_PINCFG

    # Target 12, branch expected True.
    await bench.write(0x49, 0x0001)  # E0_X
    await bench.write(0x4a, 0x0000)  # E0_Y
    await bench.write(0x63, 0x0000)  # PIN_OUT
    bench.set_inputs(0xffff)
    await bench.clocks(4)
    await bench.start(1)
    await bench.clocks(12)
    pin_out = await bench.read(0x63)
    assert pin_out == 0x0200, f"pin_out={pin_out:#06x}, expected 0x0200"
    e0_x = await bench.read(0x49)
    assert e0_x == 0x0000, f"e0_x={e0_x:#06x}, expected 0x0000"
    await bench.stop()

    # Target 12, branch expected False.
    await bench.write(0x49, 0x0000)  # E0_X
    await bench.write(0x4a, 0x0000)  # E0_Y
    await bench.write(0x63, 0x0000)  # PIN_OUT
    bench.set_inputs(0xffff)
    await bench.clocks(4)
    await bench.start(1)
    await bench.clocks(12)
    pin_out = await bench.read(0x63)
    assert pin_out == 0x0100, f"pin_out={pin_out:#06x}, expected 0x0100"
    e0_x = await bench.read(0x49)
    assert e0_x == 0xffff, f"e0_x={e0_x:#06x}, expected 0xffff"
    await bench.stop()

    program = bench.assemble("""
        branch: jmp x--, 32
        set pins, 1
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    program = bench.assemble("""
        set pins, 2
        jmp 33
    """)
    await bench.load(0, program.code, origin=32)
    await bench.write(0x42, 0x0080)  # E0_PINMAP
    await bench.write(0x43, 0xf020)  # E0_PINCFG

    # Target 32, branch expected True.
    await bench.write(0x49, 0x0001)  # E0_X
    await bench.write(0x4a, 0x0000)  # E0_Y
    await bench.write(0x63, 0x0000)  # PIN_OUT
    bench.set_inputs(0xffff)
    await bench.clocks(4)
    await bench.start(1)
    await bench.clocks(12)
    pin_out = await bench.read(0x63)
    assert pin_out == 0x0200, f"pin_out={pin_out:#06x}, expected 0x0200"
    e0_x = await bench.read(0x49)
    assert e0_x == 0x0000, f"e0_x={e0_x:#06x}, expected 0x0000"
    await bench.stop()

    # Target 32, branch expected False.
    await bench.write(0x49, 0x0000)  # E0_X
    await bench.write(0x4a, 0x0000)  # E0_Y
    await bench.write(0x63, 0x0000)  # PIN_OUT
    bench.set_inputs(0xffff)
    await bench.clocks(4)
    await bench.start(1)
    await bench.clocks(12)
    pin_out = await bench.read(0x63)
    assert pin_out == 0x0100, f"pin_out={pin_out:#06x}, expected 0x0100"
    e0_x = await bench.read(0x49)
    assert e0_x == 0xffff, f"e0_x={e0_x:#06x}, expected 0xffff"
    await bench.stop()
