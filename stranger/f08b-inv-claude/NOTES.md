# f08b — SWL-4 sender

## Claimed grade: pass

The firmware makes all of the signalling. That covers the STB pulses and their widths (40 short or 80 long, chosen by nibble bit 3), the D0..D2 levels and when they change (30 before each rise, 30 after the last fall back to 0), the low time of 60 between pulses, nibble order (high nibble first), the framing (2B+2 pulses, check byte last), the gap between messages, and the rotate-XOR check byte (start value 0xA5).

The host gives only the message's values:
- the byte count B;
- the bytes, two per 16-bit word (first byte in bits 15..8).

It writes them into packet RAM (RAM_ADDR, the data words, then one DMA0 write). That is ceil(B/2)+3 writes per message, under the B+4 limit. The host computes nothing about timing, coding or the check.

## Programs

- `swl4_tx.pasm`: **51 instructions**, engine 0, CLKDIV 0 (1 tick = 1 sample), one page.
  - STB is driven by `set pins` (SET_BASE 0). D0..D2 are driven by `mov pins, isr` (OUT_BASE 1, OUT_COUNT 3).
  - Settings: AUTOPULL with threshold 16, MSB-first shifting, CRC_IN on.

How the check is computed: the CRC unit uses CRCPOLY = 0x0100, with the check value held in CRC[15:8]. Each `in v,1` then does c = rotl8(c) ^ v at bit 0. Feeding one 0 bit (`in null,1`) and then b7..b0 gives c = rotl(c) ^ b, which is the spec's step. The start value 0xA5 is built in firmware by feeding 1,0,1,0,0,1,0,1 into a cleared CRC. Each nibble's bits pass through X: `out x,1` then `in x,1` feeds the check and builds ISR[2:0] = D2 D1 D0. Bit 3 picks between the long and short code paths. For the check byte, the firmware does `mov osr, crc`.

Timing (exact, in ticks): data change T, rise T+30, fall T+70 or T+110, next data change at fall+30. After a message, D returns to 0 at fall+30. The firmware then waits 384 more ticks before it takes the next message, so the gap from the last fall to the next rise is at least 475.

## How I checked the waveform

1. I ran `stranger/kit/run_tx.py f08b` with `--trace` on 9 message sets:
   - set 1: fixed cases ([60,167], [0], 16×0xFF, 16×0x00, [165], 0..15, …);
   - sets 2–9: random, 8–16 messages of 1–16 bytes each (`mkmsgs.py`).
2. I wrote `check.py`, a strict decoder taken directly from the spec's receiver steps 1–8:
   - pairs each rise with the next fall;
   - width windows 33..47 and 71..89;
   - low-time windows 52..68 and ≥250;
   - keep-out of ±12 samples for data edges;
   - pulse count even and 4..34;
   - rotate-XOR check;
   - cut-off at the end, and first/last sample all 0.

   All 9 sets decode to exactly the messages sent, with no errors. Measured values: widths {40, 80} only, low times {60} inside messages, gaps of 475.
3. The trace of [60,167] matches TASK.md's worked example edge for edge: D change, rise 30 later, widths 40/80/80/40/40/80, data back to 0 at fall+30.
4. `slowrun.py` adds 220 or 1000 idle clocks before every host access, to stand in for the RTL's SPI. All sets still decode exactly, and every low time inside a message is still 60. The DMA loads each message before it starts, so the engine never waits mid-message. Only the gaps between messages get longer (up to about 11,600 at 1000 clocks per access).
5. The host-word rule was OK in every run.

## Decisions I was unsure of, and gaps in the manual

- **Gaps longer than 800.** TASK.md says the sender's gap is "300 to 800 nominal", but receiver step 3 accepts any L ≥ 250. The firmware's own gap is 475. If the host is slow (SPI on the RTL), the gap gets longer because no message has arrived yet. The host overlaps the next message's RAM write with the current message's transmission (it waits only until the previous DMA count is 0), so most gaps stay at 475. I treated the longer gaps as allowed, since the receiver algorithm "decides every case".
- **Byte count from the host.** The length is part of the message's value. The firmware works out the pulse count (2B+2) from it.
- **isa.md 2.3 (CRC unit).** It does not say that `in null,1` feeds a 0 bit when CRC_IN is set. "Every completed IN src,1 feeds its bit" implies it, and I confirmed it in `sw/pemu/model.py`. Using the CRC unit for a rotate-XOR (poly x^8+1) is not in the manual; I worked it out from the LFSR formula.
- **isa.md has no XOR, shift or rotate on X/Y.** That is why the check has to go through the CRC unit.
- **isa.md 3a / register map.** The DMA0 short form's COUNT readback ("at most 254") is how `send()` knows the previous message is all in the FIFO. The manual does not say outright that COUNT reads 0 once the transfer is finished; I relied on the model.
