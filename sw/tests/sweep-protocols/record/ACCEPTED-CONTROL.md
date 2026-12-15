# The one accepted control, read

`controls.txt` gives 179 of 180 controls rejected. The accepted one is
`32 rate_3pct_decoder`: the decoder was told a rate 3 % higher than the
variant's nominal rate, and it still decoded every frame.

Variant 32 (`results.jsonl`, index 32): NRZ-S, 5-bit words, CRC-7, bit
stuffing after 7 ones, 442,816.3 bit/s nominal, so 112.91 clocks per bit at
50 MHz. The generator's chosen timing gives 112 clocks per bit
(`rate_err` 0.81 %, inside its 1 % limit), so the line already runs 0.81 %
fast, in the same direction as the control's error.

The decoder, told 1.03 x the nominal rate, expects 109.6 clocks per unit.
The net mismatch is therefore 2.17 % per unit, not 3 %. The decoder accepts
an edge at unit K when it lies within 1.5 % x K units plus a quarter unit
plus 2 clocks of where it expects it (`DEC_RATE_TOL`, `DEC_UNIT_TOL` in
`tools/protosweep.py`). A 2.17 % mismatch exceeds that only after about 40
units; this variant's frames are about 31 to 33 units long. So the frames
stayed inside the decoder's declared tolerance, and accepting them was the
decoder's correct behaviour. The control was too weak for this one short,
already-fast variant. It is not a fault in the chip, the generator or the
decoder, and nothing was rerun.

Read on 15 Dec 2026, after the record run; not part of the sealed files.
