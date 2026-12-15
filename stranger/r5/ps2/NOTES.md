# Examiner notes: ps2 (Round 5)

## Sources
- IBM, *Personal System/2 Hardware Interface Technical Reference*, keyboard and
  auxiliary-device controller sections: open-collector clock and data, 11-bit
  frame (start 0, 8 data LSB first, odd parity, stop 1), device generates the clock.
- Adam Chapweske, *The PS/2 Mouse/Keyboard Protocol* (2003; mirror
  http://www.burtonsys.com/ps2_chapweske.htm, originally computer-engineering.org):
  "The PS/2 Interface", "Communication: General Description" (clock 10-16.7 kHz,
  device checks clock high >= 50 us before transmitting), "Bus States",
  "Device-to-Host Communication" and its timing table: T1 data-to-falling-clock
  5..25 us, T2 rising-clock-to-data >= 5 us (and <= T4-5 us), T3 clock low 30..50 us,
  T4 clock high 30..50 us.
No network here: these are from memory of the public documents. The IBM
document is not free online, so TASK.md links Chapweske's summary, which is
what nearly every implementer works from.

## Choices
- **Direction.** The decoder only decodes device-to-host (it samples on falling
  clock edges), so the chip is the device: it makes the clock.
- **Pins.** clk = uio 0, data = uio 1 (trace bits 0, 1). PS/2 lines are
  open-collector that the host may also pull low, so they belong on uio pins.
  The model shows a released uio pin as high (pull-up), as on a real bus.
- **Peers.** None. Device-to-host needs no reply; the host is passive (never
  inhibits). Host-to-device (with the device's ack bit) is not decoded by the
  decoder, so it is out of scope.
- **Options.** The decoder has none.
- **Annotation class.** `word`: one text per byte carrying the whole data byte
  (bits/start/stop/parity classes carry less).
- **Clock.** 50 MHz. A 8-byte packet takes < 10 ms (0.5 M clocks), far under the 40 M limit.
- **Messages.** One message = one device packet, a list of 1..8 bytes (8 = longest
  real packet, the Pause key in scan code set 2). 12 per run: always [0x00],
  [0xFF] (parity bit 1 and 0 extremes), [0x01,0x80,0xAA,0x55] (bit order, alternating),
  one random 8-byte packet, and 8 packets of random length 1..8 with random bytes;
  order shuffled by rng. Payload bits 8 x bytes (budget = bytes + 4 host words).
- **MAX_CLOCKS 25 M.** Worst correct: 96 bytes x (11 x 100 us + 25 us) = 108 ms
  = 5.4 M clocks; even with 1 ms idle per byte 10.6 M; 25 M is > 2x of that and
  leaves room for setup and host traffic. **TAIL_CLOCKS 250 k** (5 ms): the
  decoder closes a frame at the stop bit's rising clock edge; 5 ms covers that
  with lots of margin if finish() returns a little early.
- **synth.** 12.5 kHz (40 us high, 40 us low), data changes 20 us after each
  rising edge (T1 = T2 = 20 us), 100 us idle before the first frame and between frames.

## limits() (all from Chapweske's timing table / General Description)
T3 clock low 30..50 us; T4 clock high inside a frame 30..50 us; period 60..100 us;
T1 5..25 us for every data transition including the start bit's; T2 >= 5 us; data
changes at most once per high phase, never while clock low or on a clock edge
(the T2 <= T4-5 us bound is the same as T1 >= 5 us here); clock high >= 50 us before
the start bit's data edge (counted from the previous frame's final rising edge,
or from trace start for the first frame); start 0, **odd parity**, stop 1; no clock
pulses outside a frame; frame count = byte count; bus idle at end.
- Parity is checked in limits() because the decoder's bad-parity annotation
  class is named "parity-err", which the judge's "warn"/"error" filter does not
  match: without this, even parity would pass. Stop bit likewise is not checked
  by the decoder.
- Boundaries tested (scratch script): 30 and 50 us halves with T1 = 5 and 25 us
  and 50 us gaps pass; 29/51 us halves, T1 26 us, T2 4 us, 49 us gap fail.

## Broken waveforms
- `fast_clock_20khz`: 25 us half periods (wrong divider). Decodes; limits fail.
- `msb_first`: data bits MSB first. Texts differ.
- `even_parity`: wrong check bit. Caught by limits (see above).
- `short_gap_20us`: next start bit 20 us after previous stop (needs 50 us).
- `data_on_falling_edge`: data and clock change on the same clock (one
  instruction does both): T1 = 0. Decodes; limits fail.

## Unsure / decided
- T1 max 25 us also applied to the start bit (Chapweske's diagram shows T1 there).
- The 50 us idle before the first frame is measured from trace start (lines are
  pulled up from reset); a real device also runs a 500 ms BAT after power-up,
  which is not required here (not a timing of the frame protocol).
- No upper bound on gaps between frames: the spec has none for device-to-host.
- Some sources give T2 max as "T4 - 5 us"; it is implied by T1 >= 5 us.
