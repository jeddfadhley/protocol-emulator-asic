"""SKIP tests TX availability, RX fullness, absolute pin and OSR empty threshold.

SPEC: isa.md 2.5 Conditions "the TX FIFO holds at least one word"; "the RX FIFO is full"; "input pin `JMP_PIN` (absolute) is 1"; "OSR count >= `PULL_THRESH`"
CONFIDENCE: high
EXPECT: Phase 1 empty TX/RX, IN_BASE=3 and absolute JMP_PIN=8; input8 low, restart OSR count16 -> F,F,F,T -> 0x95. Phase 2 fills RX to 4, MOV OSR resets count, host puts one TX word, input8 high -> T,T,T,F -> 0x6A.
"""

PROGRAM = """
skip txdata
set flag, 0
skip !txdata
set flag, 1
skip rxfull
set flag, 2
skip !rxfull
set flag, 3
skip pin
set flag, 4
skip !pin
set flag, 5
skip osre
set flag, 6
skip !osre
set flag, 7
halt: jmp halt
"""

OTHER = """
push block
push block
push block
push block
mov osr, null
skip txdata
set flag, 0
skip !txdata
set flag, 1
skip rxfull
set flag, 2
skip !rxfull
set flag, 3
skip pin
set flag, 4
skip !pin
set flag, 5
skip osre
set flag, 6
skip !osre
set flag, 7
halt: jmp halt
"""

async def load(bench, source, *, engine=0, origin=0, clkdiv=0, pinmap=0, pincfg=0, shift=0, timeout=None):
    p = bench.assemble(source)
    base = 0x40 + 16 * engine
    await bench.load(engine, p.code, origin=origin)
    await bench.write(base + 0, clkdiv)
    await bench.write(base + 1, (origin // 4) | (p.wrap_bottom << 4) | (p.wrap_top << 10))
    await bench.write(base + 2, pinmap)
    await bench.write(base + 3, pincfg | (p.side_count << 7) | (int(p.side_pindir) << 9))
    await bench.write(base + 4, shift)
    if timeout is not None:
        await bench.write(base + 5, timeout)
        await bench.write(base + 6, p.trap)

async def test(bench):
    bench.set_inputs(0xFEFF)
    await load(bench,PROGRAM,pincfg=8<<12,pinmap=3<<12)
    await bench.start(1)
    await bench.clocks(50)
    first=await bench.read(0x61)
    await bench.stop()
    await load(bench,OTHER,pincfg=8<<12,pinmap=3<<12)
    await bench.write(0x61,0)
    await bench.write(0x4F,0x1234)
    bench.set_inputs(0xFFFF)
    await bench.start(1)
    await bench.clocks(50)
    second=await bench.read(0x61)
    assert (first,second)==(0x95,0x6A),(first,second)
