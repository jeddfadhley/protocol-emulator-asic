"""TX refills a single vacancy before a delayed consumer takes a burst.

SPEC: isa.md 3a "A transfer happens when the TX FIFO held fewer than 4 words at the start of the
      clock, the host is not writing that engine's FIFO port, and the host is not loading a read
      of `RAM_DATA` in the same clock (the RAM has one read port)." "Each transfer moves one
      word, increments `ADDR` (mod 128) and decrements `COUNT`."
CONFIDENCE: high
EXPECT: DMA preloads four words. PULL at t frees one slot. STATUS at t+1 still sees level 3.
        Refilling then three subsequent pulls admit the remaining four words in total. Final
        level 4, ADDR 28, COUNT 0 and last OSR=4. GPIO11 goes low after edge t-4, is captured at
        t-3 and satisfies the gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        pull [7]
        pull
        pull
        pull [5]
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x68, 0x0014)  # RAM_ADDR
    await bench.write(0x69, 0x0001)  # RAM_DATA
    await bench.write(0x69, 0x0002)  # RAM_DATA
    await bench.write(0x69, 0x0003)  # RAM_DATA
    await bench.write(0x69, 0x0004)  # RAM_DATA
    await bench.write(0x69, 0x0005)  # RAM_DATA
    await bench.write(0x69, 0x0006)  # RAM_DATA
    await bench.write(0x69, 0x0007)  # RAM_DATA
    await bench.write(0x69, 0x0008)  # RAM_DATA
    await bench.write(0x6a, 0x0414)  # DMA0
    await bench.start(1)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    after_first_pull = (await bench.read_at(t + 1, 0x4d) >> 5) & 7
    assert after_first_pull == 0x0003, f"after_first_pull={after_first_pull:#06x}, expected 0x0003"
    dma0 = await bench.read(0x6a)
    assert dma0 == 0x001c, f"dma0={dma0:#06x}, expected 0x001c"
    e0_status = (await bench.read(0x4d)) & 0x00e0
    assert e0_status == 0x0080, f"e0_status={e0_status:#06x}, expected 0x0080"
    e0_osr = await bench.read(0x4c)
    assert e0_osr == 0x0004, f"e0_osr={e0_osr:#06x}, expected 0x0004"
    drive.remove()
