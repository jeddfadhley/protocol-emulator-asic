"""MOV PC and OUT PC select low six bits, including targets above 31.

SPEC: isa.md 3 "`OUT PC` and `MOV PC` take the low 6 bits of their value."
CONFIDENCE: high
EXPECT: X=0xFFA2 -> PC34; OSR=0xFFED, OUT right 16 -> PC45; at 45 SET Y,29. All unintended addresses loop at PC3.
"""

async def test(bench):
    words=[0x0003]*64
    words[0]=0xA0A1  # MOV PC,X
    words[34:36]=[0x80A0,0x60A0]  # PULL block; OUT PC,16
    words[45:47]=[0xE05D,0x0002]  # SET Y,29; halt
    await bench.load(0,words)
    await bench.write(0x49,0xFFA2)
    await bench.write(0x44,2)
    await bench.write(0x4F,0xFFED)
    await bench.start(1)
    await bench.clocks(40)
    y=await bench.read(0x4A)
    assert y==29,y
