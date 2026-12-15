# Examiner notes: sle44xx (receive round)

## Sources
- Siemens/Infineon "SLE 4432/SLE 4442 Intelligent 256-Byte EEPROM with Write Protection
  Function and Programmable Security Code" data sheet (Siemens 07.95; later Infineon
  editions). Sections used: Transmission Protocol (Reset and Answer-to-Reset, Command Mode,
  Outgoing Data Mode, Processing Mode, Break), Commands (control codes, modes, clock counts),
  AC Characteristics. No network in this session: section names and numbers are from memory
  of the data sheet, not re-checked against a copy (see "Unsure").
- The sigrok decoder (decoder/sle44xx/pd.py) was used only to prove the signal (expected()).

## Who sends, who receives
The sender is the card **reader**: it drives RST and CLK and drives I/O while it enters a
command. The chip sits in the card's place and listens. A message is one command
`{"control", "address", "data"}` (3 bytes, 24 payload bits; W = 7 words per message).
I/O is shared: the card answers on it. Following "what a bus monitor would see when the
sender gets the normal reply", the signal includes a real SLE 4442's normal replies: ATR
A2 13 10 91 after reset, outgoing data after read commands, I/O held low during processing.
The receiver must ignore these, which is part of the real job (a monitor or card emulator
must tell command frames from card output). Card data bytes are random (random timing seed)
or 0x55/0xAA at the corners. The decoder needs only the three lines; there is no
receiver-only line.

Address and data are reported even for commands that ignore them (0x31 ignores both,
0x30/0x34 ignore data): they are on the wire, so the receiver can know them.

## Settings and annotation
- Channels: rst=ui_in[0] (bit 16), clk=ui_in[1] (17), io=ui_in[2] (18). ui_in[7] avoided
  (it affects the chip's power-up output levels).
- No decoder options. ANNOTATION = `cmd_data`: one text per command with code, address and
  (for writes and compare) data; it carries the most message content. The byte-level class
  would need 3 texts per message with no grouping; the data byte of read commands is not
  shown by `cmd_data` (accepted: the same serialiser sends all 24 bits, so a bit error would
  show in control/address of other messages too).
- 12 messages: all 7 SLE 4442 codes at least once, the rest random from the 7; address and
  data each drawn from {0x00, 0xFF, random, random}, and 0x00/0xFF forced to appear. Read
  main memory sometimes uses addresses 0xFC-0xFF so that some reads run to the end of memory.
- Clock 50 MHz. Longest possible signal (slow corner, all 12 commands processing 255 clocks)
  is about 12 x 282 x 142.9 us = 0.48 s = 24.2 M clocks < 40 M, so no lower clock needed.
  Selftest signals: 1.0-1.3 M clocks fast, 10-14.5 M slow.

## Timing parameters (all from AC Characteristics unless noted)
| parameter | random range | fast | slow |
|---|---|---|---|
| CLK frequency (per session) | 7-50 kHz, nominal kept 2 % inside | 50 kHz | 7 kHz |
| CLK high time | 9 us .. period-9 us (t_H, t_L >= 9 us) | 9 us | period-9 us |
| per-half-period jitter | +-2 %, clamped to >= 9 us | 0 | 0 |
| reader I/O change in low phase | 1 us after fall .. 1 us before rise | 1 us before rise | 1 us before rise |
| START/STOP edge in high phase | >= 4 us after rise, >= 4 us before fall | 4 us before fall | 4 us before fall |
| card output delay after CLK fall | 0.2-2.5 us | 2.5 us | 2.5 us |
| RST before / after reset clock | 4-20 us | 4 us | 20 us |
| break (RST high, CLK low) | 5-50 us | 5 us | 50 us |
| idle between operations | one low phase + 0-500 us | +0 | +500 us |
| bytes clocked out by 0x30 before break | 1-5 (or to end of memory) | 1 | 5 |
| processing clocks 0x38/0x39 | 124 or 255 (card: write, or erase+write) | 124 | 255 |

Fixed by the card, not varied: 0x33 processing 2 clocks, 0x3C 124 clocks, 0x31/0x34 read
32 clocks + 1. Jitter: the spec has none; real readers derive CLK from a crystal timer, so
I allow a small 2 % per-edge variation for robustness, inside the frequency and 9 us limits.
Idle gap: the spec gives no maximum for CLK resting low between operations; 0-500 us is what
reader firmware typically leaves. The reset timing (4-20 us) and break width (5-50 us) are my
reading of the reset/break timing diagram minimums plus real-reader slack.

## Unsure / decisions
- Exact AC-table numbers (9 us, 1 us, 4 us, 2.5 us) and processing clock counts (2/124/255)
  are recalled, not checked against a copy; they are the commonly quoted SLE 4442 values.
- Whether the first ATR bit appears after the reset clock's fall or after the first clock
  after RST: I put it on I/O after the reset clock's fall, which reads the same at the first
  rising edge either way.
- Read main memory: a full read from a low address is 2,000+ clocks; real drivers read what
  they need and abort with a break, so the signal does that (1-5 bytes), except near the end
  of memory where it reads to the end and gives the extra clock.
- The "one more clock" after a complete read: I release I/O high after the last data clock
  falls and then give the extra clock, so I/O is high before the next START.
- Idle gaps stretch the CLK low phase beyond 1/7 kHz between operations; the 7 kHz minimum
  matters for processing (the card times EEPROM writes from CLK), not for an idle bus.
