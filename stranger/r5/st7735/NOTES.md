# Examiner notes: st7735 (Round 5)

## Spec used
Sitronix ST7735 datasheet V2.1 (the PDF the decoder's docstring links,
displayfuture.com/Display/datasheet/controller/ST7735.pdf), from memory (no network):
- 9.4 serial interface (4-line mode): CSX low enables, a CSX falling edge starts a transfer and
  CSX high resets the serial interface; D/CX low = command, high = parameter/data; SDA read on
  SCL rising edges; D7 first; 8 bits a byte.
- 10.1 / 10.2 system and panel command lists (codes, parameter counts).
- 10.4 serial interface AC characteristics (write): tSCYCW 66 ns, tSHW 15 ns, tSLW 15 ns,
  tSDS 10 ns, tSDH 10 ns, D/CX setup/hold 10 ns, tCSS 15 ns, tCSH 15 ns, tCHW 40 ns.
**Unsure:** the section numbers (9.4 / 10.4) are from memory of V2.1 and may be off by one
level; the names of the tables and the values are what I rely on. The values match the
ST7735S/ST7735R sheets as far as I remember them.

## Settings
- Pins: CSX 8, SCL 9, SDA 10, D/CX 11 (uo_out[0..3]); all driven only by the controller. No
  RESX: the decoder doesn't use it, and the hardware reset is not part of the serial stream.
- 4-line serial, SCL idle low (mode 0, what common ST7735 drivers use), MSB first. The bit rate
  is not fixed: the spec only gives a minimum cycle (66 ns, about 15 MHz), and the judge checks
  only spec limits. synth() uses 12.5 MHz (4 clocks per bit).
- Clock 50 MHz: a frame is at most 129 bytes, about 13,000 clocks at 12.5 MHz.
- No decoder options exist.

## Annotation class: "description"
The decoder has four classes: bits, command (one hex byte per command), data (one hex byte
per parameter) and description (one text per command: its name for the 37 commands it knows,
or "unknown" + the code + up to 127 parameter bytes). Description is the only class that
covers both the command byte and the parameters, so I chose it. Trade-offs I accepted:
- For commands the decoder knows, the parameter bytes don't appear in the text, so they are
  not compared (a firmware that drops or corrupts CASET's parameters would still pass the
  text check). To make up for this every message list includes real ST7735 commands the decoder
  does *not* know, whose parameters ARE compared: RGBSET 0x2D (128 parameters: the
  decoder shows the first 127 and "..."), GAMSET 0x26, TEON 0x35, one of VMOFCTR 0xC7 /
  WRID2 0xD1 / WRID3 0xD2, and a parameterless TEOFF/IDMOFF/IDMON. Parameter
  handling is the same in firmware for every command, so this still tests it.
- A command's text appears only when the next command byte arrives, so the last message
  never shows. messages() therefore always ends with a parameterless command; expected() lists
  all messages but the last. The last command byte must still arrive complete with D/CX low,
  or the one before it does not show; only its value is not checked.
The "data" class would check every parameter, but it would miss a dropped command byte, a
wrong command code and every parameterless command, which I think are the more likely mistakes.

## Messages
`{"cmd", "data"}`, 11-14 per run: the fixed set above plus CASET, RASET, RAMWR (2-48 bytes,
16-bit pixels), GMCTRP1/GMCTRN1 (16), 1-4 random extra commands from the pool, shuffled, and a
parameterless closer. Parameter values cover the full 0-255 range with extremes
(00, FF, 80, 01, 7F, FE, 55, AA) favoured; fields of 4 or more bytes always include 00 and FF.
I used full-range values even where the spec reserves bits, since the transmitter does not care.
Left out: SWRESET/SLPIN/SLPOUT (the spec requires waits of 5-120 ms after them, which
are command semantics rather than wire timing and would make the run hundreds of times
longer), and read commands (the display would have to drive SDA).
Payload bits = 8 x (1 + parameters): command code plus parameter bytes. D/CX and CSX are
framing.

## Limits (all spec minimums, section 10.4, write; clock-exact at 20 ns)
tSCYCW >= 66 ns -> 4 clocks between SCL rising edges (and between falling edges) inside CSX low;
tSHW/tSLW >= 15 ns (1 clock, always true); SDA and D/CX setup/hold 10 ns around each rising
edge -> neither may change on the clock SCL rises; tCSS 15 ns -> CSX low at least 1 clock
before the first rising edge; tCSH 15 ns -> CSX rises at least 1 clock after the last rising
edge; tCHW 40 ns -> CSX high at least 2 clocks before the next fall.
Also from 9.4 (structure rather than timing): every SCL rising edge read must be inside a
CSX-low window opened by a falling edge; CSX must not rise mid-byte; D/CX must not change
from a byte's first rising edge through the falling edge that ends its 8th bit. **Unsure:** the
datasheet times D/CX against SCL rising edges; holding it through the last falling edge is
my reading of the 4-line write figure (D/CX covers the whole byte). The decoder also samples
D/CX at that falling edge, so a firmware that changes it there would fail anyway. TASK.md
states this rule.
No maximum rate or idle limits: the spec gives none. MAX_CLOCKS 2,000,000: the worst case
is about 300 bytes. Even at 1 MHz SCL (400 clocks/byte) plus host transfers (about 128+
clocks per 16-bit word on the RTL SPI) that is under 250k clocks, so 2M is a margin of
more than 8x. TAIL_CLOCKS 2,000: the decoder needs no idle time to close anything.

## Broken waveforms
- lsb_first: bytes shifted LSB first (decoder texts differ).
- scl_60ns: SCL 1 clock high, 2 low = 60 ns < tSCYCW (limits).
- sda_no_setup: SDA changes on the same clock SCL rises, e.g. data out and clock side-set in one
  instruction (limits, tSDS; the decoder alone would accept it).
- cs_high_20ns: CSX high for only 1 clock between commands (limits, tCHW).
- dc_changes_at_last_fall: D/CX for the next byte set on the clock of the previous byte's 8th
  falling edge (decoder reads the command as data, and limits).
