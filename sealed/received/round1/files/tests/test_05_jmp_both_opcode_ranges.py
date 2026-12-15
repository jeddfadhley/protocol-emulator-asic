"""Both JMP opcodes address the full six-bit relative PC.

SPEC: isa.md 3 "Opcodes 000 and 110 are the same JMP; the opcode supplies bit 5 of the
      target, so a jump reaches any of the 64 words."
CONFIDENCE: high
EXPECT: Raw 0xC01F jumps 0->63; raw 0x0001 jumps 63->1; 0xE03B sets X=27 at 1, then self-loop at 2.
"""

async def test(bench):
    words = [0xC01F,0xE03B,0x0002]+[0x0003]*60+[0x0001]
    await bench.load(0,words)
    await bench.start(1)
    await bench.clocks(20)
    x=await bench.read(0x49)
    assert x==27, x
