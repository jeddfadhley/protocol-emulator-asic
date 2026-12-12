# Examiner notes: usb_power_delivery (receive round)

Spec relied on (from memory, no network): USB Power Delivery Specification Rev 3.0
(usb.org). Chapter 5 (physical layer): 5.4 4b5b line code, Table 5-1; 5.5 / 5.6.1.2
ordered sets (SOP*, Hard Reset, Cable Reset); 5.6 packet format (preamble, SOP*,
header, data objects, CRC, EOP); 5.6.2 CRC-32; 5.8.1 BMC encoding, preamble and end of
transmission; 5.8.5 BMC common/transmitter parameter tables and the Tx eye mask.
Chapter 6: 6.2.1.1 message header (Table 6-1), 6.4 data messages (PDO, RDO, BIST, VDM),
6.5.1 extended header. Section and table numbers are as I remember them for Rev 3.0;
they move between revisions, so TASK.md cites sections, not table numbers, where unsure.

## Settings
- Decoder `usb_power_delivery`, channel `cc1` on bit 16 (ui_in[0]); `cc2` unused: a
  monitor on the active CC wire sees all traffic. ui_in[7] avoided (manual: tie high
  at power-up). Option `fulltext` fixed to `no` (it only adds a text with a timestamp).
- Clock 50 MHz. Signals are 0.45 to 0.8 M clocks, far below 40 M. No reason to lower it.
- Line idles low. BMC is polarity-free; the decoder only times edges.
- TAIL_CLOCKS = 60,000: the decoder closes a packet only when its 1 ms skip (50,000
  samples) expires after the last edge.

## Annotation class
`sym` (the 4b5b symbol row). It carries every symbol of every packet: the 4 K-codes of
the ordered set (so the SOP* kind and resets), all header and data nibbles, the CRC and
EOP. `data` holds only the data objects, `header` only the header, the type rows only a
summary; the full-text row has a timing-dependent timestamp. So `sym` carries the most.

## Messages
`{"sop", "header", "data"}` - exactly what a monitor can know from the wire (the CRC is
a check field, dropped). A realistic conversation, 12-15 messages: six transactions drawn
from Source_Capabilities (1-7 PDOs, every PDO type incl. PPS APDO), Sink_Capabilities,
Request, control messages (every defined type, Rev 3.0-only ones only at Rev 3.0), BIST
Carrier Mode, BIST Test Data (7 objects), unstructured VDM (0-6 VDOs), Discover
Identity to SOP'/SOP'' with the cable plug's ACK (Cable Plug bit set), and at Rev 3.0
Alert, Battery_Status, Get_Country_Info and a chunked Source_Capabilities_Extended
(extended header + 24 bytes = 7 objects). One 7-object packet always. Every packet is
followed by its GoodCRC (same MessageID, roles swapped), as a monitor sees when the
sender gets the normal reply: the reply is on the same wire, so it is part of the signal
and a message. Spec revision field 1.0/2.0/3.0 per conversation, data roles sometimes
swapped, MessageID counters start random (wrap 7 -> 0). Data objects use 0 and
0xFFFFFFFF now and then. The list ends with either a SOP'_Debug/SOP''_Debug packet
(random header incl. reserved bits/revision 11, 1-7 objects, no reply: the spec leaves
Debug use to vendors, so I assume no GoodCRC) or a Hard/Cable Reset (no reply, no
header), or nothing. Control message types >21 are not used (not defined in Rev 3.0).
Payload bits: 3 (ordered set, one of 7) + 16 + 32 per object; reset 3.

## Timing (each drawn per packet from rng; per edge for jitter)
| parameter | range | spec |
|---|---|---|
| bit rate after preamble | 270-330 kbit/s | fBitRate, 5.8.5 |
| preamble rate vs rest | within 0.25 % (and still 270-330k) | pBitRate, 5.8.5 |
| each transition offset | +-(0.015 UI - 10 ns), then rounded to 20 ns | Tx eye mask X1Tx, 5.8.5 |
| gap last edge -> next preamble | 25-195 us | tInterFrameGap min; tTransmit max |
| lead idle | 1,000 clocks + one gap | as above |
| end of packet | trailing edge at end of last bit; if high, low after 1/2 UI | 5.8.1 |

Jitter: the eye mask value 0.015 UI is from my memory of the Tx mask X values; mid-bit
transitions of a 1 are given the same window (real BMC transmitters derive both from one
2x clock). Gap maximum: the spec has no maximum between frames; 195 us is tTransmit, the
latest a GoodCRC may start, and I use it for all gaps (real stacks answer or continue
within that; longer idle would only pad the signal). The end-of-transmission rule (extra
half-UI high pulse when the trailing edge leaves the line high; tHoldLowBMC >= 1 us low
before release) is my reading of the 5.8.1 figures; releasing the line keeps it low here.

## Corners
- `fast`: 330 kbit/s after the preamble, preamble 0.25 % slower (329.2k), gaps 25 us,
  jitter at full +-J alternating sign per edge (worst short/long intervals).
- `slow`: 270 kbit/s, preamble 0.25 % faster (270.7k), gaps 195 us, jitter alternating
  with the opposite phase.

## Unsure
- Exact table numbers and the Tx-mask jitter figure (see above).
- Whether a monitor would see Debug packets acknowledged; chosen: no reply.
- 4b5b bit order: codes written bit4..bit0, bit 0 sent first (as Table 5-1 and as the
  decoder expects); stated explicitly in TASK.md.
