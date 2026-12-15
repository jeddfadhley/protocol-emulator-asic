# Examiner notes: dsi (Round 5)

## Which protocol
sigrok's `dsi` decoder is Tridonic's **Digital Serial Interface** (lighting,
1991), the predecessor of DALI, not MIPI DSI. One frame carries one 8-bit
dimming level; there is no addressing and the gear never answers.

## Sources relied on (from memory; no network here)
- Tridonic's DSI technical description: bus idles high (powered by the
  controller side), the controller sends by pulling the bus low; one frame =
  start bit + 8-bit level, MSB first; bi-phase (Manchester) at 1200 Bd; stop
  bits / idle high between frames. DSI's own document is not freely
  published, which is why the sheet says the sheet fixes details.
- IEC 60929 Annex E (the original DALI annex) / IEC 62386-101 ed.1, which
  took over DSI's physical layer: bi-phase coding with "1 = rising edge
  mid-bit", bit timing tolerance +-10 %, 2 stop bits.
I could not check section numbers offline, so TASK.md names documents and
annex/topic, not clause numbers.

## Decisions
- **Bit rate.** 1200 Bd bi-phase = half-bit 833.33 us, bit 1666.7 us (600
  bit/s). This is the decoder's own constant (bit 1666.7 us) and agrees with
  "1200 Bd" counted in bi-phase symbols. Stated in clocks in TASK.md:
  41,666.7 clocks per half-bit at 50 MHz. The clock stays 50 MHz (a frame is
  ~1 M clocks, far below 40 M).
- **Polarity.** `active-low` = the pin carries the bus voltage, idle high,
  which is how the spec describes the bus. (The decoder's default
  `active-high` would mean the pin is the inverted drive of a bus transistor;
  both are real, I chose the one where the pin equals the spec's bus level,
  so the sheet needs no inversion.) Analysing the decoder: its idle level is
  the "1" level, it takes the first edge from idle as the **middle** of the
  start bit, a bit's value is the second-half level, and the start bit
  therefore always decodes as 0. TASK.md states this as: value = level in
  the second half (1 = rising mid-cell, the IEC 60929 convention), start bit
  = 0 (first half equals idle). Unsure: whether real DSI calls its start bit
  0 or 1; a DALI-style start bit (low first half) is misaligned by half a
  bit in this decoder, so the sheet fixes the start bit explicitly.
- **Annotation class `raw`.** It holds "Startbit: 0" and "Data: XX" (the
  whole byte). `level` holds only value/2.55 truncated to a percent, which
  loses information (256 values -> 101). Expected per message: the start
  bit text then the data text (sorted by start sample).
- **Messages.** One int 0..255. Each test draws 6 of the extremes
  {00, FF, 01, 80, 7F, FE, 55, AA} plus random bytes, 10-16 messages total,
  shuffled. Payload bits = 8 (the level byte), host budget 1 + 4 = 5 words.
- **Frame lengths.** 17-bit frames are recognised by the decoder but give no
  data text; DSI is 8-bit, so only 9-cell frames are used.

## Limits (the decoder only follows levels and re-times on every edge)
- Half-bit run 833.33 us +-10 %, double-half run 1666.7 us +-10 %, inside a
  frame (bit timing tolerance, IEC 60929 Annex E). Every run in a frame must
  be one of those; a falling edge from idle starts a 9-cell frame walk.
- 2 stop bits: from the end of a frame's last cell (last mid-cell edge +
  one nominal half-bit) to the start of the next start-bit cell (first
  falling edge - one nominal half-bit) >= 4 half-bits less 10 % (3.0 ms).
  Same before the first frame (from the first moment the pin is high; a low
  pin before setup() is ignored) and after the last (the tail covers it).
  I applied the bit tolerance to the stop time so a transmitter whose whole
  clock is 10 % fast still passes. Longer idle is allowed.
- Not checked: DALI's 22 Te forward-forward settling time, since I do not
  know DSI to require it; frame repetition rates (DSI gear may expect the
  level refreshed, not a transmitter timing rule).

## Clock budget
Correct frame = 18 + 4 half-bits = 0.917 M clocks; 16 frames = 14.7 M.
MAX_CLOCKS 40 M (> 2.7x). TAIL_CLOCKS 300,000 (7.2 half-bits: covers the
stop bits and the decoder's 2 timed-out halves that close a frame).

## Broken waveforms
- `lsb_first`: level bits LSB first (data texts differ).
- `bit_time_12pct_slow`: half-bit 933 us, 12 % slow; decodes correctly,
  caught by the bit-timing limit.
- `one_stop_bit`: frames 1 bit apart; decodes correctly, caught by the
  stop-bit limit.
- `double_bit_rate`: "1200 Bd" read as 1200 bit/s (half-bit 416.7 us,
  DALI's rate); the decoder drops the frames.

## Checks done
Selftest; plus by hand: +-9.9 % bit time passes, exactly 4 half-bits of
stop passes, 3 fails, a pin low for 30,000 clocks at power-up passes, long
idle passes.
