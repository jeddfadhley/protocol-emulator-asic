"""SPI bursts increment ordinary register addresses but keep RAM_DATA streaming.

SPEC: isa.md 4 Host interface "The address then increments,
      except for the streaming ports (the FIFO port at offset `0xF` of an engine
      block, and `RAM_DATA`), so a burst can stream data."
CONFIDENCE: high
EXPECT: Raw write 0x48 with words 0x1234,0x5678,0x9ABC sets CRC,X,Y. Raw read 0xC8 returns those words in sequence. At RAM_ADDR=4 raw write 0x69 stores two consecutive RAM words and advances RAM_ADDR=6.
"""

async def test(bench):
    await bench.spi(bytes([0x48,0x12,0x34,0x56,0x78,0x9A,0xBC]))
    r=await bench.spi(bytes([0xC8,0,0,0,0,0,0]))
    await bench.write(0x68,4)
    await bench.spi(bytes([0x69,0xDE,0xAD,0xBE,0xEF]))
    a=await bench.read(0x68)
    await bench.write(0x68,4)
    v=await bench.spi(bytes([0xE9,0,0,0,0]))
    assert (list(r[1:]),a,list(v[1:]))==([0x12,0x34,0x56,0x78,0x9A,0xBC],6,[0xDE,0xAD,0xBE,0xEF]),(r,a,v)
