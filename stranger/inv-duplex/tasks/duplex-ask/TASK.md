# Task duplex-ask: be the ASKER of the two-way protocol "TALLYHOP"

This protocol was invented for this test after the chip was frozen. Its
spec ("The protocol", below) is the whole truth about it: nothing else
about it exists anywhere.

## Your job

Program Chronium to be the **asker** (the spec's asker): firmware that sends each of
the host's messages as a request, reads the reply of the device on the
other end (the spec's answerer) inside the reply window, repeats and gives up
exactly as the spec says, and tells the host the outcome.

## Chip and pins

- Chip clock 50 MHz. The judge records every pin on every clock.
- Wire k of the spec is chip pin k (`uio[k]`), whoever drives it: wire 0 (LINE) on pin 0 (uio[0]).
  The pins have pull-ups: a pin that nobody drives reads 1. The other
  device only ever pulls a pin low or lets it go. No other pin is judged.
- The other device is live: it reads your request from the pins and
  replies with timing anywhere the spec allows it (its clock is off by up
  to its tolerance, its reply starts anywhere in the reply window). As the
  spec's "when it goes wrong" cases, it sometimes replies negatively and
  sometimes does not reply at all; you do not know when.
- The judged capture starts on the clock `setup()` returns (every wire must
  already show its idle level then) and ends 100,000 clocks (2 ms) after
  `finish()` (or the last `send()`) returns.

## How requests get damaged in this test

The spec lets a request arrive damaged. Here that happens by noise on LINE,
and only so: at the end of the last data run of some of your ASK bursts,
something else holds LINE low for up to 80 samples after you release it. The
answerer then finds a failing check and says NO, with its window measured
from the edge E as it is on the wire. On other tries no reply comes at all.

## Host

`handin.py` defines `async setup(bench)`, `async send(bench, msg)` and,
optionally, `async finish(bench)`.

- `setup(bench)`: load and start your firmware. It sees no message. At
  most 2,000,000 clocks.
- `send(bench, msg)`: called once per message, in order. `msg` is one
  request in the JSON form of the spec. It returns the **outcome** of that
  message in the spec's JSON form, after the message's last try is over.
  The judge compares it with the outcome the spec requires, key for key (`result`, `tries`, and `total` when the result is `ok`).
  With B = ceil(payload bits / 8) + 4: at most B host writes and at most
  4 B + 16 host reads per `send()` (every read counts, status polls too).
  `finish()` may use 4 writes and 16 reads. Never a read of PIN_IN; never a
  write to PIN_OUT, PIN_OE, PIN_SET, PIN_CLR, PIN_LATE or an engine's PINMAP
  or PINCFG in `send()` or `finish()`.
- The host gives the message's values and collects the outcome, nothing
  else. Signalling, framing, checks, reading the reply, timing the reply
  window, and every repeat come from the firmware: the host is not told
  about a failed try, and does not start a repeat. Protocol work on the
  host makes the hand-in "pass with host help", which is not a pass.
- The whole run must end within 16,000,000 clocks.
- The bench API is in `sw/pemu/bench.py` and `sw/pemu/hostapi.py`.

## Judging

A test of 8 to 16 messages that you do not know, drawn over the spec's
whole range. Your hand-in passes only if (1) two strict capture decoders of
this spec, written independently from the text below, both decode the
capture (your wires and the other device's) to exactly the exchanges that
the spec requires for those messages and that device's replies, repeats
included, and both report no error; (2) `send()` returned the right outcome
for every message; (3) the host rule holds. It is then rerun on the chip's
RTL with every host access over SPI (about 220 clocks each), the pins
compared with the model on every clock.

## The protocol

### TALLYHOP: one shared wire, every run hops to a new length, the reply proves the sum

The asker sends a tag and 1 to 7 bytes; the answerer replies with their total, or says NO if the check fails.
All times are in **samples** (1 sample = 20 ns; 50 samples = 1 us). All numbers are decimal.

## Wires

Wire 0: LINE, shared open-drain with pull-up, idle 1. There is no other wire.
A **run** is a maximal stretch of equal samples; its length is its sample count. An edge is the first sample of a new run.

## Request, reply, outcome, exchange

- Request: `{"tag": 9, "data": [200, 7]}`. `tag` is an integer 0..15; `data` is a list of 1 to 7 integers 0..255.
  Payload bits = 4 + 8 x len(data), so 12..60.
- Reply: `{"kind": "yes", "total": 207}` (total = plain sum of `data`, 0..1785; 12 payload bits) or `{"kind": "no"}` (0 bits).
- Outcome, one per message: `{"result": "ok", "total": 207, "tries": 1}`, or after three failed tries
  `{"result": "refused", "tries": 3}` if the third try got a valid NO, else `{"result": "silent", "tries": 3}`.
- Exchange entry, always these four keys: `{"state": S, "request": R, "try": T, "reply": A}`.
  S is `"good"`, `"bad-check"` or `"malformed"`. R is the request and T its try number 0..2 if S is `"good"`; otherwise both are `null`.
  A is `null` (no reply), `{"kind": "yes", "total": n}`, `{"kind": "no"}` or `{"kind": "bad"}` (an invalid reply, see Errors).

## Signalling

A frame is one **burst**: a low run (the **mark**), then **data runs** alternating high, low, high, low..., the last one low.
The sender then releases LINE. The mark's length says what the burst is: **ASK 500, YES 700, NO 900**.
Each data run, high or low alike, carries one base-4 digit. A data run has a class k = 0..4 and nominal length 100 + 60k:
**100, 160, 220, 280, 340**. The digit is the hop from the previous data run's class: `k = (k_prev + digit + 1) mod 5`.
Before the first data run k_prev = 0, in every burst. So digit = (k - k_prev - 1) mod 5, and two
neighbouring data runs never have the same class; a repeated class (or class 0 in the first data run) is malformed.
Numbers are sent as a fixed count of base-4 digits, most significant digit first.

## Framing and checks

- **ASK**: digits = try (1 digit, 0..2), tag (2), each data byte in order (4 each), C (5). With n bytes: 8 + 4n data runs, i.e. 12, 16, ..., 36.
  C: start c = 1; for every digit d before C, in order, `c = (c*37 + d + 1) mod 1021`; C is the final c.
- **YES**: digits = total (6), R (4): 10 data runs.
  R: start r = the C digits received in the request being answered, as a number (0..1023);
  for each of the 6 total digits d, `r = (r*37 + d + 1) mod 251`; R is the final r.
- **NO**: the fixed digits 3, 1, 2, 0: always the runs 900, 340, 160, 340, 100.
- An ASK is **malformed** if its number of data runs is not one of 12, 16, ..., 36, or any data run is in no class, or a class repeats,
  or C is right but try is 3. If only C is wrong it is **bad-check**. Otherwise it is **good**.

Worked example, `{"tag": 9, "data": [200, 7]}`, try 0: digits 0 | 2 1 | 3 0 2 0 | 0 0 1 3 | C. The value c goes
38, 388, 64, 330, 980, 528, 138, 2, 75, 735, 653. C = 653 = digits 2 2 0 3 1. Classes 1 4 1 0 1 4 0 1 2 4 3 1 4 0 4 1.
YES to it, total 207 = 0 0 3 0 3 3: r starts at 653 and goes 66, 184, 35, 41, 15, 57. R = 57 = 0 3 2 1. Classes 1 2 1 2 1 0 1 0 3 0.

## Reply window and turnaround

Let E be the last rising edge of the ASK. The reply's first falling edge comes **at least 1000 and at most 5000 samples after E**
(20..100 us), as measured on the wire, with no extra tolerance. The answerer should aim at 2500.
Only the asker pulls LINE from its mark to E; only the answerer pulls it from its mark to the end of its reply; at all other times nobody does.
The answerer replies once to each ASK: **good -> YES, bad-check -> NO, malformed -> silence**. It is also silent if it could only
reply after the deadline, for any burst that does not start with an ASK mark, and before it has seen LINE high for 600 since power-on.
It keeps no memory: a repeat is answered like any request. A missing reply is never a capture error.

## Retries

- A try succeeds only if a YES arrives in the window with correct runs, R computed from the C the asker sent, and total equal to its own sum.
  Anything else fails: a valid NO, no reply, or an invalid, early or late reply (these last count as no reply).
- After a failed try 0 or 1 the asker sends the same tag and data again with try one higher (C recomputed). That digit is the only mark
  of a repeat. After a failed try 2 it gives up and reports. A new message always starts with try 0, also when equal to the last one.
- **Gap** = the high time from the last rising edge on LINE to the next ASK's falling edge. It is at least 8000 if the burst before was an ASK
  (no reply came), at least 2000 if it was anything else, and for a retry at most 16000. There is no upper limit before a new message,
  but an asker with a message waiting starts within 16000. Aim at 10000 after no valid reply, 3000 after a valid YES or NO.
  The asker never starts while LINE is low; if LINE falls while it waits, it waits for the end of that burst and counts the gap anew.
- Before the first ASK the asker holds LINE released for at least 2000 after power-on (a decoder does not check this).

## Timing tolerance

- RATE_TOL = 2.5 % for each device, independently (all its durations together); jitter up to +-5 samples (100 ns) on each edge.
- On the wire, **limits included**: a data run of length n has class k if |n - (100 + 60k)| <= 20; a mark matches if |n - nominal| <= 35.
  Every other length matches nothing. These fixed limits already contain rate, jitter and sampling; a decoder does not estimate the rate.
- A device judges by its own clock, so it takes the nearest class within +-30 and marks within +-65, ends a burst when LINE has been high for 600,
  and the asker accepts a reply that starts 970..5200 after E on its own clock. A capture is judged only by the wire limits above.

## Errors

`decode` returns `(exchanges, problems)`; `problems` is a list of the strings below in the order raised. Follow these steps exactly.
1. No low sample: return `[], []`. If the first sample is 0: "start-low". Split the capture into bursts: a burst starts at a low run, and ends at the
   first high run of **600 or more**, which belongs to no burst. High runs under 600 are part of the burst. g = the high run just before a burst.
   If the capture ends before such a high run, the last burst is **cut** (a final high run under 600 is its last run).
2. Keep k = 0 (the try expected), V = none (the message being tried), won = no, open = no. For each burst in order, do 3, then 4 or 5.
3. If it is cut: "cut"; and if its mark is the last run of the capture, stop here and return.
   If the first run matches the ASK mark, and is not the capture's first run, do 4, else do 5. (Unknown marks go to 5.)
4. ASK burst. (a) If there was an earlier ASK burst: k = 0 if won or k = 2, else k + 1. Then won = no.
   (b) If there was any earlier burst: "gap-short" if g < 8000 and that burst was an ASK burst, or g < 2000 and it was not;
   then "retry-late" if k > 0 and g > 16000.
   (c) Find its state; a cut burst is malformed whatever it holds. If malformed and not cut: "malformed".
   (d) If good: if try is not k, "try-order" and k = try; else if k > 0 and V is not none and tag or data differ from V, "repeat-differs".
   Then V = this request. If not good and k = 0: V = none.
   (e) Append its entry with reply `null`; open = yes.
5. Any other burst. If open = no: "stray", and nothing more for this burst. Otherwise set open = no; it is the reply of the last entry. Set that reply to `{"kind": "bad"}`, then:
   (a) If the entry is malformed: "unallowed", and nothing more. (b) "early" if g < 1000; "late" if g > 5000. (c) If cut, nothing more.
   (d) NO mark and exactly 4 data runs with digits 3 1 2 0: reply = no; "unallowed" if the entry is good.
   (e) Else YES mark and exactly 10 valid data runs: if R is wrong (r starts from the request's received C, also when bad-check), "reply-check", and the reply stays bad.
   If R is right: reply = yes with the total received; "unallowed" if the entry is bad-check, else "wrong-total" if total is not the sum of data.
   won = yes if this burst raised no problem at all. (f) Else "malformed".
6. After the last burst, if it was not cut, let h be the final high run. If the last burst was an ASK burst and h <= 5000: "cut" (the window was still open).
   Then, if there is any entry, not won, k < 2 and h > 16000: "retry-late" (the retry never came).

A bad-check request, a NO to it, a missing reply and giving up are not problems. A capture of a whole session must end with LINE high for at least 5001 samples.

## Example

Edges as sample numbers, nominal timing, LINE high from 0. Odd edges (1st, 3rd...) fall, even edges rise.
**Accepted at once.** ASK 3000 3500 3660 4000 4160 4260 4420 4760 4860 5020 5240 5580 5860 6020 6360 6460 6800 6960 (E = 6960); YES, 2500 later,
9460 10160 10320 10540 10700 10920 11080 11180 11340 11440 11720 11820. Ends at 20000. problems = `[]`, exchanges =
`[{"state": "good", "request": {"tag": 9, "data": [200, 7]}, "try": 0, "reply": {"kind": "yes", "total": 207}}]`; outcome `{"result": "ok", "total": 207, "tries": 1}`.
**Retried.** The same request, but its 5th digit is sent as 1, not 0 (C still 653; the answerer computes 7). ASK 3000 3500 3660 4000 4160 4260 4480 4580 4740 4960
5240 5340 5680 5900 6000 6160 6260 6480; NO 8980 9880 10220 10380 10720 10820. The gap is 3000. Try 1 has C = 573 = 2 0 3 3 1: ASK 13820 14320 14540
14640 14860 15020 15240 15340 15500 15720 16000 16100 16440 16660 16940 17160 17320 17600; its YES has R = 243 = 3 3 0 3: 20100 20800 20960 21180
21340 21560 21720 21820 22160 22440 22780 23060. Ends at 31000. problems = `[]`; exchanges = `[{"state": "bad-check", "request": null, "try": null, "reply": {"kind": "no"}},
{"state": "good", "request": {"tag": 9, "data": [200, 7]}, "try": 1, "reply": {"kind": "yes", "total": 207}}]`; outcome `{"result": "ok", "total": 207, "tries": 2}`.
