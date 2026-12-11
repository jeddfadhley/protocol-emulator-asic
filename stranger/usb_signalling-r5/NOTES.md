# USB low-speed signalling transmitter: notes

## Claimed grade: **pass**

The firmware does all the protocol work: SYNC, the PID check nibble, CRC16
(on the chip's CRC unit), NRZI, bit stuffing (including a stuff bit before the
EOP), EOP and idle J, plus all bit timing. The host copies the message's fields
as given into packet RAM: word 0 is the 4-bit PID code and words 1..n are the
data bytes, one per word. It then starts TX DMA channel 0 with count n+1. That
is n + 3 host writes per message (limit n + 5) and 0 in finish(). Host reads
(PC0 polling) only pace the messages.

## Programs and instruction counts

| File | Engine | Words | Role |
|---|---|---|---|
| `usb_ls_tx.pasm` | 0 | 64 (exactly one page) | packet generator |
| `bitclock.pasm`  | 1 | 6 | bit clock: sets event flag 0 every 33, 33, 34 clocks (100 clocks / 3 bits = 1.5000 Mb/s average) |

Both run at CLKDIV 0. Each bit cell of engine 0 starts with `wait 1 flag 0`
followed by one pin write (`mov pins, isr`, `set pins, J/K/SE0`). Every edge
therefore has the same fixed latency from the bit clock, and the work between
cells only has to fit in a cell (the longest path is about 22 of 33 ticks).
Engine 0 keeps the next cell's line level in the ISR and toggles it with
`mov isr, ~isr` (only the low 2 bits reach pins 8/9). Y counts the 1s still
allowed before a stuff bit. The OSR (OUT_RIGHT, autopull, threshold 8) holds
the current byte. At each byte boundary, `txdata` says whether another data
byte follows. DMA has every word of the packet ready long before then. Flags
1-4 hold the packet phase: DATA vs handshake (PID bit 0), PID phase (preset the
CRC to 0xFFFF before the first data byte), and the first and second CRC byte.
The CRC is sent as `mov x, ~crc` + `mov osr, ::x`, i.e. the complement with the
highest-order bit first. For the second CRC byte, `mov osr, osr` resets the OSR
count. After the EOP (SE0 for 2 cells, then J), the firmware holds J for at
least 3 cells before it takes the next header.

## How I checked the waveform

I wrote `check.py`, a decoder built from TASK.md that does not share code with
the firmware. Its CRC-16/USB is the reflected software form, checked against
0xB4C8 for "123456789" and 0x0000 for no data. It reads the
`run_handin.py --trace` file and checks:

- SE1 never appears.
- For each packet, it fits a least-squares bit period to the J/K transitions, then checks:
  - the data rate (1.4775–1.5225 Mb/s);
  - TUDJ1 (±95 ns) and TUDJ2 (±150 ns);
  - SE0 length (1.25–1.50 µs);
  - EOP start against SOP + bits × period (−40..+100 ns);
  - SE0 → J;
  - at least 2 bit times of J before each SOP and after the last EOP.
- It samples each cell at mid-bit and decodes the bits:
  - undoes NRZI;
  - destuffs, and flags a 1 in a stuff position or a missing stuff bit before EOP;
  - checks SYNC = 0x80 and the PID check nibble;
  - checks the CRC;
  - compares PID and data with the messages.

`gen.py` makes message sets:

- set 0 holds fixed edge cases: the TASK example, DATA0/DATA1 with zero length, ACK/NAK/STALL, 8×0xFF, mixed long runs of 1s, and "12345678";
- seeds 1–5 each hold 40 random messages, biased to 0x00/0xFF;
- `find_eopstuff.py` finds packets whose last CRC bit is the sixth 1, so a stuff bit is due right before the EOP.

All sets: ALL OK, host rule OK.

Measured on the model:

| Measure | Value |
|---|---|
| Fitted period | 33.32–33.36 clocks (1.4989–1.5004 Mb/s) |
| EOP offset | −8 … +10 ns |
| SE0 length | 1320–1340 ns |

I did not run the RTL: it is not available here. The design does not depend on
host timing during a packet, because DMA feeds the FIFO and the engines are
paced only by each other through a flag.

## Manual: hard, missing or unclear

- programming.md, "Example programs": `usb_ls_tx.pasm` and the other examples
  are named but not shipped, so I wrote everything from isa.md.
- isa.md §3, "MOV destinations": `7 OSR (count = 0)` means the OSR is *full*
  (16 bits to send). This follows from §2 (16 = empty) but is easy to misread.
  I rely on it twice (`mov osr, isr`, `mov osr, osr`).
- isa.md §2.3: it does not say which OUTs feed the CRC (any destination with
  n = 1?). I feed only by `out x, 1` and re-preset with `mov crc, ~null`
  after the PID. The SYNC is made with `set pins`, so it is never fed.
- isa.md §1, loopback: it does not say whether the SPI slave's own inputs
  (ui_in[4..6]) are affected. I avoided loopback for this reason.
- isa.md §4, register map, PC0: it does not say whether the PC is relative to
  ORIGIN. I use ORIGIN 0, so it doesn't matter here.
- The 64-word page limit was the real constraint: the first draft was 69
  words. I folded the SYNC into a loop and used `.wrap` for the final jump.

## Decisions I was unsure about

- **Header word:** the host passes the PID code unchanged in its own word, and the
  packet length only as the DMA count (the number of words it copies). The
  firmware tells DATA from handshake by PID bit 0 (DATA0/1 = x011,
  ACK/NAK/STALL = xx10).
- **Bit rate:** I average exactly 1.5 Mb/s with 33/33/34-clock cells rather than a
  constant 33 (+1.0 %). The extra jitter is at most 0.67 clock (13 ns), far
  inside TUDJ1/TUDJ2.
- **Before the first J:** the pins sit at their reset level (both low, which looks
  like SE0) until the firmware drives J at start-up. TASK.md allows this.
  After that, at least 3 bit times of J come before the first SOP.
