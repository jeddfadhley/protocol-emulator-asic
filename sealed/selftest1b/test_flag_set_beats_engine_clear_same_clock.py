"""FLAG_SET in the same clock as an engine clearing that flag wins, and ORs
into the other flags.

SPEC: isa.md 3 Event flags "Both engines evaluate their instructions with the
      flags as they were before the clock ... The changes then apply: engine 0
      first, then engine 1, then a host write to `FLAGS`, `FLAG_SET` or
      `FLAG_CLR` on top"; register map FLAG_SET "`FLAGS |= value[7:0]`".
CONFIDENCE: high
EXPECT: engine 0 clears flag 0 on every edge. FLAG_SET 0x09 at edge t: flag 0
        is 1 during clock t only. Engine 1 (`wait 1 flag 0`) evaluated at edge
        t+1 sees it and completes; its `set pins, 1` acts at edge t+2: pin 8
        rises at clock t+2. Afterwards FLAGS = 0x08 (flag 3 kept, flag 0
        cleared by both engines).
"""

E0, E1 = 0x40, 0x50
CLEARER = "loop: clr flag, 0"
WAITER = """
    wait 1 flag 0
    set pins, 1
hang:
    jmp hang
"""


async def test(bench):
    a, b = bench.assemble(CLEARER), bench.assemble(WAITER)
    await bench.load(0, a.code)
    await bench.write(E0 + 0x1, a.wrap_bottom << 4 | a.wrap_top << 10)
    await bench.load(1, b.code)
    await bench.write(E1 + 0x1, b.wrap_bottom << 4 | b.wrap_top << 10)
    await bench.write(E1 + 0x2, 8 << 4)          # SET_BASE 8
    await bench.write(E1 + 0x3, 1 << 4)          # SET_COUNT 1
    await bench.start(0b11)
    await bench.clocks(20)
    rec = bench.record()
    t = bench.now + 500
    await bench.write_at(t, 0x6C, 0x09)
    await bench.clocks(10)
    flags = await bench.read(0x61)
    assert (rec.edges(8), flags) == ([(t + 2, 1)], 0x08), (t, rec.edges(8), hex(flags))
