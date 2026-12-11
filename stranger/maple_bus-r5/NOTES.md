# Maple bus transmitter on Chronium: notes

## Claimed grade: **pass**

All messages (0..255 data words) are sent as complete frames. The firmware makes
every edge: the start pattern, the bits, the checksum and the end pattern. It also
computes the checksum itself, using the CRC unit (see below). The host only copies
the message's fields into the packet RAM and starts a DMA channel:

    N = len(words), (N << 8 | src), (dst << 8 | cmd), then each data word as two
    16-bit halves (high half first)

Host writes per message: RAM_ADDR + (3 + 2N) RAM words + DMA0_ADDR + DMA0_COUNT =
2N + 6, within the limit 4(N+1) + 4. finish() only reads. No pin register or pin
configuration is written after setup().

## Programs

| file | instructions |
|---|---|
| `maple_tx.pasm` (engine 0, CLKDIV 0) | 56 (one page) |

`handin.py` loads it. `check.py` is my checker; it is not part of the firmware.

## How it works

- **Pins.** I use `SET_BASE 0`, `SET_COUNT 2`, so `set pins, v` drives SDCKA = v[0]
  and SDCKB = v[1]. Both lines are push-pull, with idle high set in setup (PIN_OUT
  first, then PIN_OE). No side-set is used, so pins change only on a `set pins`. The
  current bit's value is held in which code block is running: E0/E1 for even bits,
  O0/O1 for odd bits. The shared code (pull, checksum, end test) therefore never
  touches the pins.
- **Bit timing.** Every bit is 25 ticks (500 ns) from one clocking fall to the next.
  The fall is at tick 0. At tick 11 (even bits) or tick 13 (odd bits) the "mid"
  write happens: the old clock line takes the next bit and the old data line goes
  high. That write only ever makes rising edges. Every path through a block
  (bits left in the OSR, pull the next half, load the checksum, end of frame) is
  padded with delays to the same tick count.
- **Checksum on chip.** The CRC unit runs with `CRCPOLY = 0x0100`, which is an 8-bit
  CRC with polynomial x^8 + 1, left-justified, init 0. `CRC_OUT` feeds every
  `out x, 1` into it. Because x^8 ≡ 1, the CRC of a byte-aligned message is the XOR
  of its bytes, which is the Maple checksum. When the data runs out it is moved into
  the OSR with 8 bits left: `mov isr, crc` / `in null, 8` (IN_RIGHT) /
  `mov osr, isr` / `out null, 8`. Flag 0 records that this has been done; when the
  OSR next runs empty, the frame ends.
- **Start pattern.** SDCKA falls. SDCKB pulses low 4 times (13 ticks low, 13 high).
  SDCKA rises. 13 ticks later SDCKB takes bit 0, and 12 ticks after that SDCKA
  falls as the clock for bit 0.
- **End pattern.** After SDCKB's fall for the last checksum bit: 13 ticks later
  SDCKA goes high. SDCKA then pulses low twice (13 ticks low, 13 high). SDCKB rises
  13 ticks after SDCKA's last rise. There are then at least 21 ticks of idle before
  the next frame can start.
- **Feeding.** DMA channel 0 (wide registers, because a message can be 513 words)
  keeps the TX FIFO full, so the bit stream never depends on host speed. send() waits
  (reads only) until the previous message's DMA count is 0 before it reuses the RAM.
  finish() waits (reads only) until the DMA is done, the FIFO is empty and the
  engine is stalled on its idle `pull` at PC 0.

## How I checked the waveform

- `check.py MSGS.json TRACE` is a decoder I wrote from TASK.md. It rebuilds the
  edges of pins 0/1 from the `run_handin.py --trace` output. It requires:
  - idle high, a start pattern with exactly 4 SDCKB pulses, and bits clocked
    alternately by A and B, with the other line sampled at each fall;
  - an end pattern of two SDCKA falls with SDCKB low, then SDCKB rising.

  It checks the decoded bytes, including the XOR checksum, against the messages. It
  also checks the timing: every clocking fall-to-fall from the first bit to the last
  checksum bit must be 20..30 clocks, and there must be no edge within 5 clocks
  (100 ns) of any falling edge.
- Runs: 10, 16, 16 and 34 random messages, with lengths 0, 1, 2, 3, random and 255
  words, plus all-0 and all-1 fields and the TASK example. All decoded correctly
  with no timing problem. The host rule was OK on every run. Clocking falls are
  exactly 25 clocks apart. The closest edge to any fall is 11 clocks (220 ns).
- `.tmp/slow.py` reran a set with every host write and read delayed by 250 clocks,
  as a stand-in for SPI on the RTL. The waveform was identical in shape and decoded
  correctly.
- Sanity check of the checker: given a message whose cmd differs from what was sent,
  it reported the byte and checksum mismatch.
- Not checked: the RTL itself (not available here) and the judge's own decoder. My
  decoder is my own reading of TASK.md, so a different reading of the start/end
  patterns by the judge is the main remaining risk.

## What was hard, missing or unclear in the manual

- **isa.md §2.3 (CRC unit).** It only lists CRC polynomials. That x^8+1 (0x0100)
  turns the unit into a byte-XOR accumulator is not mentioned; I worked it out. The
  CRC rule did work exactly as written.
- **isa.md §2.4.** The wording for an `IN` of n bits with `IN_RIGHT` ("new bits
  enter at bit 15") does not say directly that `in null, 8` gives ISR >> 8. I
  assumed it, and the decoded checksums confirm it.
- **isa.md §3a / register map.** The short `DMA0` form only reaches words 0..127
  with a count up to 254, which is too small for a 255-word message (513 halves).
  The wide `DMA0_ADDR`/`DMA0_COUNT` registers are described, but programming.md only
  mentions them in passing.
- **isa.md §3, conditions.** `osre` as a skip/wake condition means "OSR empty",
  while `jmp !osre` means "not empty". The manual says so, but it is easy to get
  backwards.
- **Side-set vs. state-in-code.** With 2 side-set bits, every instruction must
  rewrite both lines, which forces every shared code path to be duplicated per bit
  value. Doing all pin writes with `set pins` avoided this. programming.md's tips
  steer toward side-set for clocks.
- The `mov y, y + y` form (doubling) is not shown anywhere, but it follows from the
  encoding and the assembler accepts it.

## Decisions I was unsure about

- **Host data.** The host passes N = len(words) as a separate word, and packs the
  header bytes as (N, src) and (dst, cmd), i.e. in wire order. I read this as
  "splitting the fields into bytes or words", not as protocol work. N is the
  frame's own length field. The firmware derives the word count (2N+2 halves) from
  N itself.
- **Start pattern details.** SDCKB returns high after its 4th pulse, and only after
  SDCKA rises does SDCKB fall if bit 0 is 0. My reading of TASK.md is that this data
  change is allowed (it is ≥100 ns from every fall).
- **End pattern.** If the last checksum bit is 0, SDCKA is low after the last clock;
  it is raised 13 ticks after that clock before the two pulses. Pulse widths of
  ~260 ns are my choice; the task gives only the 100 ns rule.
- Frames are separated by idle time that depends on the host (send() returns once
  the DMA is started; the next message is loaded once the previous message is all in
  the FIFO). TASK.md allows idle between frames.
