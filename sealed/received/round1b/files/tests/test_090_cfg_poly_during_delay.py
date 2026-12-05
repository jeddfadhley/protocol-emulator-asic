"""A CRC feed after a delay uses the newly written polynomial.

SPEC: isa.md 2.1 and 2.3 "If the delay counter is non-zero it decrements, and nothing else
      happens." "When `SHIFT.CRC_IN` is set, every completed `IN src, 1` feeds its bit."
CONFIDENCE: high
EXPECT: CRC starts at 8000, input bit zero gives feedback 1. POLY changes from 1021 to 8005 on
        delay tick t+2. IN at t+4 leaves CRC=(8000<<1 mod 65536) XOR 8005 = 8005. ISR is zero.
        GPIO11 goes low after edge t-4, is captured at t-3 and satisfies the gate WAIT at t-1.
        The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        nop [3]
        in x, 1
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x44, 0x1000)  # E0_SHIFT
    await bench.write(0x47, 0x1021)  # E0_CRCPOLY
    await bench.write(0x48, 0x8000)  # E0_CRC
    await bench.write(0x49, 0x0000)  # E0_X
    await bench.start(1)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 2, 0x47, 0x8005)  # E0_CRCPOLY
    await bench.clocks(10)
    e0_crc = await bench.read(0x48)
    assert e0_crc == 0x8005, f"e0_crc={e0_crc:#06x}, expected 0x8005"
    e0_isr = await bench.read(0x4b)
    assert e0_isr == 0x0000, f"e0_isr={e0_isr:#06x}, expected 0x0000"
    drive.remove()
