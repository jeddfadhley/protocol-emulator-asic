# CAN transmitter on Chronium: notes

## Claimed grade: **pass**

The firmware does all the protocol work. It builds the frame bits, computes the
CRC-15 on chip, inserts the stuff bits and times every bit. The host only passes
the message's fields, and per message it uses fewer host writes than the limit
(see below).

## Files

| File | What |
|---|---|
| `handin.py` | `setup`, `send` and `finish` |
| `can_tx.pasm` | engine 0, the transmitter. **Generated** by `gen_can_tx.py` (do not edit by hand) |
| `metronome.pasm` | engine 1, the 100-clock bit timer |
| `gen_can_tx.py` | generates `can_tx.pasm` (it lays out the pages and computes the return addresses) |
| `check.py`, `wirecmp.py`, `mkmsgs.py` | my own checking tools; the hand-in does not use them |

## Instruction counts

- `can_tx.pasm` has 183 words in 3 pages: 163 instructions plus 20 `nop` padding
  words that are never reached. The bit sender `send` is 26 instructions, and
  each page has its own copy (3 × 26 = 78).
- `metronome.pasm` has 4 instructions.

## Design

- **Pin.** uio 0 is driven open-drain. `PIN_OUT[0]` stays 0. The firmware
  writes only the pin's direction: 1 pulls the line low (dominant), 0 releases
  it (recessive). The pin is never driven high. It is released from reset, and
  `setup` clears `PIN_OE` and `PIN_OUT[0]` explicitly.
- **Timing.** Engine 1 (CLKDIV 0) sets event flag 0 every 100 clocks
  (`set flag [31]`, `nop [31]`, `nop [31]`, `nop [3]`). Before every bit it
  drives, engine 0 runs `wait 1 flag 0` and then the pin write. Every bit is
  therefore exactly 100 clocks, whichever code path ran in between. The longest
  path between two bits is about 35 instructions, well under 100.
  - Before each SOF the firmware clears the flag, so the SOF never starts on an
    old tick.
  - At power-up the firmware waits 14 ticks before the first frame (the first
    SOF was at clock 1623).
  - After the CRC it sends 14 recessive bits: CRC delimiter, ACK, ACK
    delimiter, 7 EOF bits, 3 intermission bits and 1 bit of margin.
- **Frame building (engine 0).** OUT shifts right, so `out null, 1` sends OSR
  bit 0. Each host word is bit-reversed with `mov osr, ::osr`, and its leading
  zeros are dropped with `out null, k`.
  - The firmware supplies the SOF, SRR = 1, IDE, r1 and r0 itself.
  - It puts the 7-bit RTR, 0, 0, DLC group together from w0 before the frame
    starts, and parks it in the CRC unit's spare half (`CRC_X`, reached with
    `mov crc, crc swap`).
  - During the data field the same spare half holds the count of bytes left.
- **CRC.** `SHIFT.CRC_OUT` is on, with `CRCPOLY = 0x8B32` (0x4599 << 1) and the
  register set to 0. Each frame bit is fed in by the `out null, 1` that moves
  past it, so stuff bits are never fed in.
  - Every other OUT has n ≠ 1, so it does not touch the CRC. Two 1-bit OUTs in
    the header parse happen before the register is set to 0.
  - The 15-bit CRC is sent MSB first from `::crc` shifted left by one.
- **Stuffing.** The ISR holds the history of sent bits (stuff bits included).
  After each bit the firmware keeps only the last 5 bits (`in y, 5` trick) and
  tests them for 00000, then (inverted) for 11111. A stuff bit resets the
  history to 00001 or 11110.
  - The check also runs after the last CRC bit, so a stuff bit right after the
    CRC is sent when the CRC's last 5 bits are equal.
- **Host.** Per message, `send` writes words into one of two packet-RAM areas
  and then starts DMA channel 0. It waits (reads only) until the previous
  message's DMA count is 0 before starting the next one. The words are:
  - `w0 = ext | rtr << 1 | len(data) << 2`
  - the id: one word for base format (the 11-bit id). For extended format,
    three words: `id >> 18`, `(id >> 16) & 3` and `id & 0xFFFF`
  - one word per data byte

  The firmware does not start a frame until it has pulled w0, and by then the
  whole message is already in the packet RAM. So a slow host (on the RTL, over
  SPI) can only lengthen the gaps; it cannot make the chip run short of data
  in the middle of a frame.
