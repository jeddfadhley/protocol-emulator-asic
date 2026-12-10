# em4305 examiner notes

## Sources
- EM Microelectronic, EM4305 datasheet ("EM4205/EM4305 512 bit RO/RW
  contactless identification device"),
  https://www.emmicroelectronic.com/product/lf-animal-ids/em4305. I used its
  reader-to-tag (downlink) parts: First Field Stop, write bit coding, command
  format, Login / Write Word / Protect commands, and the data block with row
  and column parity. I had no network, so I worked from memory of that
  document. Where I am unsure, it is noted below.
- I read the sigrok decoder (decoder/em4305/pd.py) only to learn what the
  judge can see. Nothing from it is in TASK.md.

## What the decoder sees, and the line I chose
The decoder's single channel is the reader's antenna drive. It treats any
constant level longer than 12 RF periods as a field stop. Shorter edges
are carrier. So I fixed the line as a logic-level 125 kHz carrier
(200 clocks high, 200 low) for "field on", and a low pin for "field off",
on pin 8 = uo_out[0]. The chip only transmits; the tag's answer is load
modulation on the same coil and is not part of this test (no peers()).

Clock: 50 MHz. One command is about 0.75 M clocks, far below 40 M.

## Settings
- Field 125 kHz (the decoder's and the datasheet's usual carrier).
  All decoder options are set to their defaults explicitly.
- Bit = 32 RF periods (datasheet, write bit coding).
- The decoder only decodes a 0 coded as "field on first, gap at the end of
  the bit". It measures the field-on time since the previous gap: 15..27 RF
  means a 0; more than 32 means floor(t/32) ones, and a following 0 only if
  that gap lasts 15..27 RF. (Proxmark-style "gap first" coding decodes in
  the wrong order.) So a 0 = 16 carrier cycles + a 16-RF write gap, and a 1
  = 32 cycles. 16/16 sits inside the decoder's window. I am not certain
  the datasheet's nominal split is exactly 16/16; it is my decision.
- FFS = 55 RF periods (the common reader value; the datasheet minimum is
  around 40, which is the decoder's threshold too).
- Before every FFS and after every command: at least 400 RF periods of
  field. The datasheet requires the field to stay on while the tag powers
  up, executes and answers. The 400 is my choice: above the decoder's
  300-RF "end of command" detection, with room to spare.

## Limits (limits()) and why
- Carrier period 396..404 clocks (125 kHz +-1 %), high half 180..220. The
  datasheet times everything in RF periods of the field itself, so I fixed
  the field at 125 kHz with a small tolerance and a sane duty cycle. This
  tolerance is my choice, not a datasheet figure.
- FFS 55 +-1 RF and write gap 16 +-1 RF. The off time is the low time
  minus the 200-clock low half of the last cycle. +-1 RF period is my
  reading of how precisely a tag that counts RF clocks resolves a gap. The
  decoder accepts everything in these windows (checked with edge cases:
  cycles of 396/404 clocks, gaps of 15 and 17, FFS of 54 and 56,
  1000-cycle field time, pin starting high or low).
- Exactly 16 + 32k carrier cycles between two field stops of a command.
  This is the 32-RF bit time; cycle counts are whole, so no tolerance.
- At least 400 RF periods of field before each FFS and after each command.
  No other field stops. The first run of the trace (before firmware starts)
  is exempt.
- Check fields. The decoder reports row/column parity failures only under
  the "opcode" class, which is not the judged class, and those texts do not
  contain "error". So limits() rebuilds the bit stream from the gaps and
  compares it with the datasheet's command format for the message: header
  0, command code and parity, address zero bits and parity, row parity,
  column parity and stop bit. This goes beyond pure timing on purpose;
  without it a wrong-parity transmitter would pass.

## Annotation class
"address" (class 9). For Write it carries "Addr: n" and all four data rows,
and for Login and Protect all four rows: 36 or 32 of the message's bits.
"opcode" carries only the command name and parity verdicts. "bitrate"
carries only some addresses or the login password. The decoder prints each
row as an 8-bit number whose MSB is the row's first transmitted bit
(D0, D8, ...). expected() therefore bit-reverses each byte of the word. The
programmer is told the datasheet order (D0 first), not this.

## Messages
Twelve per test: Write (addr 0..15, any 32-bit word), Login (32-bit
password) and Protect (32-bit word). Always included: write
0xFFFFFFFF to address 0, write 0 to address 15, protect 0xFFFFFFFF, and a
login. The rest are random, sparse, dense or patterned words.
Decoder limitation: it closes a command after 300 RF periods without a gap,
so a run of 9 or more 1 bits on the wire (possible across a row boundary,
e.g. a login of 0xFFFFFFFF) cannot be judged. messages() redraws such
messages. The datasheet allows them; the test just avoids them, and
TASK.md does not mention it. Read Word (12 bits, can end in a 1) and
Disable are left out: the decoder shows nothing for them.
Payload bits: 3 command bits + 4 address bits (write) + 32 = 35 or 39 (9 host words).

## MAX_CLOCKS / TAIL_CLOCKS
A command is up to 55.5 + 57 x 32 = 1880 RF of frame plus at least 400 RF of field:
about 0.9 M clocks. 12 messages is about 11 M (synth: 10.6..11.0 M). MAX_CLOCKS = 30 M
gives more than 2x, also for slow host turnaround. TAIL_CLOCKS = 200,000
(500 RF) lets a transmitter that leaves the carrier running after finish()
meet the 400-RF after-field and lets the decoder close the last command.

## Broken waveforms
- short_write_gap: 12-RF write gaps (28-RF zeros). Caught by the limits and,
  mostly, by the decoder.
- msb_first_data: each data byte sent MSB first (parity consistent). The
  decoder texts differ.
- odd_row_parity: odd instead of even row parity. Caught by the limits'
  check-field comparison, and often by the decoder (longer 1 runs).
- short_field_before_ffs: only 200 RF of field between commands. The
  decoder never closes a command; the limits flag it as well.

## Unsure
- Exact datasheet nominal values (0 = 16 on / 16 off, FFS 55) and their
  official tolerances. I chose values inside the decoder's acceptance and
  stated them in TASK.md as fixed settings.
- Protect frame = header 0 + 1100 + 45-bit data block, like Login.
