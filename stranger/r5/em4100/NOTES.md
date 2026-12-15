# em4100 examiner notes

## Sources
- EM Microelectronic EM4100 datasheet ("Read Only Contactless Identification
  Device"), from memory (no network): "Memory array" (64-bit structure: 9
  header ones, 10 rows of 4 data bits + even row parity, 4 even column
  parity bits, stop bit 0; rows 1-2 = 8-bit version/customer number, rows
  3-10 = 32 data bits, MSB first), "Data rate and coding" (bit period = 64,
  32 or 16 coil periods by mask option; Manchester, biphase or PSK),
  "Operation" (the 64 bits are sent cyclically while the tag is powered).
- The sigrok em4100 decoder (pinned) was read only to choose options and
  the annotation class and to check that synth() decodes.

## Settings
- Manchester, RF/64, 125 kHz: the standard/most common EM4100 variant (and
  the only coding the decoder handles). Bit = 64 x 400 clocks = 25,600 clocks.
- Clock: 50 MHz. One frame = 1,638,400 clocks << 40 M, so no lowering.
- Polarity: decoder option "active-high". With it the decoder reads a bit as
  the level of its first half (1 = high then low). The datasheet's
  Manchester figure is stated in terms of the modulator / field, and which
  logic level a reader's demodulator shows depends on the reader, so the
  spec does not fix the pin polarity. I fixed it explicitly in TASK.md.
- Annotation class "tag": one text per frame holding all 40 bits, emitted
  only when every row and column parity is right. Rows/fields carry less.

## Messages
`{"customer": 0..255, "id": 0..2^32-1}`, 12 per run: fixed extremes (all
zero, all ones, 0x7F/0x7F7F7F7F giving runs of eight 1s next to the header
pattern, alternating 0xA5/0x5AA55AA5, single bits at field edges) plus random
ones, shuffled. Payload bits = 40 -> 9 host words.

## Framing around frames (my decisions)
The spec has a tag repeating forever; the test sends each message once.
Decided: line low until firmware starts ("no tag"), then high (idle, the
level a frame starts and ends with under this polarity), >= 1 bit idle before
the first frame, frames back to back or with high gaps of any length, and a
fall to low after the last frame ("tag leaves the field").
Why: a Manchester stream needs a transition after the stop bit to close the
stop bit's cell (the stop bit's second half is high and merges with any high
idle), so a final fall is required; starting from high idle lets the first
header bit's mid-transition be unambiguous. The lead-in of one bit time is
what a frame repeated back to back would provide (stop bit + half header
high). These are stated in TASK.md as wire requirements.

## Limits (all from "Data rate and coding": bit = 64 coil periods)
- Every in-frame transition on the ideal grid from the frame's first
  transition, +-200 clocks (half a carrier period). The datasheet gives the
  bit period as an exact number of carrier periods (the tag clocks off the
  carrier), with no other tolerance; a transmitter synchronous to the
  carrier puts each transition on a carrier period boundary, so I accept
  any transition that falls on the right carrier period (nearest = +-1/2).
  Unsure: the datasheet has no explicit tolerance; this is my reading. The
  decoder itself tolerates ~+-25% (pulse threshold 0.75 bit), hence the check.
- Lead-in >= 1 bit, gaps >= 0, a single fall after the last frame, nothing
  after it: the framing decisions above.

## MAX_CLOCKS / TAIL_CLOCKS
12 frames + lead-in = ~19.8 M clocks back to back; MAX_CLOCKS = 45 M (>2x,
leaving room for host gaps). TAIL_CLOCKS = 4 bits (102,400): the line should
already be low when finish() returns; the tail is slack.

## Broken waveforms
- bit_time_5pct_fast: bit period 0.95 x 512 us (wrong divider); decodes, limits reject.
- nibbles_lsb_first: each row's data bits LSB first (parities still right); wrong values.
- odd_column_parity: column parity computed odd; decoder flags parity errors.
- never_ends_low: line left high after the last frame; last frame never closes.
- no_lead_in: first frame starts half a bit after the line rises; misframes.
