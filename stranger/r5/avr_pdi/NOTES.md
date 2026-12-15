# avr_pdi hidden test: examiner's notes

## Sources
- Atmel-8331 "8-bit and 16-bit AVR Microcontroller XMEGA AU Manual", chapter "PDI - Program and
  Debug Interface" (chapter 30 in the revisions I remember; I cite by section name because I
  cannot check the numbers offline): PDI Physical - Enabling, Disabling, Frame format and
  characters, Serial transmission and reception, Direction change (guard time); PDI Controller -
  Instruction set (LDS, LD, STS, ST, LDCS, STCS, KEY, REPEAT); Register description (STATUS,
  RESET, CTRL.GUARDTIME).
- Atmel AVR1612 "PDI programming driver" (programmer's view: the NVM key, the 8E2 frames over a
  USART in synchronous mode, sending a KEY, LDCS polling).
- These are from memory; no network was available.

## Settings
- Two-wire PDI, PDI_CLK on the RESET pin (pin 8 = uo_out[0], only the programmer drives it),
  PDI_DATA on uio pin 0 (open-drain/pull-up, shared with the target). PDI over JTAG is not covered by
  the decoder and not used.
- PDI_CLK 1 MHz. PDI is synchronous, so the spec has no bit rate and no rate tolerance; 1 MHz is a
  common programmer setting, inside every device's range, and a round 50 chip clocks. The judge does
  not check 1 MHz itself, only the spec limits below.
- Chip clock 50 MHz: the shortest test frame is microseconds long, far below 40 M clocks.
- Guard time: 128 bits after enabling (CTRL.GUARDTIME = 0), table 128/64/32/16/8/4/2/2.

## Messages
One message = one PDI instruction (dict). 16 per draw: an LDCS first (so one load always runs at the
default 128-bit guard time), then 12 shuffled units: LDS with a 4-byte address (sometimes 0xFFFFFFFF),
LDS with a 1-byte address and 4-byte data, two STS (random sizes; values max/min/random; one 4+4),
ST ptr (set the pointer), REPEAT + ST *(ptr++) with 2..64 items, REPEAT + LD *(ptr++) with 2..48
items, a single LD (*(ptr) or ptr), a single ST *(ptr), KEY (the real NVM key 0x1289AB45CDD888FF or a
random one), STCS CTRL (guard time 1..7, so the reply timing changes mid-test) followed by LDCS CTRL,
and STCS STATUS/RESET (0x00, 0x59, 0x02). Every opcode, every size code, pointer modes 0..2, CS
registers 0..2 and the REPEAT/LD/ST interplay are exercised.
- Payload bits = 8 per byte the programmer sends (instruction byte + operands). Reply bytes are the
  target's, not payload. LD's "items" is redundant with the preceding REPEAT; the LD message still
  has 8 bits, i.e. 5 host words, enough to pass n.
- Not used, decided: pointer mode 3 (reserved), CS registers 3..15 (reserved), BREAK (a real
  programmer only sends it to resynchronise after errors; the pinned decoder also handles BREAK
  oddly: `bitval == '0'` compares an int to a str, so a BREAK longer than 11 bits produces a
  spurious frame). Huge REPEAT counts are not used (the test would be minutes long).

## Annotation class
`cmd-data` (PDI commands): one text per instruction with mnemonic, operands and data, including the
target's reply bytes. It carries more of the message than the opcode or data rows.

## The target (peers)
PdiTarget samples DATA on rising edges, drives it (open-drain) right after falling edges. It accepts
one stop bit when receiving (like the hardware the decoder authors describe); after the stop-1 slot of
the last operand byte of a load it waits the stop-2 slot plus G idle slots, then sends the reply
frames back to back with two stop bits, then listens again. Parity/stop error: silent until a BREAK.
Reply contents: a small memory model (unwritten bytes = a hash of the address; STS/ST write; pointer
register with ++ by the data size; LD ptr returns the pointer; STATUS.NVMEN set by the right KEY;
RESET reads 1 after 0x59; CTRL reads back). Contents do not matter to the programmer; they only make
the expected texts depend on the messages. The exact guard counting (G counted after the stop-2 slot)
is my reading of "guard time = number of idle bits inserted when switching from RX to TX"; TASK.md
states it so a counting firmware matches, and a firmware that waits for the start bit works anyway.
Assumption about the bench (not visible to me): step(wires) is called once per clock, wires include
pin 8, and the returned low mask applies in that clock or the next; the target is robust to either.

## Limits (limits())
From the first PDI_CLK falling edge to the end of the last frame (+ the following high phase):
1. >= 16 PDI_CLK cycles with DATA high before the first start bit (Enabling: "keep PDI_DATA high for
   16 PDI_CLK cycles"). Not checked: the reset-pulse-width time of DATA high and the "first PDI_CLK
   cycle within 100 us" rule, because the trace cannot show when DATA is driven rather than pulled up,
   and setup() time is not under the firmware's control.
2. Every PDI_CLK period <= 100 us (Disabling: a PDI_CLK below approximately 10 kHz is inactive and
   disables the PDI). Measured rise-to-rise and fall-to-fall. After the last frame the clock may stop.
3. Every PDI_CLK phase >= 50 ns (3 samples): 10 MHz maximum PDI_CLK. UNSURE: I recall 10 MHz as the
   XMEGA PDI clock maximum but cannot verify; a 1 MHz firmware is far from it either way.
4. DATA changes only while PDI_CLK is low (Serial transmission: data set up on the falling edge,
   sampled on the rising edge). A change in the same sample as the falling edge counts as low.
5. Every frame has both stop bits high and is fully clocked (Frame format: 1 start, 8 data, even
   parity, 2 stop). The decoder itself only reads one stop bit, so this is a real gap it leaves.
Parity, bit order and content are checked by the decoder (texts and no error annotations).

## MAX_CLOCKS / TAIL_CLOCKS
Longest synth over 300 seeds: 326,100 clocks at 1 MHz. Host words add at most ~(310 bytes + 64)
x 128 clocks (SPI limit) ~ 48 k if fully serialised, plus firmware loading. 3,000,000 is > 5x.
TAIL_CLOCKS 10,000: the decoder closes an instruction on the falling edge after the last stop bit,
which a correct firmware already clocks before finish() returns.

## Broken waveforms (all FAIL in the selftest)
- one_stop_bit: 8E1 frames back to back (UART habit). Decodes fine; limit 5 catches it.
- msb_first: data bits MSB first. Texts wrong (decoder may even raise on the result).
- no_enable_idle: first frame after 2 idle cycles instead of 16. Decodes fine; limit 1.
- clock_paused: PDI_CLK stops 120 us between two messages (firmware waiting for the host). Limit 2.
- data_after_rising: DATA updated 5 clocks after the rising edge (wrong edge). Decodes fine; limit 4.
