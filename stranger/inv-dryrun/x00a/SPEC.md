# TRIRUN: every run of one wire is a trit; run pairs are octal digits

All lengths are in samples of a 50 MHz capture (1 sample = 20 ns). A *run* is
a maximal stretch of consecutive samples at one level; its length is the
number of samples in it. Only bit 0 of each sample is read.

## Wires

Wire 0: LINE, idle 0. Driven push-pull by the sender only.

## Message

A JSON array of 1 to 16 integers, each 0..255 (bytes), e.g. `[165, 60]`.
Payload bits = 8 x (number of bytes). An empty array is not a message.

## Signalling

Every run inside a frame carries one trit by its length:
trit 0 = 50 (1.0 us), trit 1 = 75 (1.5 us), trit 2 = 100 (2.0 us).
Two consecutive runs (first a low run, then a high run) form a pair with
value 3 x (first trit) + (second trit), 0..8. Values 0..7 are octal digits
(3 bits); value 8 (trit 2 then trit 2) is END.
Bytes -> digits: write the n bytes as one bit string, each byte MSB first,
in array order; append zero bits until the length is a multiple of 3, i.e.
m = ceil(8n/3) digits and 3m - 8n (0..2) padding bits; cut into 3-bit
digits, first bits first (the first bit is the digit's MSB).

## Framing

Frame = SYNC, then the m data digits, then check digits C1 and C2, then END.
SYNC is a high run of 200 (4 us) leaving idle. Then low/high runs follow,
pair by pair (each digit is one low run then one high run); END's high run
is ended by the fall to idle. Between frames, and after the last, the line
is idle (low) for at least 1000 (20 us) nominal; no upper limit.
Check: s = 0, t = 0; for each data digit d in order: s = (s + d) mod 8, then
t = (t + s) mod 8. C1 = s, C2 = t (computed over the m data digits,
padding included, not over C1, C2 or END).
Worked example: bytes [0xA5, 0x3C] = 10100101 00111100 + 00 ->
digits 5 1 2 3 6 0 (m = 6); s runs 5 6 0 3 1 1, t runs 5 3 3 6 7 0, so
C1 = 1, C2 = 0. Pairs: 5=(1,2) 1=(0,1) 2=(0,2) 3=(1,0) 6=(2,0) 0=(0,0)
C1=(0,1) C2=(0,0) END=(2,2).
Valid m (bytes n = 1..16): 3 6 8 11 14 16 19 22 24 27 30 32 35 38 40 43.

## Timing tolerance

RATE_TOL = 5 %: all durations together may be scaled by any factor in
0.95..1.05; each edge may also be displaced by up to 2 samples (40 ns).
A receiver classifies each run by its measured length (inclusive windows):
trit 0: 40..60; trit 1: 65..85; trit 2: 90..110; SYNC: 180..220;
inter-frame idle: >= 900. Any other length where a run is expected is an
error. Senders keep every run inside these windows at any allowed timing.

## Errors

Decode the capture's runs in order with this procedure; the first error
makes the whole capture invalid (a receiver may stop there):
1. Empty capture: valid, no messages. The first run must be low (idle) and
   may have any length; the last run must be low. A capture whose last
   run is high is an error (message cut off).
2. Between frames: the next run (high) must be a SYNC (180..220), else
   error. If there is no next run, decoding ends (valid).
3. In a frame, read pairs: a low run, then a high run. A low run that is
   not a trit is an error (if it is >= 900 or the capture's last run:
   message cut off; else timing). A high run that is not a trit is a
   timing error. A pair of value 8 ends the frame.
4. The low run after END must be >= 900, else error (gap too short).
5. Then check the frame: fewer than 2 digits before END is an error; the
   last two digits are C1, C2, the rest are the m data digits; m not in
   the valid list above is an error; C1, C2 not equal to the check of the
   data digits is an error; nonzero padding bits are an error. Otherwise
   the frame yields one message (the n bytes). Go to step 2.
A valid capture yields its messages in order; idle alone yields `[]`.

## Example

Message `[165, 60]` (0xA5, 0x3C), nominal timing, t = 0 at the rise:
t=0 rise (SYNC 200) | 200 fall, 275 rise | 375 fall, 425 rise |
500 fall, 550 rise | 650 fall, 725 rise | 775 fall, 875 rise |
925 fall, 975 rise | 1025 fall, 1075 rise | 1150 fall, 1200 rise |
1250 fall, 1350 rise | 1450 fall to idle (>= 1000 low before next SYNC).
Run lengths after SYNC: 75 100 | 50 75 | 50 100 | 75 50 | 100 50 | 50 50 |
50 75 | 50 50 | 100 100 = digits 5 1 2 3 6 0, C1=1, C2=0, END.
