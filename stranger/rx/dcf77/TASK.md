# Task: DCF77 time-code receiver on Chronium (receive round)

**Protocol.** DCF77, the German long-wave (77.5 kHz) time signal: its amplitude-modulated time code. Public spec: PTB, "DCF77 time code", https://www.ptb.de/cms/en/ptb/fachabteilungen/abt4/fb-44/ag-442/dissemination-of-legal-time/dcf77/dcf77-time-code.html, and PTB-Mitteilungen 119 (2009) no. 3, "Zeit- und Normalfrequenzverbreitung mit DCF77" (sections: amplitude modulation, time code). The facts below are the ones the judge relies on.

**Your role.** Receiver of the demodulated time code (as a DCF77 receiver module delivers it). Listen only: the chip must never drive a signal pin. DCF77 is a broadcast; there is no reply.

**Chip clock.** 50 kHz (one clock = 20 us): a message takes a minute, so 50 MHz cannot fit the 40M-clock limit.

**Pins.** The demodulated signal on ui_in[0]. Idle (full carrier) = low; high = carrier amplitude reduced (the second marks).

**Settings fixed for this test.** The standard DCF77 time code: 1 bit per second, coded in the length of the reduction at the start of the second; 59 bits a minute.

**One message** is one minute's time code: a dict of these int fields (s = second number): `special` 0..16383 (s1-s14 as a 14-bit number, s1 = bit 0), `call` 0/1 (s15), `summer_announce` 0/1 (s16, A1), `cest` 0/1 (s17, Z1), `cet` 0/1 (s18, Z2), `leap_announce` 0/1 (s19, A2), `minute` 0..59, `hour` 0..23, `day` 1..31, `weekday` 1..7 (1 = Monday), `month` 1..12, `year` 0..99. Example: `{"special": 5, "call": 0, "summer_announce": 0, "cest": 1, "cet": 0, "leap_announce": 0, "minute": 7, "hour": 13, "day": 29, "weekday": 4, "month": 2, "year": 24}`.
**Payload bits of one message:** 54 (14 special + 5 flags + minute 7 + hour 6 + day 6 + weekday 3 + month 5 + year 8); the fixed bits s0, s20 and the parity bits are not counted.

**What the sender puts on the wire** (PTB time code). Each second s = 0..58 of the minute starts with a high pulse: 0.1 s = bit 0, 0.2 s = bit 1. Second 59 has no pulse (minute mark); the next pulse is second 0 of the next minute. s0 = 0; s1-s14 special bits; s15 call bit; s16 A1; s17 Z1; s18 Z2; s19 A2; s20 = 1 (start of time); s21-s27 minute, BCD, LSB first (units 4 bits, then tens 3 bits); s28 even parity over s21-s28; s29-s34 hour BCD (4 + 2); s35 even parity over s29-s35; s36-s41 day of month BCD (4 + 2); s42-s44 day of week (1 = Monday .. 7 = Sunday); s45-s49 month BCD (4 + 1); s50-s57 year of century BCD (4 + 4); s58 even parity over s36-s58. Messages are back-to-back minutes, each with its own time (not the previous plus a minute); exactly one of Z1/Z2 is set. No minute here has an inserted leap second: every minute is 60 s.

**Timing the sender may use.** PTB's second marks are exact, pulses nominally 0.1/0.2 s; the spec gives no tolerance for a receiver module's output, so the signal varies as real modules do: each pulse's rising edge is within +-10 ms of its exact second mark, independently per second (rising to rising 980..1020 ms, 1980..2020 ms across the minute mark); a 0 pulse is high 80..120 ms, a 1 pulse 180..220 ms, each drawn independently. The signal starts low during second 58 of the minute before the first message, after its pulse: the first message's second 0 starts 1.70..1.75 s after the signal starts (the start acts as the minute mark). The signal ends low at the end of the last message's second 59. Judged corners: all pulses short and early; all long and late; 0s at 120 ms and 1s at 180 ms with seconds alternating 980/1020 ms.

**Host.** Your handin.py defines `async def setup(bench)` (load and start
the firmware; the signal is idle until it returns; at most 2,000,000 clocks)
and `async def receive(bench, info)`. The signal starts 2,000 clocks after
setup() returns and plays while receive() runs; `info["clocks"]` is its
length and `info["messages"]` how many messages it carries. receive()
returns the list of messages, in order, each exactly as "One message"
defines, at most 2,000,000 clocks after the signal ends. While receive()
runs, with W = the sum over the messages of (ceil(payload bits / 8) + 4):
the host may read at most 4 W + 64 words from the chip (every read counts,
status polls too) and write at most W + 16; it may not read PIN_IN, and
may not write pin registers or pin configuration. The firmware does the
receiving: finding edges, recovering bits and timing, and assembling
fields happen on the chip. The host only collects words and splits or
joins them into the message's fields (shifts, masks, byte order); it may
drop check fields. Decoding samples, durations or line codes on the host
is "pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's
signal with timing inside the limits above, plays it into the pins on the
reference model at this clock and compares your returned list with the
messages sent: all right, in order, none missing, none extra. It then
reruns the same hand-in on the chip's RTL, where every host access goes
over SPI and takes about 220 clocks (1 to 3 on the model): firmware that
needs the host to empty a FIFO quickly can pass on the model and lose data
on the chip. You get one hand-in; there is no second.
