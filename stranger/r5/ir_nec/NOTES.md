# Examiner notes: ir_nec (Round 5)

## Sources
No network in this session; everything below is from my knowledge of the public spec.
- [SBP] SB-Projects, "NEC Protocol", https://www.sbprojects.net/knowledge/ir/nec.php:
  *Features* (8-bit address and command, sent twice, 38 kHz carrier, bit times
  1.125/2.25 ms), *Modulation* (560 µs burst of about 21 carrier cycles, 0 = 1.125 ms,
  1 = 2.25 ms, recommended duty 1/4 or 1/3), *Protocol* (9 ms AGC burst, 4.5 ms space,
  address, ~address, command, ~command, LSB first, final 560 µs burst), *Repeat codes*
  (9 ms burst, 2.25 ms space, 560 µs burst, about every 110 ms while held), *Extended NEC*.
- [NEC] NEC µPD6121/µPD6122 remote-control transmitter data sheet (transmission code
  and repeat code timing). All times derive from a 455 kHz resonator: T = 562.5 µs,
  carrier fosc/12 ≈ 38 kHz at duty 1/3, frame cycle 108 ms (192 T). I quote these from
  memory; the exact page/figure numbers could not be checked.

## Choices
- **Mode: standard NEC** (8-bit address + inverse). It is the protocol as [SBP] defines
  it; extended NEC is described there as a variation. Decoder option extended = no.
- **Wire: the modulated LED drive**, active high, 38 kHz carrier (decoder polarity
  active-high, cd_freq 38000). The role is the transmitter (a remote control); what a
  real NEC transmitter IC puts on its output pin is the carrier-modulated burst train.
  The demodulated active-low form is a *receiver's* output, so I did not use it.
  Carrier detection in the decoder: edges closer than int(50e6/38000)+1 = 1316 clocks
  count as "carrier on", so any duty works for it; limits() checks the period.
- **Pin 8 = uo_out[0]**: only the chip drives the LED.
- **Clock 50 MHz**: one frame is 67.5 ms = 3.4 M clocks, well below 40 M.
- **Annotation class: command** ("cmd"). In standard mode the address and command
  classes both carry 8 bits; the command is what changes from key to key. The address
  is still checked: the decoder warns on a bad inverse, and limits() compares every
  space with the bit the messages require (so a wrong address or repeat count fails).
- **Messages**: 8 per test, `{"address", "command", "repeats"}`. Fixed extremes in
  every draw: (0x00,0xFF), (0xFF,0x00), alternating 0x55/0xAA in both fields, single
  bit 0x01/0x80 in both fields; 4 random pairs; shuffled. Repeats 0-3: two messages
  per draw are held (1 and 3 repeat codes, the maximum), at random positions, so every
  draw has the same total length. Payload = 8 + 8 + 2 (repeat count 0-3) = 18 bits.
- **MAX_CLOCKS 130 M**: 8 frames + 4 repeat codes at the 108 ms cycle ≈ 12 × 108 ms
  ≈ 65 M clocks; 2x margin. TAIL_CLOCKS 100 000 (2 ms) > the decoder's 1316-clock
  carrier-off timeout, needed to see the end of the final burst.
- Only 8 messages because of the 108 ms cycle: the traces are already ~60 M clocks.

## Limits (limits()) and tolerance
Neither source states a tolerance. My decision: **±5 % of nominal on every duration**,
plus **one carrier period (26.3 µs) on mark and space lengths**, because a burst is a
whole number of carrier cycles ([SBP] "about 21 cycles"; a transmitter with a
free-running carrier gated by the envelope shifts edges by up to one period). The two
sources themselves differ by up to 1.9 % (560 vs 562.5 µs, 110 vs 108 ms), and ±5 %
accepts both. The decoder applies ±8 % to burst-start-to-burst-start times only.
Checked (all from [SBP] Modulation/Protocol/Repeat codes and [NEC]):
1. Carrier: each period inside a mark, except the first, 38 kHz ±5 % (the first may
   be cut short when a free-running carrier is gated on mid-cycle; I verified that such
   a transmitter, with 560 µs units, 110 ms cycle and duty 1/4, passes limits()); LED never steadily on longer than a
   period (no unmodulated marks). Duty is only "recommended" in [SBP], so not judged.
2. Mark lengths (9 ms, 562.5 µs) and space lengths (4.5 ms, 2.25 ms, 562.5 µs,
   1.6875 ms), each as the messages require: this catches 9/4.5 ms split errors, a
   wrong final burst, mark/space splits within a bit the decoder accepts, and content.
3. Frame cycle [NEC] 108 ms: a repeat code starts 108 ms ±5 % after the previous start;
   a new frame at least 108 ms −5 % after the previous start (the encoder's cycle).
4. Number of bursts equals what the messages need; LED off at the end of the trace.
A mark is measured from its first rising edge to one mean carrier period after its last
rising edge; a low gap > 4000 clocks (80 µs, 3 carrier periods) ends a mark.

## Broken waveforms (each FAILS)
- `no_carrier`: marks are steady LED-on (envelope only). The decoder still decodes it;
  limits() fails it (no carrier).
- `msb_first`: every byte MSB first. Decoder shows wrong commands; limits() also fails.
- `short_cycle`: frames/repeats 92.5 ms start to start (25 ms gap after a frame) instead
  of 108 ms. The decoder accepts it; limits() fails it.
- `no_stop_burst`: the final 562.5 µs burst omitted. The decoder loses the 32nd bit /
  mis-frames; limits() counts too few bursts.

## Unsure about
- The tolerance (no source gives one); the +1-carrier-period allowance on marks/spaces.
- Minimum spacing between *different* key presses: [NEC]'s fixed 108 ms cycle is my
  basis; [SBP] only states the repeat interval.
- A hand-in whose idle time before the first frame happens to be ≈ 11.25 ms or 13.5 ms
  could confuse the decoder (it measures from sample 0); not a spec rule, not checked.
- Annotation choice address vs command (equal width); command chosen, address covered
  by limits().
