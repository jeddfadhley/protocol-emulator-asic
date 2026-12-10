# Examiner notes: microwire (Round 5)

## Sources
Microwire has no single standalone spec. National Semiconductor defined it
(MICROWIRE serial interface, AN-452), and in practice the 93Cx6 serial EEPROM
data sheets are the normative reference. I used, from memory (I have no network):
Microchip DS21749, "93AA46A/B/C, 93LC46A/B/C, 93C46A/B/C 1K Microwire Compatible
Serial EEPROM":
- Table 1-2 (AC characteristics): FCLK, TCKH, TCKL, TCSS, TCSH, TCSL, TDIS,
  TDIH, TWC, TEC, TWL, TPD, TSV.
- Section 2 (functional description): the start condition (the first SK rising
  edge with CS and DI high), DI/DO, ready/busy status on DO, and data
  protection (EWDS at power-up, EWEN needed before erase or write).
- Table 2-2 (instruction set, x16 / "B" organisation) and Section 3 (each
  instruction: READ with its dummy 0 and sequential read, EWEN, EWDS, ERASE,
  ERAL, WRITE, WRAL).

I am not certain of the data-sheet revision letter, so TASK.md links the
product page rather than a specific PDF.

## Device and settings
- **Device:** 93LC46B, the most common Microwire part (1 Kbit, x16, 6 address bits).
- **Voltage column:** 2.5 V <= VCC < 4.5 V, a 3.3 V system. That gives FCLK at
  most 2 MHz, TCKH >= 250 ns, TCKL >= 200 ns, TCSS >= 100 ns, TCSH >= 0,
  TCSL >= 250 ns, TDIS >= 100 ns, TDIH >= 100 ns. I used the minimums and
  maximums exactly as listed, with no extra margin either way.
- **Program times:** TWC 6 ms (WRITE, ERASE), TEC 6 ms (ERAL), TWL 15 ms (WRAL).
- **Bit rate:** there is no minimum SK rate, because the part is fully static.
  So the only lower bound is MAX_CLOCKS.
- **Pins:**
  - CS = 8 (uo_out[0]), SK = 9 (uo_out[1]), DI = 10 (uo_out[2]). The chip drives these.
  - DO = uio 0. The EEPROM model drives it, with a pull-up.
- **Chip clock:** 50 MHz. The longest frame is a 4-word READ: 73 SK clocks, about 37 us.

## Annotation class
The decoder emits one `si-bit` annotation for every bit after the start bit,
for every instruction. Together these carry the opcode, the address and the
data, so this class holds the most message content.
- `so-bit` holds only the EEPROM's replies.
- `start-bit` is constant.
- The status classes only appear when the controller polls.

The expected texts are the opcode, address and data bits of every message
in order; READ data clocks carry DI = 0. The judge also fails any `warning`
annotation, which catches CS rising with SK high and a missing start bit.

## Messages
Each test has 10 to 14 instructions:
- It always starts with EWEN.
- It always contains: WRITE to address 0 with an extreme data value; WRITE to
  address 63; a 4-word READ starting at 61-63, so it wraps past 63 to 0; a
  1-word READ; ERASE; ERAL; WRAL.
- It adds 0 to 3 random READ/WRITE/ERASE instructions.
- It contains an EWDS ... EWEN window around 1-2 instructions, so writes are
  ignored there and no cycle starts.
- Data values mix extremes (0x0000, 0xFFFF, 0x8001, 0x7FFE, 0xAAAA, 0x5555)
  with random values.
- READ lengths vary, so frames are 9, 25 or 25-73 clocks.

**Payload bits:** 8 for the opcode + address field (that field identifies
the instruction; for EWEN/EWDS/ERAL/WRAL the address field holds the
sub-opcode), +16 for a data word, +2 for READ's word count (1-4).

## Decisions where the spec leaves freedom
1. **Don't-care bits:**
   - The XXXX bits of EWEN/EWDS/ERAL/WRAL are sent as 0.
   - DI is held low during READ data clocks.
   - The spec says these are don't-care, but the decoder shows DI on every
     clock, so the test has to fix them. Both rules are stated in TASK.md.
2. **No leading zero clocks before the start bit.** The device would accept
   them (Section 2). But this decoder treats a first SK rising edge with DI
   low as a status check, so it would lose the instruction. TASK.md states
   the rule without mentioning the decoder.
3. **One instruction per CS period, exactly the instruction's clocks.**
   limits() checks the number of instruction frames and the number of SK
   rising edges in each. This is the framing in Section 3 and Table 2-2.
4. **Where the program cycle starts.** I measure the busy time from CS
   falling at the end of the erase/write instruction. My reading of the
   93Cx6 data sheets is that CS falling starts the self-timed cycle. Some
   variants may start it at the last SK edge instead; that would differ by
   less than a microsecond out of 6 ms. limits() requires that the next
   instruction's start-bit SK edge come at least TWC/TEC/TWL (the maximums)
   after that CS fall, and only for writes sent while writes are enabled.
   Status polling is allowed: CS high with no SK edges. The device model is
   busy for exactly the maximum time, so a polling controller and a
   fixed-wait controller face the same limit. I checked this with a scratch
   polling controller: it passed the decoder and the limits, the decoder
   showed Busy/Ready, and READ data, including the wrap past address 63,
   came out as expected. I deleted the scratch file afterwards.
5. **TCSH >= 0.** This is checked as "SK is low on the sample where CS
   falls". A simultaneous SK/CS fall in one sample cannot be ordered at
   20 ns resolution, and the decoder would drop the last bit anyway, so I
   count it as a failure.
6. **The EEPROM model (peers()):**
   - It changes DO at the SK rising edge (TPD 0, inside the 250 ns maximum).
   - It shows busy on DO as soon as CS rises during a cycle (TSV 0).
   - synth() runs the same model over the controller lines, so the good
     waveform carries the device's replies.

## MAX_CLOCKS / TAIL_CLOCKS
- **MAX_CLOCKS = 10,000,000 (200 ms).** The worst case is at most 8
  erase/write cycles, one of them WRAL: 7 x 6 ms + 15 ms = 57 ms, plus less
  than 0.1 ms of bits. That is about 3.5x margin.
- **TAIL_CLOCKS = 10,000.** The decoder closes a frame on CS falling, so no
  long idle is needed.

## Broken waveforms (each must FAIL)
- `fast_clock`: SK at about 3 MHz (180 ns high, 160 ns low). That is the 5 V
  column's rate used on a 3.3 V part. It fails FCLK and TCKH.
- `lsb_first`: address and data shifted LSB first, as from an SPI peripheral
  configured LSB-first. The decoded texts are wrong.
- `no_program_wait`: the next instruction starts 1 us after
  WRITE/ERASE/ERAL/WRAL, without waiting for the cycle or polling. It fails
  the program-cycle limit.
- `di_on_rising`: DI changes 40 ns after each SK rising edge (an SPI mode-1
  style shift). The decoder still reads the right bits; only the TDIH limit
  catches it.

## Unsure
- **Exact numbers:** TCKH/TCKL/TCSS/TDIS/TDIH and the program times come from
  my memory of DS21749 for the 2.5-4.5 V column. Other vendors' 93C46 parts
  (Atmel, ST) give similar but not identical values.
- **Sequential read:** whether it continues past 63 to 0 only matters for the
  model's DO data. It does not affect the judged texts.
