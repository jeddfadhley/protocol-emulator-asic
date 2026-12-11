# ST7735 4-line serial write on Chronium: notes

## Claimed grade: pass

All signalling (CSX, SCL, SDA, D/CX, every edge and its timing) comes from the
firmware on engine 0. The host only puts the message's fields into the TX FIFO:
- word 0: `cmd << 8 | len(data)` (the command byte and the number of parameter
  bytes, i.e. the length of the `data` field);
- then the parameter bytes, two per word, high byte first; when the count is
  odd the last word's low byte is 0 and is never sent.

That is 1 + ceil(n/2) words per message, under the limit (1 + n) + 4. finish()
makes no writes; it only reads STATUS and PC0.

## Programs

| File | Instructions |
|---|---|
| `st7735.pasm` (engine 0, CLKDIV 0) | 13 |

Pins: side-set (2 bits, base 8) drives CSX (8) and SCL (9); `out pins` drives SDA
(10); `set pins` drives D/CX (11). Autopull at 16 bits feeds the parameter
words; the header is taken with an explicit `pull block`, which also holds CSX
high and SCL low between messages (side-set is driven while stalled).

Timing at 50 MHz (1 tick = 20 ns):
- one bit is 4 ticks: SDA changes and SCL falls/stays low for 2 ticks, then SCL is
  high for 2 ticks → SCL 12.5 MHz, period 80 ns (≥ 66), high 40 / low ≥ 40 (≥ 15);
- SDA setup 40 ns and hold 40 ns around every rising edge (≥ 10);
- D/CX is set with CSX high (command) or 1 tick after the SCL fall that ends the
  command byte (parameters): setup ≥ 80 ns, hold ≥ 60 ns;
- tCSS = 60 ns (CSX falls, SDA set the next tick, SCL rises 2 ticks later);
- tCSH = 60 ns (last rise, 2 ticks high, 1 tick low, then CSX rises);
- CSX high between messages ≥ 60 ns (≥ 40).
One CSX-low window per message. If the FIFO runs dry inside a message (slow
host), the engine stalls on the autopull with SCL low and CSX low, before the
first bit of a byte, so it only stretches an SCL low phase.

## How I checked the waveform

- `check.py` (in this folder) is my own decoder and limit checker written from
  TASK.md: it finds CSX-low windows that start with a falling edge, takes SDA
  and D/CX on every SCL rise in a window, groups 8 rises into bytes, checks that
  D/CX does not change from the first rise to the fall after the 8th, that no
  window cuts a byte, that no rise falls outside a window, and checks tSCYCW (rise
  to rise and fall to fall), SCL high/low, SDA and D/CX setup/hold, tCSS, tCSH
  and tCHW. It then rebuilds the messages (D/CX low byte = new command) and
  compares them with what was sent.
- Ran `run_handin.py` with `--trace` on 5 random sets of 60 messages (0, 1-4,
  127, 128 or random 0-128 parameters, random bytes, last with none) and on a
  hand-written set (0x2A with 4 params, 0x01, 0x2C with 128 × 0xFF, 0x29): all
  PASS, host rule OK. Longest: about 114,000 clocks for 60 messages.
- Checked the checker: a changed expected message gives MISMATCH, and scaling
  the clock down (NS = 4) gives limit violations.
- `slowhost.py` runs the same hand-in with 150 idle clocks before every host
  access (about what SPI access on the RTL costs), so the FIFO underruns inside
  messages: PASS, 322,636 clocks for 60 messages (3,215 bytes).

## Hard, missing or unclear in the manual, and what I decided

- TASK.md "Host": whether the number of parameter bytes counts as "the
  message's fields as given". The firmware has to know where the command ends
  and the parameters stop, and len(data) is part of the `data` field, so I send
  it in the header word. I did not treat this as protocol work.
- programming.md "Assembler": `python3 -m pemu.asm --timing` fails here
  (`pemu.timing` is not in sw/pemu), so I worked out the timing from the source
  and checked it on the trace.
- isa.md section 1 / TASK.md: the pins power up low, so CSX is low before setup.
  setup() first sets CSX high with PIN_SET (allowed in setup) so the first
  transfer starts with a clean CSX falling edge. There are no SCL edges before that.
- programming.md "Syntax" does not say whether a label may sit after the last
  instruction (just before `.wrap`). I did not try it: at the end of each message
  I jump back to the `pull` label instead.
- isa.md does not say how the PC0 register (0x76) counts with ORIGIN; I load at
  origin 0, so `pull` is PC 0, which finish() polls together with the STALLED and
  TX-level bits of STATUS.
- Not tested on the RTL (not available here). The model is said to match it
  clock for clock; the slow-host run covers the slower host access.
