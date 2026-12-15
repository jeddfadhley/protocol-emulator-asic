"""A timeout trap still vectors when a simultaneous STATUS clear wins the sticky bit.

SPEC: isa.md 4, STATUS and 2.2 "Write 1 to bits 12-14 to clear them; if the engine raises the
      same bit in that clock, the clear wins and the event is lost." "On a stall tick where the
      counter equals `TIMEOUT`, the engine jumps to `TRAP` (relative address) with no delay, and
      sets the sticky `TIMED_OUT` status bit."
CONFIDENCE: high
EXPECT: A fifth host TX write first latches TX_OVERFLOW at level four. COUNT equality at t+3
        vectors to handler 3. W1C 0x1000 on that edge suppresses only TIMED_OUT. Handler sets
        X=5, park PC=2, TX_OVERFLOW and level four remain. GPIO11 goes low after edge t-4, is
        captured at t-3 and satisfies the gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        wait 1 flag 0 timeout
        hold: jmp hold
        handler: set x, 5
        jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x45, 0x0003)  # E0_TIMEOUT
    await bench.write(0x46, 0x0003)  # E0_TRAP
    await bench.write(0x4f, 0x0000)  # E0_FIFO
    await bench.write(0x4f, 0x0001)  # E0_FIFO
    await bench.write(0x4f, 0x0002)  # E0_FIFO
    await bench.write(0x4f, 0x0003)  # E0_FIFO
    await bench.write(0x4f, 0x0004)  # E0_FIFO
    await bench.start(1)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 3, 0x4d, 0x1000)  # E0_STATUS
    await bench.clocks(10)
    e0_x = await bench.read(0x49)
    assert e0_x == 0x0005, f"e0_x={e0_x:#06x}, expected 0x0005"
    e0_status = (await bench.read(0x4d)) & 0xf8ff
    assert e0_status == 0x4082, f"e0_status={e0_status:#06x}, expected 0x4082"
    drive.remove()
