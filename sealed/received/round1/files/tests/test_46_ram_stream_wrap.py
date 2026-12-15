"""RAM_DATA streams across the 127-to-0 address boundary.

SPEC: isa.md 3a "a write stores the word at `RAM_ADDR`
      and increments it; a read returns the word at `RAM_ADDR` and increments it
      when the word commits (an aborted read does not advance). Addresses wrap at
      128."
CONFIDENCE: high
EXPECT: Starting at 126, four writes occupy 126,127,0,1, then address=2. Reading from127 gives second, third and fourth words, then address=2.
"""

async def test(bench):
    await bench.write(0x68,126)
    await bench.write_burst(0x69,[0xA126,0xB127,0xC000,0xD001])
    a=await bench.read(0x68)
    await bench.write(0x68,127)
    words=await bench.read_burst(0x69,3)
    b=await bench.read(0x68)
    assert (a,words,b)==(2,[0xB127,0xC000,0xD001],2),(a,words,b)
