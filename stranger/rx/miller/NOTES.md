# Examiner notes: miller (receive round)

## Sources
No network in this session. Facts come from my knowledge of the public spec:
- ISO/IEC 14443-2 (Type A): sec. 6 (operating field frequency fc = 13.56 MHz
  +- 7 kHz); sec. 8.1 communication PCD -> PICC: 8.1.1 bit rate fc/128,
  8.1.2 modulation (100 % ASK, pause shape t1..t4), 8.1.3 bit representation
  and coding (sequences X, Y, Z; modified Miller rules; start = Z; end =
  logic 0 followed by Y; no information = at least two Y).
- ISO/IEC 14443-3 (Type A): sec. 6.1 frame formats (short frame, standard
  frame with odd parity, bit-oriented anticollision frame), 6.2 commands
  (REQA 0x26, WUPA 0x52, ANTICOLLISION/SELECT 93/95/97 with NVB, HLTA 50 00),
  6.2.1 frame delay time (min 1172/fc), Annex B CRC_A (init 0x6363).
- ISO/IEC 14443-4: RATS (E0), I-blocks (PCB 02/03) for realistic longer frames.
Section numbers are as I remember them in the 2001/2010-era editions; the
clause names are reliable, exact numbering may differ by a level between
editions. TASK.md points to iso.org in general rather than to a standard-page
number I cannot check without network.

## Settings
- Decoder `miller`, data on ui_in[0] (bit 16), idle high = carrier on, a
  pause = low. Option edge = falling (modified Miller: the pause start is
  the timing event, the decoder's comment says the same), baudrate = 105938
  (fc/128 = 105,937.5; the decoder default 106000 would also work, the
  nominal value is more honest).
- Type A at 106 kbit/s is the only rate where 14443 uses modified Miller
  for all devices, and the mandatory one; the obvious pick.
- Annotation class `bitstring`: one text per frame holding every bit; the
  per-bit class carries the same information split up. Its text is the
  start-of-communication 0, the frame bits, and the end-of-communication 0,
  with a space after every 4th bit (expected() builds this).
- Clock 50 MHz. Signals are 0.5-1.2 M clocks, far below 40 M.

## Messages
A message is the bit string between SoC and EoC, in wire order. The
Miller line code carries bits, not bytes; the decoder shows bits; parity
bits and the 1-7 bit tail of anticollision frames cannot be represented as
bytes without the 14443-3 layer, so a bit string is the honest message.
Payload = string length (parity bits counted: they are on the wire and the
receiver must return them; this inflates the budget by 1/8, which I accept
over inventing a byte layer). 12 frames per test, shuffled: REQA, WUPA, a
random 7-bit short frame, ANTICOLLISION (SEL 20), a bit-oriented
anticollision frame (NVB with 0-3 whole UID bytes plus 1-7 bits), SELECT
with BCC and CRC_A, HLTA+CRC, RATS+CRC, runs of 00 then FF (long Z runs and
X runs), a pattern frame of 55/AA/00/FF/01/80, a short I-block (2-16 data
bytes) and a long one (49-65 bytes + CRC, up to 603 bits). This covers
first bit 0 and 1, last bit 0 and 1, all transitions (Y after 1, Z runs).

## Timing (each per frame or per pause, from the rng)
- fc uniform in 13.56 MHz +- 7 kHz (14443-2 sec. 6), one value per frame;
  bit period = 128/fc. A reader's crystal is fixed, so within a frame it is
  constant.
- Pause low time uniform 2.0-3.0 us per pause: t1 of 14443-2 sec. 8.1.2
  (2001 edition; later editions write 28/fc..40.5/fc = 2.06-2.99 us, inside
  this). I take the digital low time as t1; a comparator's low time is
  somewhat shorter than t1 in reality, but t1 is the only spec number.
- Pause-start jitter uniform +-0.2 us per pause. The spec gives no edge
  tolerance (pauses are synchronous to fc in the reader); +-0.2 us (~3
  carrier cycles) is my estimate of envelope-detector jitter in real
  receivers. Far inside what any Miller decoder must accept (1/4 bit = 2.4 us).
- Gap between frames (end of the final Y to next SoC) uniform from 1172/fc
  (= 86.4 us, minimum frame delay time, 14443-3 sec. 6.2.1) to 1 ms. The
  spec has no maximum; 1 ms covers a reader waiting for a typical card
  answer plus its own guard time without padding the signal much. The same
  draw gives the leading idle (1000 clocks + gap) and the trailing idle.
- The card's reply is load modulation on the card-to-reader channel and does
  not appear on the reader's envelope line, so the signal is what a monitor
  of the reader's pauses sees when the card answers normally: reader frames
  separated by idle. Nothing waits for a reply.

## Corners
- `fast`: fc = 13.567 MHz (shortest bit), pause 2.0 us, gap 86.4 us.
- `slow`: fc = 13.553 MHz (longest bit), pause 3.0 us, gap 1 ms.
- In both corners the jitter is held at its full +-0.2 us, alternating sign
  every pause, so successive pause intervals are maximally stretched and
  squeezed (a fixed offset would not be a corner of anything).

## Unsure
- Exact sub-clause/table numbers of the pause timing (see above).
- Whether to model the comparator threshold effect on the low width; I kept
  the spec's t1 range and told the programmer the falling edge is the
  reference.
- The template's host text says the host "may drop check fields"; for this
  test the message includes the parity bits, and TASK.md says so.
