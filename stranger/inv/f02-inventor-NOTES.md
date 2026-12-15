# f02 (pulse position) — inventor's notes

Two protocols: f02a HEXPAIR (one wire, absolute timing, read from the
intervals between pulses) and f02b RATIOSTROBE (two wires, each pulse read
as a fraction of the slot it sits in). They differ in substance: wire count,
how the slot is defined (implicit grid vs. explicit strobe edges), how
position is measured (absolute interval windows vs. ratio to the measured
slot), alphabet (6-ary pairs -> 36 codes with an in-band END vs. 8-ary
digits with a length header), check (CRC-5 vs. rotate-XOR), and rate
tolerance (3 % vs. 10 %).

## f02a HEXPAIR

Nearest known protocols:
- IrDA FIR 4PPM (4 Mb/s): one pulse in one of 4 chips per symbol, a fixed
  absolute chip grid, and preamble/flag symbols. HEXPAIR has 6 positions
  (not a power of two). It pairs two slots into a 36-code alphabet: 32 data
  codes for 5-bit symbols, END, and 3 forbidden codes. It has no chip grid
  and no preamble, only a single LEAD pulse. The receiver is defined
  differentially, so slot k's position comes from the interval to pulse
  k-1 (k = 6 + b - a). That means no PLL or grid tracking, and timing
  errors don't add up across the frame.
- Generic L-PPM / MPPM in optical links: these are modulation schemes, not
  framed protocols. Mapping two 6-ary symbols to 5 bits plus control
  codes is my own choice.
- DPIM / DH-PIM (digital pulse interval modulation): there the interval
  itself is the symbol, so frames have variable length. In HEXPAIR every
  slot is exactly 600 samples on a fixed grid, the sender places pulses by
  position, and the interval is only how the receiver recovers it.
  Interval 100 x (6 + b - a) depends on two symbols, not one.
- Consumer IR (NEC, RC-5 etc.) are pulse-distance/biphase, 2 symbols per
  bit. They are not related beyond "pulses on one wire".

Decisions: P = 100 samples (2 us) per position and pulse width 40. With 3 %
rate error, the windows |m - 100k| <= 4k + 6 never overlap (k = 10 and 11
leave a gap of 3 samples: 1046 / 1050). A 7.5 % scale (the organiser's
scale_out) falls outside every window for k >= 2, and LEAD->first slot is
always k >= 6, so such captures are always rejected. Message = list of
5-bit symbols, because the pair alphabet carries exactly 5 bits. Byte
packing would have needed a padding rule, which is one more place for
decoders to disagree. CRC-5 (x^5+x^2+1, init 31, MSB first, no final XOR)
is spelled out as an algorithm with a bit-by-bit worked example.

## f02b RATIOSTROBE

Nearest known protocols:
- Source-synchronous buses with a DDR strobe (e.g. DQS-style strobes):
  data are levels sampled at strobe edges. In RATIOSTROBE the data wire
  carries no levels at all. Each half-period of the strobe is a slot, and
  the data is WHERE a single DAT pulse falls inside it.
- RC-servo / R/C "PPM" frames: analogue intervals between pulses on one
  wire, with a long sync gap. RATIOSTROBE is digital (8 quantised
  positions), uses a separate strobe wire, and decodes by ratio.
- Classic L-PPM (8PPM): an absolute slot/chip grid. Here the receiver uses
  integer arithmetic to compute the position as the fraction d/T of the
  slot it is in (4|10d - (k+1)T| <= T). So the sender's clock can be off
  by 10 % and no digit moves; only T limits (530..670) bound the rate.
- Frame: a header digit (n-1) fixes the slot count D = 4n+5, which is
  always odd. That lets the toggling strobe return to idle-low exactly at
  the frame end without padding. The check is a 12-bit rotate-left-5 /
  XOR chain seeded 0x5A3. I know of no protocol that combines these.

Decisions: a position unit of T/10 and ±T/40 acceptance per
digit leave ±0.25 unit margin. Worst-case jitter (3 edges at ±2 samples
plus rounding) uses about 0.17 unit at T = 530. The DAT pulse (31..49 wide)
always ends at least 40 samples before the next STB edge, so the rule
"pulse ends inside its slot" is never close. DAT edges in accepted captures are at least
40 samples away from STB edges (the 200 ns cross-wire margin is 10).

## Things I was unsure of, and what I decided

- How strict to be with damaged captures: both specs make validity a
  whole-capture predicate, and the first error rejects the capture.
  Messages returned alongside an error are declared meaningless. That way
  two decoders only have to agree on accept/reject and, on accept, on the
  messages.
- Error handling inside gaps: f02a never sets an upper limit on gaps and
  sets none before the first LEAD. f02b checks the inter-frame gap only
  between frames, and says that any DAT rising edge outside a frame is an
  error.
- "Every duration has a nominal value and tolerance": in f02b the digit
  positions are ratiometric, so their tolerance is given as a fraction of
  the measured slot, not in samples. The spec says this explicitly.
- The corner signals hold the rate at an end and push the pulse edges in
  opposite directions (narrowest or widest pulses), with STB jitter 0.
- To check that each spec decides every case, I wrote a second decoder
  for each protocol from SPEC.md alone, in a deliberately different
  structure. I ran kit/invcommon.agreement plus 550 extra damaged copies;
  there were 0 disagreements. Those scratch decoders were then deleted;
  they are not part of the hand-in.
