# Examiner notes: onewire_link (1-Wire link layer)

## Sources (from memory; no network in this session)
- Maxim/ADI Application Note 126, "1-Wire Communication Through Software":
  Table 2 (standard-speed delays A=6, B=64, C=60, D=10, E=9, F=55, G=0, H=480,
  I=70, J=410 us) and Figure 1 (reset/presence and write-1/write-0 slots).
- DS18B20 data sheet: "1-Wire Signaling" (Initialization Procedure, Write Time
  Slots: "All write time slots must be a minimum of 60 us in duration with a
  minimum of a 1 us recovery time between individual write slots"; data LSB
  first; "Transaction Sequence": every transaction starts with an
  initialization) and the AC table (tSLOT 60-120, tREC >= 1, tLOW0 60-120,
  tLOW1 1-15, tRSTL >= 480, tRSTH >= 480, tPDHIGH 15-60, tPDLOW 60-240 us).
- Book of iButton Standards (AN937), ch. 4: reset/presence, overdrive, ROM
  commands (0x33, 0x55, 0xCC, 0xF0, 0x3C, 0x69, 0xA5 Resume); and AN27 for the
  Dallas CRC-8 (used only to build realistic Match ROM codes).

## Choices
- **Settings.** Standard speed (decoder option overdrive = no). That is the
  default speed of every 1-Wire device and what the decoder starts in.
- **Role and message.** The chip is the bus master and only writes. One message
  is one transaction: reset, presence (from the peer), then the bytes in write
  slots, LSB first. Read slots are left out because their data comes from the
  slave and the decoder cannot tell a read-1 from a write-1. A presence-pulse
  slave model is included because a real bus always has one, and because it
  shows whether the master really releases the line (open drain).
- **Annotation class: `bit`.** It is the only class that carries the message's
  content (one text per slot). Resets and presence pulses are not in that class.
  To make sure each message gets its own reset, limits() checks the framing: the
  number of resets equals the number of messages, and the number of slots after
  each reset equals 8 x the bytes in that message.
- **First byte.** Always Skip ROM, Match ROM (plus an 8-byte ROM code with a
  valid CRC-8; one has serial FF..FF) or Resume. Overdrive Skip/Match (0x3C/0x69)
  are left out because the slave and the decoder would then switch to overdrive
  timing, which is a different task. The remaining bytes cover the full range:
  all-zero runs, all-one runs, 0x55/0xAA, random values. Lengths run from 1 byte
  (just Skip ROM) to 36 bytes (DS2433-style scratchpad write), with 12 messages
  per run and at most 240 bytes in total (an assert enforces this).
- **Payload bits.** 8 per byte, so the host gets n + 4 words for an n-byte message.
- **Clock.** 50 MHz. The shortest frame is about 1.6 ms, or 80k clocks, far
  below the 40M-clock threshold for lowering it.
- **MAX_CLOCKS** = 2 x (240 bytes x 8 x 120 us maximal slot + 12 x (960 us reset +
  960 us release)) + 2M clocks for host gaps = 27,344,000. synth() needs about
  4.5M clocks.
- **TAIL_CLOCKS** = 50,000 (1 ms). The decoder closes a slot 60 us after its fall.

## Limits (limits(), all in whole clocks)
| limit | value | section | the decoder alone |
|---|---|---|---|
| tRSTL | 480 <= t <= 960 us | DS18B20 AC table; 960 from AN937 | yes (error/warning) |
| first slot after reset release | >= 480 + 1 us | tRSTH + tREC | yes |
| tLOW1 | 1 <= t < 15 us | DS18B20 | yes |
| tLOW0 | 60 <= t < 120 us | DS18B20 | **no below 60**: 15..60 us decodes as 0 |
| slot fall to next fall | >= 60 + 1 us | tSLOT + tREC | only >= 60 |
| recovery between lows | >= 1 us | tREC | yes |
| presence present, <= 240 us | DS18B20 Initialization | open drain | no |
| one reset per message, 8n slots | DS18B20 Transaction Sequence | | no |
Some of these duplicate what the decoder already checks. limits() repeats them
so the report names the spec section. I probed each boundary: a value exactly
at the limit passes both the decoder and limits(), and 0.02 us (one clock)
outside it fails both.

## Decisions on points I was unsure of
- **First slot after reset at exactly 480.00 us.** The decoder's presence wait
  times out on the same sample as the falling edge and drops the bit. It then
  sets its "rise" at +480 us and wants 1 us of recovery, so it accepts the first
  slot only from 481 us. That equals tRSTH + tREC, which I read as the spec's
  intent: the first slot is a slot like any other, and every slot needs tREC
  before it. The limit is therefore 481 us. TASK.md states the 481 us limit
  explicitly. AN126's I+J = 480 us alone is too short. synth() uses 500 us.
- **tRSTL maximum.** DS18B20 gives only a minimum. I used 960 us from the Book
  of iButton Standards (longer resets can mask interrupt signalling). The
  decoder warns above 960 anyway, so this limit is not stricter than the judge.
- **tSLOT maximum (120 us).** It cannot be seen on the wire for a write-1 slot,
  because the end of a released slot is invisible, and idle time between slots
  is unbounded. So it is only enforced through tLOW0 < 120 us.
- **The peer's reset threshold (400 us).** This is internal to the device and
  not in the spec. Resets shorter than 480 us fail anyway.
- **Recovery after the presence pulse** (master released throughout) is not
  checked separately. The 481 us rule covers it.

## Broken waveforms (all must FAIL; all do)
- `msb_first`: bytes sent MSB first. The texts differ.
- `write0_low_30us`: write-0 low for 30 us (slaves sample at 15-60 us). It
  decodes as 0, and limits() catches tLOW0 < 60 us.
- `single_reset`: one reset for the whole run. limits() catches the framing.
- `no_rsth_wait`: first slot 200 us after the reset release. It violates tRSTH
  (decoder warning, and limits()).
- `push_pull_no_presence`: the master drives the line high after the reset, so
  the presence pulse is missing. limits() catches it.
- `short_slot_50us`: write-1 slots 50 us long. It violates tSLOT (decoder and
  limits()).
