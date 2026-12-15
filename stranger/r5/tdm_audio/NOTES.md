# Examiner notes: tdm_audio (Round 5)

## Sources
- **I2S bus specification**, Philips Semiconductors (1986, rev. 5 June 1996),
  republished by NXP as **UM11732 Rev. 3.0 (Feb 2022)**. I use these sections:
  "Serial data" (two's complement, MSB first), "Word select" (WS changes one
  clock period before the MSB, so the receiver gets a one-bit delay) and
  "Timing" (Fig. 3, Table 1: tHC, tLC >= 0.35T; transmitter delay tdtr <= 0.8T,
  hold thtr >= 0; receiver setup tsr >= 0.2T, hold thr >= 0; the example
  master transmitter's clock is given as +-10%). I worked from memory with no
  network, so I cite sections by heading, not by number. Numbering differs
  between the 1996 and 2022 editions.
- **TDM** has no standards-body document. Its frame (N slots of W bits behind
  one frame-sync pulse, one-bit delay, the "I2S-style TDM" or "DSP mode A"
  form) is the de facto format in codec and DSP data sheets. The decoder
  follows the same rule: the rising edge that samples frame sync high resets
  the slot counter, and the next rising edge samples slot 1's MSB. I could
  not quote a section for this, so TASK.md calls it the form used by codec
  data sheets and grounds it in the I2S "Word select" rule.

## Settings and why
- **Role:** the chip is the master transmitter and drives all three lines,
  on pins 8, 9 and 10 (uo_out[0..2]). No other device is involved, so
  there is no `peers()`.
- **TDM16, 16-bit slots, 256 fs, 48 kHz.** TDM8 x 32 and TDM16 x 16 are both
  very common 256 fs formats. I picked TDM16 x 16 because of how the decoder
  files its annotations: slot k (1..7) goes to class `chk`, and every slot
  from 8 on goes to `ch0`. With 16 slots, `ch0` carries 9 of the 16 slots of
  every frame, against 1 of 8 with TDM8. So the judge sees most of the
  content, and slot-ordering, bit-order and alignment mistakes all show up
  in slots 8..16. Slots 1..7 are not compared by text, but they shift the
  alignment of 8..16 if they are wrong in length. A firmware that corrupts
  only the values of slots 1..7 would pass. That weakness is accepted
  because the judge compares one annotation class.
- **Decoder options:** bps = 16, edge = rising, channels = 16. The decoder
  ignores `channels`; I set it only to document the setting.
- **Bit clock.** Nominal 12.288 MHz (T = 81.38 ns). The +-10% tolerance gives
  73.2..89.5 ns, and on the 20 ns grid only 80 ns (4 clocks, 12.5 MHz,
  1.7% fast) fits. So the test needs no fractional divider, and I did not
  choose the setting for that reason. The chip clock stays at 50 MHz: the
  shortest frame is 1,024 clocks.
- **Pauses between messages.** The host link is slow (each message is up to
  6 frames = 96 words, and RTL writes go over SPI), and the decoder emits a
  slot whenever 16 bit clocks pass with no frame sync. So a stream that
  keeps clocking idle frames, or clocks with no frame sync, would add texts.
  I therefore allow the bit clock to stop between messages, and also allow
  it to run straight on into the next message. Inside a message the frames
  must be back to back: one sample rate, no underrun.
- **Frame-sync width.** TASK.md specifies a pulse one bit clock wide (DSP
  mode A). limits() does not check the width: I know no spec section that
  makes a wider pulse wrong, and the decoder uses only the rising edge.

## Messages
A message is a list of 1..6 frames, and each frame is 16 signed ints
(-32768..32767). Every draw has a 1-frame message and a 6-frame message,
plus random counts. About 30% of samples are extremes (-32768, 32767, -1, 0,
1, -2, 0x5555, -0x5556, 0x0F0F, -0x7FFF, 0x4000, -0x4001). Some frames are
all extremes, and some alternate a pattern with its inverse. The rest are
uniform. Payload bits = 256 per frame (16 x 16 sample bits), so the host may
write at most 32 x frames + 4 words.

Expected texts: `Channel s: %04x` of the unsigned 16-bit value, for slots
s = 8..16 of every frame, in order.

## limits() (all from UM11732 "Timing" unless noted)
1. Bit clock period, rising edge to rising edge, within 12.288 MHz +-10%.
   A gap longer than 1.1T counts as a pause, and is allowed only after the
   last frame of a message (item 4).
2. tHC and tLC >= 0.35T (>= 2 clocks).
3. SD and frame sync (WS) never change in the 0.2T before a rising edge,
   which also covers "not on the edge itself" (tsr >= 0.2T, thtr >= 0). Within
   a running clock they also change no later than 0.8T after the rising edge
   (tdtr). At 4 clocks per bit, tdtr is implied by the setup rule.
4. Frame structure (the TDM format, not a "Timing" table item): frame-sync
   rises, as sampled on rising edges, are exactly 256 bit clocks apart
   within a burst. Each burst carries whole frames of 256 bits after its last
   sync, bursts end only at message boundaries, and the total number of
   frames equals the messages' frame count.

Extra checks (not in selftest) with hand-built valid variants: one stream with
no pauses, data changing 1 clock after the rising edge, and the clock idling
high in pauses. All passed. A message split by a pause failed limits as
intended.

## Broken waveforms
- `lsb_first`: each sample sent LSB first (wrong bit order). Fails on texts.
- `sync_on_msb_no_delay`: frame sync high on slot 1's MSB, with no one-bit
  delay (left-justified / DSP mode B confusion). Fails on texts.
- `data_changes_on_rising_edge`: lines driven on the sampling edge. The
  stand-in decodes it correctly, so limits must catch it (setup).
- `bitclock_too_fast`: 3 clocks per bit (16.7 MHz). Decodes correctly, but
  limits fail it on the period (and on tLC).
- `underrun_pause_inside_message`: the clock stops for 4 us inside a
  multi-frame message (FIFO underrun). Decodes correctly, but limits fail it.

## Clocks
MAX_CLOCKS = 8,000,000. The wire time is at most about 75k clocks (12 x 6
frames x 1,024), and the host time is roughly 1,300 words at a few hundred
clocks each on the SPI link, so about 0.5 M. That leaves well over 2x
margin. TAIL_CLOCKS = 10,000: the decoder emits a slot on its LSB rising
edge, so it needs nothing after that.

## Unsure
- Section numbers of UM11732 (cited by heading).
- Whether using the +-10% figure as "the" tolerance is fair. It is the only
  clock tolerance the I2S spec states. On this grid it gives the same answer
  as demanding exactly 80 ns.