- **Host writes per message.** Base format uses `len + 4` writes against a
  limit of `len + 7`. Extended format uses `len + 6` against `len + 9`.
  `finish` writes nothing. It polls (reads only) until the DMA count is 0, the
  TX FIFO is empty and PC0 is back at the idle `pull`.

## How I checked the waveform

1. **Runs.** I ran `stranger/kit/run_handin.py can MSGS --trace` on 5 message
   sets made by `mkmsgs.py`: 32 + 4×72 = 320 frames. They include:
   - ids 0, 0x7EF and 0x1FBFFFFF
   - 8 bytes of 0x00 or 0xFF (heavy stuffing)
   - remote frames in both formats
   - id 0x3FFFF (the run of ones crosses the SRR/IDE bits)
   - 4 messages whose CRC ends in 5 equal bits, chosen so that a stuff bit
     follows the CRC
   - random messages

   The host-word rule was reported OK every time.
2. **`check.py`, a decoder I wrote from TASK.md.** It samples at 75 %,
   re-synchronises on falling edges, removes stuff bits (and reports stuff
   errors), parses base and extended frames, and checks the CRC with a separate
   bitwise CRC-15. It also checks SRR, r0, r1, the CRC delimiter, the ACK
   delimiter, the EOF and the decoded fields against the messages. On timing,
   every edge must lie exactly on the 100-clock grid counted from its SOF, the
   bus must be idle for 11 bits or more before the first SOF, the gap from the
   end of EOF to the next SOF must be 3 bits or more, and there must be no edge
   after the last frame.
   - Result: all 5 runs OK.
3. **`wirecmp.py`, bit by bit.** It compares the wire with a reference encoder
   (frame bits → CRC → stuffing → 10 recessive bits).
   - Result: 0 mismatches.
   - Every pin change inside a frame falls on SOF + 100·k exactly.
   - The shortest gap from the end of EOF to the next SOF was 400 clocks (4
     bits).
   - The first SOF was at clock 1623.

What I could not check: the run here has no receiving node, so the ACK slot is
recessive. My checkers allow for that. The firmware never reads the bus, so a
dominant ACK from the judge's receiver changes nothing in what it sends. I did
not run the RTL either. The manual says the model matches the RTL on every
clock, and nothing in this design depends on host timing.

## Hard, missing or unclear in the manual

- **Return from a subroutine (isa.md §3, "Program memory and pages", and SET).**
  The manual has no call or return. `mov pc` uses only 6 bits within the page
  of the mov, and `set x` reaches only 0..31. I used `mov pc, ~x`, which
  returns to offset 63 − X (32..63), and one copy of the sender per page. The
  manual could say how to write subroutines in programs longer than a page.
- **The assembler (programming.md, Syntax).** `set x, <label>` does not take a
  label, only a number or a `.define`. That is why there is a generator.
- **CRC_OUT feeds every 1-bit OUT, whatever the destination (§2.3).** The
  manual says so, but you have to plan the parsing around it: 1-bit OUTs used
  to read fields also step the CRC. I put all such OUTs before the register is
  set to 0.
- **Wait-flag latency (§3, "Event flags").** The manual says engines read the
  flags as they were before the clock, and that engine 0's changes are applied
  before engine 1's. From that I concluded that a `clr flag` landing on the
  same clock as the metronome's `set flag` loses, so the tick still counts. It
  is not stated outright. My design is safe either way: the SOF waits for the
  next tick.
- **Example programs.** programming.md names `can_tx.pasm`, `can_rx.pasm` and
  `timing-table.md`. They are not here, as the task said.

## Decisions I was unsure about

- **What counts as "fields as given".** The host splits the extended id into
  three words (11 / 2 / 16 bits, at the SRR/IDE boundary) and sends `len(data)`
  as the DLC. I read both as "split into words as you like" and "DLC =
  len(data)" from TASK.md. The host does no line coding, CRC, stuffing or
  timing, and it does not insert any fixed bit.
- **Margin after EOF.** I added one extra recessive bit after the 3
  intermission bits, to be safe against rounding in "3 bit times after the last
  EOF bit". TASK.md says longer gaps are allowed.
- **Using DMA.** The words go through the packet RAM and DMA, not straight
  into the FIFO. RAM_ADDR, RAM_DATA and DMA0 writes all count as host writes,
  and the totals stay inside the limit.
