# Examiner notes: st7735 (receive round)

## Sources
- Sitronix ST7735 datasheet (the one the decoder names, displayfuture.com mirror), and the closely
  related ST7735R / ST7735S datasheets, from memory (no network here). Sections used, by title:
  "Serial interface" (4-line serial, write mode; data transfer break and recovery; data transfer
  pause), "AC characteristics - serial interface" (write timing table), "Command list" (system
  function and panel function commands, with parameter counts).
- I am not sure of the exact section numbers across datasheet versions, so TASK.md cites by title.
- Timing values I rely on (write): tscycw >= 66 ns, tshw >= 15 ns, tslw >= 15 ns, tsds >= 10 ns,
  tsdh >= 10 ns, D/CX setup/hold >= 10 ns, tcss >= 15 ns, tcsh >= 15 ns, tchw >= 40 ns. The CS
  setup/hold figures are the ST7735R/S ones; I recall some versions quoting larger read-mode values
  (60-65 ns). Read values do not apply to writes; if the plain ST7735 table were larger for writes,
  my CS setup/hold minimum of 20 ns would be tighter than spec. I judged it unlikely and it only
  affects how soon SCL moves after CSX falls / before CSX rises.

## Settings
- Decoder st7735 has no options. Channels: cs = ui_in[0] (bit 16), clk = ui_in[1] (17),
  mosi/SDA = ui_in[2] (18), dc = ui_in[3] (19). Four lines, all fit on ui_in.
- 4-line serial, write only, SPI mode 0 (SCL idles low, sample on rising edge), MSB first: this is
  how every common MCU driver talks to these panels. Mode 3 is not used: the decoder can only
  finish a byte on a falling edge after the sample, which mode 3 does not give for the last bit.
- 50 MHz chip clock. Longest signal (slow corner, ~300+ bytes at 1 MHz) is ~0.2 M clocks, far
  under 40 M.

## Messages
- One message = one CSX-low frame = one command byte (D/CX low) + 0..256 parameter bytes (D/CX
  high): `{"cmd": int, "params": [int, ...]}`. Decision: the sender raises CSX after every command
  with its parameters and never inside a message (Adafruit-style drivers do exactly that). The
  datasheet's "pause" (CSX high between bytes) is legal but would make the end of the last message
  unknowable to a listener, so it is not used; stated in TASK.md.
- 12 messages per test: always a NOP (cmd 0x00, no params), another no-parameter command, a long
  memory write (200-256 bytes), a 1-byte memory write, a gamma table (16 params), PWCTR6 0xFC
  (highest command) with all-0xFF params, CASET/RASET with all-zero params, MADCTL with 0x55 / 0xAA
  / 0x80 / 0x01; the rest drawn from the write commands of the command list with their real
  parameter counts (memory write 1-64 bytes, RGBSET 128). Parameter bytes are uniform with 10 %
  each forced to 0x00 and 0xFF. Read commands are excluded (the display would drive SDA).
- Payload bits = 8 x (1 + params): command byte plus data bytes.

## Annotation class
- `data` (one text per parameter byte, D/CX high). It carries far more of the content than the
  `command` class (one byte per message), and the description class drops data of known commands
  and never shows the last command. Data texts also prove D/CX (a byte with the wrong D/CX would be
  missing). My scratch check (.tmp/check.py) also verifies the `command` texts and decodes frames
  independently over 33 seeds x 5 timings: all equal the messages.

## Timing (clocks of 20 ns; spec minimum rounded up to whole clocks)
| parameter | random range | fast / narrow corners | slow | spec |
|---|---|---|---|---|
| SCL rate per message | 4-50 clocks (12.5-1 MHz) | 4 | 50 | tscycw >= 66 ns; no maximum (static interface); 1 MHz is the slow end of real MCU drivers |
| duty per message | 25-75 % | 50 % (fast), 1+3 (narrow_high), 3+1 (narrow_low) | 50 % | tshw, tslw >= 15 ns |
| edge jitter | +-1 clock per phase, clamped so each phase >= 1 and each rise-rise / fall-fall >= 4 | none | none | same |
| SDA change point | anywhere in the SCL-low phase, >= 1 clock before the rise | last clock (min setup) | first clock | tsds, tsdh >= 10 ns |
| D/CX change | >= 1 clock after last fall, >= 1 before next rise | min setup | max setup | D/CX setup/hold >= 10 ns |
| extra SCL low between bytes | 0-100 (0-2 us) | 0 | 100 | none; real drivers: 0 (DMA) to ~2 us (polled) |
| CSX fall -> first rise | 1-50 (20 ns-1 us) | 1 | 50 | tcss >= 15 ns |
| last fall -> CSX rise | 1-50 | 1 | 50 | tcsh >= 15 ns |
| CSX high between frames | 2-250 (40 ns-5 us) | 2 | 250 | tchw >= 40 ns; upper end = driver overhead |

Where the spec gives only a minimum (gaps, slowest clock), the upper end is what real drivers
produce (software overhead of a few us; no padding). Corners: `fast` (everything at minimum, 50 %
duty), `slow` (1 MHz, all gaps at maximum, earliest data changes), `narrow_high` (fast with 20 ns
SCL high pulses), `narrow_low` (fast with 20 ns SCL low phases, SDA changing on the falling edge).

## Idle and reply
- Idle: CSX high, SCL low, SDA low, D/CX high. Between frames SDA and D/CX keep their last level
  (D/CX goes low for the next command while CSX is high).
- No reply exists in ST7735 writes; the signal is exactly what a monitor sees. No receiver-driven
  line is needed.

## Unsure
- Exact datasheet section numbers and the plain-ST7735 CS setup/hold figures (see above).
- 12.5 MHz is the fastest whole-clock rate within 66 ns; real ST7735 users run up to ~15 MHz,
  which a 50 MHz sample grid cannot represent without a sub-66 ns cycle.
