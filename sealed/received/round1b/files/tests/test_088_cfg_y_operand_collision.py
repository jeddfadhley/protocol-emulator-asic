"""A live Y write supplies the complete new operand on the following tick.

SPEC: isa.md 2.1 and 3 "Otherwise the instruction at `(ORIGIN + PC) mod 64` in the engine's own
      instruction memory executes." "`4 CRC`, `5 TIME`, `6 ISR`, `7 OSR`."
CONFIDENCE: high
EXPECT: At t MOV ISR,Y coincides with the host replacing 1753 with BEEF. Either complete operand
        is admitted on that edge. At t+1 MOV OSR must see BEEF, with Y still BEEF. GPIO11 goes
        low after edge t-4, is captured at t-3 and satisfies the gate WAIT at t-1. The next
        instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        mov isr, y
        mov osr, y
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x4a, 0x1753)  # E0_Y
    await bench.start(1)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 0, 0x4a, 0xbeef)  # E0_Y
    await bench.clocks(5)
    same_edge = await bench.read(0x4b)
    assert same_edge in (0x1753, 0xbeef), f"same-edge operand {same_edge:#06x}"
    e0_osr = await bench.read(0x4c)
    assert e0_osr == 0xbeef, f"e0_osr={e0_osr:#06x}, expected 0xbeef"
    e0_y = await bench.read(0x4a)
    assert e0_y == 0xbeef, f"e0_y={e0_y:#06x}, expected 0xbeef"
    drive.remove()
