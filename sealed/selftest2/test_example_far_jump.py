"""v5 pages: `ljmp` reaches page 2 in two ticks, and the jump stays in page 2.

SPEC: v5.md 3: "a far jump is `page n` followed by `jmp`: one tick more than a
      jump within the page"; "JMP's 6-bit target ... select a word in the page
      of the jumping instruction"; v5.md 12: "`ljmp [cond,] target` | two words:
      `page target >> 6`, then `jmp [cond,] target & 63`"; v5.md 3 "PC0 ...
      engine 0's PC".
CONFIDENCE: high
EXPECT: CLKDIV 3 (4 clocks per tick). Word 0 `set pins, 1` raises pin 9 on
        tick k; words 1-2 (page 2, jmp 2) take ticks k+1, k+2; word 130
        `set pins, 0` lowers it on tick k+3: the pin is high for 3 ticks = 12
        clocks. Words 128 and 129 never run, so X keeps its reset value 0.
        The program then loops on word 131 (`jmp 3` in page 2), so PC0 = 131.
"""

PAGE0 = """
    set pins, 1
    ljmp 130
"""

PAGE2 = """
    set x, 5          ; word 128: skipped
    set x, 6          ; word 129: skipped
    set pins, 0       ; word 130: the ljmp lands here
loop:
    jmp loop          ; word 131: target 3 of page 2
"""

E0 = 0x40
PIN = 9


async def test(bench):
    a = bench.assemble(PAGE0)
    b = bench.assemble(PAGE2)
    assert len(a.code) == 3, a.code        # ljmp is two words
    await bench.load(0, a.code, origin=0)
    await bench.load(0, b.code, origin=128)
    await bench.write(E0 + 0x0, 3)                     # CLKDIV
    await bench.write(E0 + 0x1, 63 << 10)              # PROG: ORIGIN 0, wrap 0..63
    await bench.write(E0 + 0x6, 0)                     # TRAP: wrap points in page 0
    await bench.write(E0 + 0x2, PIN << 4)              # PINMAP: SET_BASE 9
    await bench.write(E0 + 0x3, 1 << 4)                # PINCFG: SET_COUNT 1
    rec = bench.record()
    await bench.start(0b001)
    await bench.wait_until(lambda: len(rec.edges(PIN)) >= 2, limit=5000)
    edges = rec.edges(PIN)
    assert [lv for _, lv in edges[:2]] == [1, 0], edges
    assert edges[1][0] - edges[0][0] == 12, f"pin 9 high for {edges[1][0] - edges[0][0]} clocks, expected 12"
    pc = await bench.read(0x76)
    x = await bench.read(E0 + 0x9)
    assert (pc, x) == (131, 0), f"PC0 = {pc}, X = {x}; expected 131, 0"
