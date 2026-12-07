"""High reset strap initializes dedicated output values high and OE disabled.

SPEC: isa.md 1 Pins; 4 register map "`PIN_OE` resets to 0, so pins 0-7 float until
      configured. `PIN_OUT` resets to 0, except that pins 8-14 (`uo_out[6:0]`,
      which are always driven) take the level of `ui_in[7]` while reset is held"; "Reset 3 (both)."
CONFIDENCE: high
EXPECT: STRAP=1: PIN_OUT=0x7F00, PIN_OE=0; IMEM_SEL=3; ID=0x5045, VERSION=4. Physical pins0..14 all high due to release/pullups and strap.
"""

STRAP = 1
async def test(bench):
    got=[await bench.read(a) for a in (0x63,0x64,0x70,0x65,0x6E)]
    assert got==[0x7F00,0,3,0x5045,4],got
    assert bench.pins&0x7FFF==0x7FFF,hex(bench.pins)
