# Qi packet transmitter (PRx -> PTx) on Chronium: notes

## Claimed grade

**pass.** The firmware does all the protocol work: the preamble (14 ONEs), the start/parity/stop
bits, odd parity, the checksum (XOR of header and message bytes), the packet length N worked out
from the header, the differential bi-phase line code and all of its timing, the closing
transition and the quiet time between packets. The host only pushes the message bytes
(one byte per FIFO word: len(msg) writes per message, the limit is len(msg) + 4) and reads
STATUS/PC to know when there is FIFO room and when the last packet is out.

## Programs

| file | instructions | engine |
|---|---|---|
| `qi_tx.pasm` | 61 (one page) | 0 |

Configuration (handin.py): CLKDIV 499, so one tick = 500 clocks = 10 us; one bit = 50 ticks
= exactly 25,000 clocks, a half bit = 25 ticks = 12,500 clocks. OUT_BASE = IN_BASE = 8,
OUT_COUNT 1, CTRL.LOOPBACK on (so `mov pins, ~pins` toggles the line), OUT_RIGHT (LSB first),
IN_RIGHT (right shifts of the ISR divide the header), PULL_THRESH 8 (the OSR count is the bit
counter), CRC_OUT with CRCPOLY 0x0100.

How it works:
- **Checksum.** No XOR instruction exists. An 8-bit CRC with polynomial x^8 + 1 (CRCPOLY 0x0100,
  left-justified) is a rotate-and-XOR; after a whole number of bytes it equals the XOR of the bytes
  bit-reversed. Every `out x, 1` of a data bit feeds it, so after the last message byte
  `mov osr, ::crc` gives the checksum byte, LSB in bit 0, ready to send like any other byte.
- **Parity.** The ISR is a parity accumulator (`mov isr, ~isr` on each ONE, made conditional with
  `skip !xodd`, so both outcomes take the same ticks); its bit 0 is the odd-parity bit.
- **Length.** From the header h: s = h >> 5 picks the range, then a right shift of h & 127 and an
  added constant give N + 1 in Y (the number of frames after the header, counting the checksum).
- **Timing.** Every bit is 50 ticks on every path (start bit, data bit 0 or 1, parity, stop with its
  three exits: next byte, checksum, closing). The `skip` + instruction pairs keep the paths equal.
  The next byte's `pull` is inside the stop bit; the host keeps the FIFO ahead, so it never stalls.
- **Quiet.** After the closing transition, 161 ticks plus the header's decoding (about 85,500
  clocks, more than the 50,000 required) pass before the next preamble; the first packet likewise
  comes about 85,500 clocks after the setup edge (the host sets the line high in setup).

## How I checked the waveform

`check.py` (here) is a decoder written from TASK.md only: it takes the trace from
`stranger/kit/run_handin.py qi MSGS.json --trace`, splits pin 8's transitions into packets,
classifies every bit by the time to the next transition (half -> ONE, full -> ZERO), and checks
every bit duration (24,039..26,041), every half of a ONE (12,020..13,020), the closing transition,
the quiet before every packet (>= 50,000 clocks from the previous closing or from the setup edge),
the preamble length (11..25), start/stop bits, odd parity, byte count and that the bytes equal the
message followed by its XOR checksum. `mkmsgs.py` makes the message files: [0x03, 0xF6], every
range boundary header (0x00, 0x1F, 0x20, 0x2F, 0x30, 0x7F, 0x80, 0x87, 0x88, 0xDF, 0xE0, 0xE3, 0xE4,
0xFF and 0x51) with random bytes, and 10 random headers. Results on the model: see below.

- `small.json` (3 messages incl. [0x03, 0xF6]): all OK.
- `all.json` (16 boundary headers, N = 1, 2, 3, 7, 8, 9, 20, 21, 27; run with `--max 94000000
  --tail 100000`): 58,348,572 clocks, host rule OK, every packet decoded equal to its message +
  checksum, preamble 14, every bit exactly 25,000 clocks, every half exactly 12,500.
- `rnd.json` (10 random headers): 33,613,438 clocks, all OK; quiet before packets 85,500..90,500
  clocks; finish() returns about 66,000 clocks after the last closing transition (it waits for the
  engine to reach the next header pull).
- Not checked: the RTL (not available here); I rely on the manual's statement that the model
  matches it on every clock. Throughput: a packet takes 25,000 x (14 + 11 (len + 1) + 1) clocks
  plus about 86,000 of quiet, so 94,000,000 clocks hold, e.g., 10 maximum-length (29-byte) packets
  or many more short ones.

## Manual: what was hard, missing or unclear

- **No XOR and no way to read your own output without loopback** (isa.md section 3, MOV ops;
  section 1, Loopback mode). The checksum needs XOR; I used the CRC unit with poly x^8+1
  (section 2.3 does not suggest this; it only lists real CRCs). To toggle the line I needed its
  current level: `PINS` reads inputs, not `PIN_OUT`, unless `CTRL.LOOPBACK` is on. I turned
  loopback on (no input is used). Decided: this is safe since nothing else reads inputs; the
  manual does not say whether loopback affects anything outside the engines (I assume not: the
  SPI pins are said to be read separately by the host interface).
- **Restart entry and `out pc`** (section 3, "Program memory"): `out pc, 1` would be a free
  branch on a bit, but it can only reach words 0 and 1, and word 0 is the restart entry. Not used.
- **`--timing` of the assembler** (programming.md, Assembler) needs `pemu.timing`, which is not in
  sw/pemu/ here, so I counted ticks by hand and checked them on the trace.
- **`HostApi.send`** (sw/pemu/hostapi.py) gives up after 100,000 polls (300,000 clocks), less than
  one Qi byte (275,000 clocks) times the FIFO depth; I wrote my own poll loop with `bench.run`
  between reads.
- section 2.4 says what `IN` does with IN_RIGHT (new bits enter at bit 15) but I had to infer that
  `in null, n` is therefore a logical right shift by n of the whole 16-bit ISR; the trace confirms it.
- Decided unsure: preamble 14 ONEs (margin on both sides of 11..25 in case a decoder loses the
  first one); the line's idle level after a packet is whatever the closing transition leaves
  (TASK.md says only transitions matter); one byte per host word (packing two per word would also
  fit, but one per word is simpler and within the limit).
