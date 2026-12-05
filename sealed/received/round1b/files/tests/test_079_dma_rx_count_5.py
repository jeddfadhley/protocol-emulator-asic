"""RX COUNT 5 stops after exactly 5 consecutive PUSH results.

SPEC: isa.md 3a "Each transfer moves one word, increments `ADDR` (mod 128) and decrements
      `COUNT`." "A transfer happens when the RX FIFO held at least one word at the start of the
      clock, the host is not committing a read of that FIFO port, and the host is not writing
      `RAM_DATA` in the same clock."
CONFIDENCE: high
EXPECT: First PUSH at t+1 produces 98BA, later pushes supply the cleared ISR (zero). DMA starts
        at t+2. At t+6 the read sees DIR=1, COUNT=1, address 3. Final address 4, count zero, both
        levels zero. The sentinel beyond the last RAM word remains 5555. GPIO11 goes low after
        edge t-4, is captured at t-3 and satisfies the gate WAIT at t-1. The next instruction
        executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        mov isr, x
        push
        push
        push
        push
        push

        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x49, 0x98ba)  # E0_X
    await bench.write(0x68, 0x007f)  # RAM_ADDR
    await bench.write(0x69, 0x5555)  # RAM_DATA
    await bench.write(0x69, 0x5555)  # RAM_DATA
    await bench.write(0x69, 0x5555)  # RAM_DATA
    await bench.write(0x69, 0x5555)  # RAM_DATA
    await bench.write(0x69, 0x5555)  # RAM_DATA
    await bench.write(0x69, 0x5555)  # RAM_DATA
    await bench.write(0x6a, 0x82ff)  # DMA0
    await bench.start(1)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    before_last = await bench.read_at(t + 6, 0x6a)
    assert before_last == 0x8083, f"before_last={before_last:#06x}, expected 0x8083"
    await bench.clocks(5)
    dma0 = await bench.read(0x6a)
    assert dma0 == 0x8004, f"dma0={dma0:#06x}, expected 0x8004"
    e0_status = (await bench.read(0x4d)) & 0x07e0
    assert e0_status == 0x0000, f"e0_status={e0_status:#06x}, expected 0x0000"
    await bench.write(0x68, 0x007f)  # RAM_ADDR
    ram_data = await bench.read(0x69)
    assert ram_data == 0x98ba, f"ram_data={ram_data:#06x}, expected 0x98ba"
    ram_data = await bench.read(0x69)
    assert ram_data == 0x0000, f"ram_data={ram_data:#06x}, expected 0x0000"
    ram_data = await bench.read(0x69)
    assert ram_data == 0x0000, f"ram_data={ram_data:#06x}, expected 0x0000"
    ram_data = await bench.read(0x69)
    assert ram_data == 0x0000, f"ram_data={ram_data:#06x}, expected 0x0000"
    ram_data = await bench.read(0x69)
    assert ram_data == 0x0000, f"ram_data={ram_data:#06x}, expected 0x0000"
    ram_data = await bench.read(0x69)
    assert ram_data == 0x5555, f"ram_data={ram_data:#06x}, expected 0x5555"
    drive.remove()
