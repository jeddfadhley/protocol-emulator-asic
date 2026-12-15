# Task x00b: RECEIVE the protocol "TICKTOCK"

This protocol was invented for this test after the chip was frozen. Its
spec ("The protocol", below) is the whole truth about it: nothing else
about it exists anywhere.

## Your job

Program Chronium to **receive** this protocol: firmware that listens to a
sender on input pins and hands the host the messages.

## Chip and pins

- Chip clock 50 MHz; the signal is sampled once per clock.
- Wire k of the spec arrives on `ui_in[k]` (chip input pin 8 + k): wire 0 (LINE) on ui_in[0].
  The chip only listens.
- The sender's timing varies inside the spec's tolerances: the overall
  rate, each edge's jitter and every gap the spec lets a sender choose are
  drawn at random within those limits. Every wire shows its idle level
  before the first message and after the last.

## Host

`handin.py` defines `async setup(bench)` and `async receive(bench, info)`.

- `setup(bench)`: load and start your firmware (the wires are idle; at
  most 2,000,000 clocks).
- The signal starts 2,000 clocks after `setup()` returns and plays, one
  sample per clock, while `receive()` runs. `info` is
  `{"clocks": n, "messages": k}`: the signal's length and the number of
  messages, nothing else. `receive()` returns the k messages, in order, as
  a list in the JSON form of the spec's "Message" section, at most
  2,000,000 clocks after the signal ends.
- While `receive()` runs, with W = the sum over the messages of
  ceil(payload bits / 8) + 4: at most 4 W + 64 host reads (every read
  counts, status polls too) and at most W + 16 host writes; no read of
  PIN_IN; no write to PIN_OUT, PIN_OE, PIN_SET, PIN_CLR, PIN_LATE or an
  engine's PINMAP or PINCFG.
- Finding edges, recovering bits and timing, framing and checks happen in
  the firmware. The host only collects words and arranges them into the
  message's fields; decoding on the host makes the hand-in "pass with host
  help", which is not a pass.
- The bench API is in `sw/pemu/bench.py` and `sw/pemu/hostapi.py`.

## Judging

A test of 8 to 16 messages that you do not know, drawn over the spec's
whole range, sent with timing you do not know (inside the tolerances).
Your hand-in passes only if `receive()` returns exactly those messages, in
order, under the host rule. It is then rerun on the chip's RTL with every
host access over SPI (about 220 clocks each), the pins compared with the
model on every clock.

## The protocol

### TICKTOCK: one idle-high wire; high runs carry bits, low runs count 1-2-3

All lengths are in samples of a 50 MHz capture (1 sample = 20 ns). A *run* is
a maximal stretch of consecutive samples at one level; its length is the
number of samples in it. Only bit 0 of each sample is read.

## Wires

Wire 0: LINE, idle 1. Driven push-pull by the sender only.

## Message

A JSON object `{"tag": T, "data": [b0, b1, ...]}`: T is 0..15, data is an
array of 0 to 15 integers 0..255 (may be empty). Example
`{"tag": 9, "data": [165]}`. Payload bits = 8 + 8 x len(data).

## Signalling

A frame is a START low run, then for each bit k = 0, 1, 2, ... a TICK (high
run) followed by a TOCK (low run).
START: low, 240 (4.8 us). TICK: high, 40 (0.8 us) for bit 0, 80 (1.6 us)
for bit 1. TOCK after bit k: low, 40 if k mod 3 = 0, 80 if k mod 3 = 1,
120 if k mod 3 = 2 (k counts from 0 at the first bit of each frame).
Bytes are sent MSB first, in frame order.

## Framing

Frame bytes: H, the data bytes in array order, then R.
H = 16 x tag + len(data) (tag in the high nibble, length in the low).
Bits in a frame = 8 x (len(data) + 2); the receiver knows it after bit 7.
After the last TOCK the line rises to idle (high) and stays there at least
1000 (20 us) nominal before the next START; no upper limit.
R = CRC-8 over H and the data bytes: polynomial 0x9B (x^8+x^7+x^4+x^3+x+1),
initial value 0xFF, MSB first, no reflection, no final XOR. For each byte:
c = c XOR byte; then 8 times: if c bit 7 is set, c = ((c << 1) XOR 0x9B)
AND 0xFF, else c = (c << 1) AND 0xFF. R = c after the last data byte.
Check value: the ASCII bytes "123456789" give 0xDA.
Worked example: tag 9, data [0xA5]: H = 0x91. c = 0xFF ^ 0x91 = 0x6E ->
shifts dc 23 46 8c 83 9d a1 d9; c = 0xD9 ^ 0xA5 = 0x7C -> f8 6b d6 37 6e
dc 23 46. R = 0x46. Frame bytes 91 A5 46.

## Timing tolerance

RATE_TOL = 5 %: all durations together may be scaled by any factor in
0.95..1.05; each edge may also be displaced by up to 2 samples (40 ns).
A receiver classifies each run by its measured length (inclusive windows):
START 220..260. TICK: bit 0 30..50, bit 1 68..92.
TOCK: count 1 = 30..50, count 2 = 68..92, count 3 = 108..132.
Inter-frame idle: >= 900. Any other length where a run is expected is an
error. Senders keep every run inside these windows at any allowed timing.

## Errors

Decode the capture's runs in order with this procedure; the first error
makes the whole capture invalid (a receiver may stop there):
1. Empty capture: valid, no messages. The first run must be high (idle)
   and may have any length; the last run must be high. A capture whose
   last run is low is an error (message cut off).
2. Between frames: the next run (low) must be a START (220..260), else
   error. If there is no next run, decoding ends (valid).
3. In a frame, for k = 0, 1, ... until all 8 x (len + 2) bits are read
   (len from bits 4..7, known after bit 7): the high run must be a TICK,
   else error (if it is >= 900 or the capture's last run: message cut
   off; else timing). The low run after it must be in one of the TOCK
   windows (else timing error) and its count must be (k mod 3) + 1 (else
   sequence error).
4. The high run after the last TOCK must be >= 900, else error (frame
   too long or gap too short).
5. R must equal the CRC-8 of H and the data bytes, else error. The frame
   yields {"tag": H >> 4, "data": the data bytes}. Go to step 2.
A valid capture yields its messages in order; idle alone yields `[]`.

## Example

Message `{"tag": 9, "data": [165]}`: bytes 91 A5 46, bits
10010001 10100101 01000110 (24 bits). Nominal timing, t = 0 at the fall:
t=0 fall (START 240) | 240 rise: bit0=1 (80) | 320 fall: tock 1 (40) |
360 rise: bit1=0 (40) | 400 fall: tock 2 (80) | 480 rise: bit2=0 (40) |
520 fall: tock 3 (120) | 640 rise: bit3=1 (80) | 720 fall: tock 1 (40) |
760 rise ... and so on; the 24th TOCK (k = 23, count 3, 120) starts at
3400 and the line rises to idle at 3520 (>= 1000 high before next START).
TICK lengths: 80 40 40 80 40 40 40 80 | 80 40 80 40 40 80 40 80 |
40 80 40 40 40 80 80 40. TOCK lengths repeat 40 80 120.
