# Examiner notes: usb_power_delivery (Round 5)

Spec relied on (from memory, no network): USB Power Delivery Specification Rev 3.1 (chapter 5
unchanged in substance from Rev 2.0/3.0): 5.3 4b5b symbol encoding (Table 5-1), 5.5 transmitted bit
ordering, 5.6.1.1 Preamble, 5.6.1.2.1 SOP, 5.6.1.3 EOP, 5.6.2 CRC, 5.8.1 BMC encoding and the
end-of-frame (trailing edge, tHoldLowBMC) figures, 5.8.4 BMC common normative requirements
(fBitRate, tUnitInterval), 5.8.5 BMC transmitter normative requirements (pBitRate, tInterFrameGap,
tEndDriveBMC, tHoldLowBMC, tStartDrive); 6.2.1.1 Message Header; 6.3/6.4 message types.
Section and table numbers are as I remember them; the values are the ones I am sure of.

## What is tested, and why
- **Role: physical-layer transmitter only.** Each message is one SOP packet. The GoodCRC
  reply and retries belong to the protocol layer (6.6/6.7) and need a receiver on the chip;
  this test is about the PHY that sigrok's decoder reads, so there is no peer and no peers().
  The MessageID is part of the given header (it increments across the test like a real
  MessageIDCounter, but the chip just sends it).
- **Settings:** 300 kbit/s BMC (the only PD BMC rate), SOP only. SOP'/SOP'' and Hard Reset are
  not drawn: the chosen annotation class would not show the SOP kind, so they would be unjudged.
- **Line model:** CC as a logic level on uo_out[0] (pin 8), low when idle, as a comparator
  output sees it. Driving vs. releasing the line is invisible to a logic trace, so tStartDrive and
  tHoldLowBMC are not checked (tHoldLowBMC, >= 1 us low after the last falling edge, is implied
  anyway by the >= 25 us inter-frame gap while the line stays low).
- **Clock:** 50 MHz. The longest frame (7 Data Objects, 429 bits) is ~1.6 ms, so no reason to lower it.
  300 kbit/s is 166.67 clocks a bit; firmware may use 166/167 or a constant 167 (299.4 kbit/s).
- **Annotation class: `data`** (one text per Data Object, index and full 32-bit value). It carries
  32 of the 48 bits of a one-object message and 224 of 240 of a seven-object one; the header class
  carries 16 bits and the source/sink classes split by power role and drop bits. Header bits
  are covered only indirectly: the object count is checked through the number of texts and the
  bit count in limits(); a wrong header with a CRC consistent with it would pass. Control
  messages (no data) give no text, but limits() checks that every frame is there with the right
  number of bits, and the decoder's CRC/EOP warnings fail a corrupted one.
- **Messages:** 10-14 per test; sizes always include 0, 1, 7, 7 plus random 0..7; header fields
  varied (type valid for the size and revision, Rev 2.0/3.0, both power and data roles, MessageID
  wrapping 7->0, extended = 0); Data Objects random 32-bit with extremes (0, 0xFFFFFFFF,
  0x55555555, 0xAAAAAAAA, ...). Control types stay within the ones the decoder can name
  (a reserved control type would make it raise) - all are real PD types anyway.
- **Payload bits:** 16 + 32 x objects (the header and the objects, nothing of the framing).

## End of frame (decision)
5.8.1: the final bit is terminated by a trailing edge; if that leaves the line high it goes back low
(the figure shows ~1 UI later) and is held low. The decoder needs this edge: without it a frame whose
last EOP bit is low loses that bit. I check the trailing edge (as the end of the last bit cell)
and that a high line returns low within tEndDriveBMC (23 us of the end of the last bit). The
delay before returning low is otherwise not checked (I am not sure of the figure's exact value).

## Limits (limits()) and sections
- tUnitInterval 3.03..3.70 us for every bit cell, fBitRate 270..330 kbit/s per frame (5.8.4).
- pBitRate <= 0.25 %: rate over the rest of the packet vs. the 64 Preamble bits (5.8.5).
- tInterFrameGap >= 25 us from the trailing edge to the next first edge (5.8.5).
- tEndDriveBMC <= 23 us for the return to low (5.8.5).
- Idle low at the start, the right number of BMC cells per frame, nothing after the last frame.
- Not checked: the Tx eye mask (5.8.5) position of the mid-bit transition of a 1 (I do not
  remember the mask numbers well enough; the decoder only requires each half < 2.5 us), rise/fall
  times and voltages (not visible in a logic trace).
- MAX_CLOCKS 4 M (16 x 7-object frames at 270 kbit/s = 1.27 M, + host/gaps, x2). TAIL_CLOCKS 100 k:
  the decoder closes a packet only after 1 ms (50 k clocks) without an edge.

## Broken waveforms
- fast_bitrate: 150 clocks a bit (3.00 us, 333 kbit/s) - limits.
- short_gap: frames 10 us apart - tInterFrameGap.
- crc_not_inverted: CRC-32 without final complement - decoder CRC warning.
- no_trailing_edge: line just returns/stays low after EOP - decoder loses the last bit (EOP warning).
- data_msb_first: Data Objects sent high nibble first - texts differ (and CRC warning).
