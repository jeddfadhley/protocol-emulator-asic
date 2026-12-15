# em4305 receive round: examiner's notes

## What is tested
The sigrok `em4305` decoder reads the **reader-to-tag (downlink)** side of EM4205/EM4305:
commands the reader sends by switching its 125 kHz field off briefly ("field stops").
The line is the coil signal as a logic analyser sees it: a carrier square wave while the
field is on, constant low while it is off. So the sender is the reader; the programmer's
firmware is a monitor beside it.

Sources (from memory, no network): EM Microelectronic EM4305 datasheet,
"Reader to EM4305 communication" (First Field Stop, write-mode bit coding, bit length
32 FC), "Commands" (Login, Write Word, Read Word, Protect, Disable frame layouts, even row
parity, column parity, final 0). The datasheet's exact numbers for t_on/t_off are not
something I can check offline; see "Unsure" below.

## Settings
- `DECODER = "em4305"`, `CHANNELS = {"data": 16}` (ui_in[0]); ui_in[7] avoided (power-up pin).
- `OPTIONS`: `coilfreq = 125000` (the standard LF RFID carrier, the decoder default);
  `em4100_decode = "off"` (only affects class-10 texts, not the class judged). The decoder's
  timing-window options are left at their defaults.
- `ANNOTATION = "bit_value"`: one '0'/'1' per received bit, in order. It carries the whole
  message (command, address, data, parities). The alternatives lose content: `address`
  shows address and data bytes but not the command; `opcode` shows the command name and
  parity checks only; `bitrate` shows passwords/config only for some addresses.
- `SAMPLERATE = 50e6`. A signal is ~8.8-11.6 M clocks for 12 messages; no need to lower it.

## Messages
12 per test: 2+ login, 4+ write, 3 read (one address with odd parity, so the frame ends in a
'1'; one with even parity), protect, disable (data all ones, as the spec's Disable sends),
plus one random login/write/protect. Addresses 0 and 15 always occur; data includes 0,
all ones (write with an even-parity address), 0x55555555/0xAAAAAAAA, rows of 8 ones
(0x7F7F7F7F / 0xFE00FE00 / 0x00FF00FF), and random words. Shuffled.
Message = `{"cmd", "addr"?, "data"?}`; payload = 3 + 4 (addr) + 32 (data) bits.
Data bit order: D0 first in row 0 (datasheet: words sent LSB first). The judged class is
per-bit, so this mapping only matters for the TASK.md definition, which the hidden test
uses consistently (`frame_bits`).

**Restriction (decoder limit, not the spec):** the decoder closes a frame ("write mode
exit") once 300 FC pass without a field stop, so a run of 9 or more '1' bits on the wire
(9 x 32 + t_on > 300 FC) cannot be shown by it. Messages are therefore drawn (rejection
sampling) with at most 8 consecutive '1's on the wire. E.g. login with data 0xFFFFFFFF
(cmd parity 1 + 8 ones = 10) never occurs. A real tag accepts such frames; the receiver
spec in TASK.md does not depend on this limit.

**Trailing '1':** a Read Word frame whose address parity is 1 ends in a '1' with no field
stop after it; on the wire it merges with the steady field. The decoder therefore shows
only the bits up to the last '0' for such frames; `expected()` does the same. The receiver
knows the read frame is 12 bits and can supply it (the parity is a check field anyway).

## Signal model (stimulus) and timing ranges
Per frame: steady field (IDLE_ON) -> FFS -> bits. '1' = field on 32 FC; '0' = field on
t_on then off t_off. Field on = whole carrier cycles starting with a rising edge; a stop
starts at the end of a cycle (line low). The judge decoder measures: '0' on-time
(t_on - 1 + duty) must be in (15, 27) FC; stop length > 12, and after a run of '1's in
(15, 27); FFS > 40; inter-frame field > 300.

| parameter | range | basis | fast | slow |
|---|---|---|---|---|
| carrier frequency | 125 kHz +-1 %, per signal | spec gives 100-150 kHz operating range for the tag, no reader tolerance; +-1 % is what free-running/LC-tuned LF readers hold (crystal readers are far tighter) | +1 % | -1 % |
| carrier duty on the line | 40-60 %, per signal | comparator threshold on the coil; no spec | 40 % | 60 % |
| edge jitter | +-2 samples (40 ns) per edge | comparator noise; no spec | alternating +-2 | alternating +-2 |
| FFS | 50-60 FC, per frame | datasheet FFS ~55 FC typ | 50 | 60 |
| '0' t_on | 17-21 FC, per frame base, +-1 per bit | datasheet write coding (field on before the stop); common reader value 18 FC | 17 | 21 |
| '0' t_off | 18-24 FC, per frame base, +-1 per bit | datasheet field-stop length; common reader value 23 FC | 18 | 24 |
| '1' | 32 FC exactly | datasheet: downlink bit = 32 FC; the tag counts cycles | 32 | 32 |
| steady field before first FFS / between frames / after last | 330-600 FC | tag power-up and answer time (Read reply, Login/Write ack); 330 is just over the decoder's 300 FC frame close | 330 | 600 |
| field-off lead-in | 1200-4000 samples | monitor starts before the reader powers the field; >=1000 idle samples and < 40 FC | 1200 | 4000 |

Margins at the worst corners (computed and checked with the decoder): '0' on-time
16.2-20.8 FC in (15, 27); stop 18.2-24.9 FC in (15, 27); runs of 8 ones + t_on stay in
[256, 288) and under 300 FC.
"fast" = high carrier, short duty, shortest FFS/t_on/t_off/idle; "slow" = the opposite.

## Reply
The chip only listens. The tag's answers (Read data, Login/Write acknowledge) are load
modulation on the coil and do not change the logic-level carrier, so the monitor sees only
the steady field during them. The signal does not wait for anything.

## Unsure
- Exact datasheet values of t_on/t_off and FFS: from memory (and consistent with common
  reader firmware: FFS 55, stop 23, field-on 18). The ranges given sit inside the windows
  the tag accepts as I recall them (field-on before a stop 15-27 FC). The '0' is therefore
  not 32 FC long (18 + 23 = 41 nominal); the tag recovers '1's by counting 32-FC periods of
  field between stops, which is how TASK.md describes it.
- Command code bit order (login = 0,0,1 first-to-last) and data LSB-first: from memory of
  the datasheet frame figures.
- Disable's data word = all ones: from memory of the datasheet.
- Verified: `python3 stranger/kit/selftest.py stranger/em4305/hidden.py` -> SELFTEST OK;
  also 17 further seeds x {random, fast, slow} decoded exactly.
