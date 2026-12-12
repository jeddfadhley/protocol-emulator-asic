# Examiner notes: microwire (receive round)

## Sources
- National Semiconductor, MICROWIRE serial interface (application note AN-452) and the
  NM93Cx6 EEPROM datasheets: the 4-wire bus (CS, SK, DI, DO), CS active high, data
  clocked on the rising SK edge, start bit, opcode/address/data framing.
- Microchip 93XX46/56/66/76/86 (e.g. 93LC46B) datasheets: "Functional Description",
  the instruction-set tables (x8 and x16), "Ready/Busy status", and the AC
  characteristics table. All numbers are from memory (no network this session);
  I used the 2.5 V <= Vcc < 4.5 V column, the column most 3.3 V designs run in.
- The sigrok decoder (decoder/microwire/pd.py) only to choose the annotation class and
  to check the signal; nothing from it is in TASK.md.

## Settings and channels
- cs=ui_in[0], sk=ui_in[1], si=ui_in[2] (EEPROM DI), so=ui_in[3] (EEPROM DO). The decoder
  has no options. Samplerate 50 MHz; the longest signal (slow corner) is about 2.6 M clocks,
  far below 40 M, so the clock was not lowered.
- ANNOTATION = `si-bit`: one text per DI bit after the start bit, which together are the whole
  message. `start-bit` is constant, `so-bit` is the EEPROM's reply, the status classes are polls.

## Messages
- One message = the DI bits after the start bit of one CS frame, as a '0'/'1' string
  (JSON-able, and exactly what a listener can know without knowing the device size).
  payload_bits = len(msg); W per message = ceil(len/8)+4.
- 12 per test: EWEN first (93C46 x16, the shortest frame, 8 bits), EWDS last, and in between
  3 WRITE (one with all-ones address and data, one all-zeros, one random), 3 READ (one 93x76/86
  x16 reading 2 words = 44 bits, the longest frame; one x8 reading 1 word), ERASE, ERAL, WRAL
  and one more random WRITE/READ/ERASE, shuffled. Address widths 6-11 bits (93x46/56/66/76/86,
  x16 = even width with 16-bit words, x8 = odd width with 8-bit words), mixed within a test:
  this exercises every field and length; a single physical device would use one width.
  Don't-care address bits of EWEN/EWDS/ERAL/WRAL are random (a sender may put anything).
- READ is included because it is the most common instruction. During the read-out clocks the
  master holds DI low (the datasheets make DI don't-care; low is the usual choice and is stated
  in TASK.md); those zeros are part of the message because the listener sees them clocked.
  DO shows the dummy 0 and random data, tPD 20-240 ns after the rising edge (<= 250 ns).
  The 12 possible READ lengths are distinct, so stimulus() recovers the address width.

## Replies (the chip only listens)
- DO is driven only by the EEPROM. The decoder requires that channel, so the signal carries
  DO as a monitor sees it with a pull-up: high when released, the READ data, and the normal
  ready/busy reply. After each programming instruction (WRITE, ERASE, ERAL, WRAL) the master
  polls: CS high, no SK, DI low, DO low (busy) within tSV <= 250 ns, DO high when the
  self-timed cycle ends, then CS low after 100 ns-10 us. The polling frames have no start bit
  and are not messages (the decoder reports them as status, not as bits).
- Programming time: 1 ms to 6 ms (tWC/tEC max 6 ms), WRAL up to 15 ms (tWL), measured from the
  instruction's CS fall. The 1 ms lower end is my estimate of a fast part (datasheets give only
  maxima). This is the only long part of the signal and is the normal reply, not padding.

## Timing parameters (clocks of 20 ns); corners
| parameter | range | spec | fast | slow |
|---|---|---|---|---|
| SK high / low time, per edge | 13-100 (260 ns-2 us), nominal per frame, +-10 % per half, clipped | tCKH, tCKL >= 250 ns; fCLK <= 2 MHz | 13 | 100 |
| DI change after SK fall | 0 .. tCKL-5 (setup >= 100 ns) | tDIS >= 100 ns, tDIH >= 100 ns | latest (setup 100 ns) | at the fall |
| CS rise to 1st SK rise | 5 .. 5+2*nominal half | tCSS >= 100 ns | 5 | 205 |
| last SK fall to CS fall | 1 .. nominal half | tCSH >= 0 | 1 | 100 |
| CS low between frames | 13-500 (250 ns-10 us) | tCSL >= 250 ns | 13 | 500 |
| DO after SK rise (READ) | 1 .. min(12, tCKH-1) | tPD <= 250 ns | 1 | 12 |
| DO busy after CS rise | 1-12 | tSV <= 250 ns | 1 | 12 |
| programming time | 50 k-300 k (WRAL 750 k) | tWC, tEC 6 ms, tWL 15 ms | 1 ms | max |
| master reaction to READY | 5-500 | (sender) | 5 | 500 |
| idle before first frame | 1000-2000 | (sender) | 1000 | 2000 |

- Fastest SK: 13+13 clocks = 1.92 MHz, the fastest whole-clock period that meets 250 ns
  high and low (2 MHz would need 12.5 clocks).
- Slowest SK: Microwire is static (no minimum frequency). I chose 250 kHz, the original
  NMOS NM93C46 maximum, as the slow end real senders use; the +-10 % per-half variation is my
  model of bit-banged or peripheral masters.
- tCSH: the spec minimum is 0 ns; I use >= 1 clock so CS and SK do not fall on the same sample
  (a coincident fall is a sampling artefact; the decoder would lose the last bit).
- Corners hold every parameter at one end: `fast` = shortest everything, DI setup minimal;
  `slow` = longest everything, DI setup maximal.

## Unsure
- Exact AC numbers per voltage column are from memory; I took the conservative middle column.
- Whether a real sender would mix device sizes on one CS (it would not); kept for coverage.
