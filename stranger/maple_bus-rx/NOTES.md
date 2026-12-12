# Maple bus receiver (monitor) on Chronium — notes

## Claimed grade: **pass**

The firmware finds the edges, recovers the bits and their timing, reads the length
byte, counts the frame (32 + 32·len + 8 bits) from it, and packs the bits into
16-bit words. The checksum byte is received and dropped on the chip. The host only:
- follows the RX DMA ring pointer (`DMA0_ADDR`) and reads the packet RAM in order;
- splits the word stream into messages using the length byte (`w0 >> 8`), which is
  the length field itself;
- joins the 16-bit words into fields with shifts, masks and byte swaps:
  `sender = w0 & 0xFF`, `recipient = w1 >> 8`, `command = w1 & 0xFF`, and each data
  word = `swap16(a) | swap16(b) << 16`. That is the wire's "LSB byte first, MSB bit
  first" byte order put back.

The host does not compute a checksum and does not look at samples, durations or line
levels. It never reads `PIN_IN` and never writes a pin register. It does no writes
at all during `receive()`.

## Programs

| File | Instructions | Engine |
|---|---|---|
| `maple_rx.pasm` | 30 | engine 0, CLKDIV 0, IN_BASE 9, JMP_PIN 9, autopush 16, PULL_THRESH 16 |

RX DMA channel 0 runs forever (COUNT 0x7FF) into packet-RAM words 0–1023 as a ring.
Because of the DMA, the 4-word RX FIFO never relies on the host's speed. The host
polls the DMA address about every 2,000 clocks.

How it works: SDCKA is pin 8 and SDCKB is pin 9. Each loop pass takes two frame bits:
`wait 1/0 gpio 8` (SDCKA falls), then `in pins,1` (SDCKB, via IN_BASE 9); then
`wait 1/0 gpio 9` (SDCKB falls), then `mov x, ::pins` (bit 15 of the rotated pins is
SDCKA, and the bit-reverse brings it to bit 0) and `in x,1`. The OSR count is the
pair counter (`out null,1` / `jmp !osre`). Four pairs read the length byte into Y.
Then `len+1` blocks of 16 pairs follow. To find a frame start, the firmware waits for
SDCKB high (the end pattern is over), then for SDCKA to fall while SDCKB is high
(checked with `jmp pin`), then for SDCKA to rise. Data is sampled 1–2 instructions
after the clock fall is seen. That is well inside the 6-clock minimum hold, and both
lines go through the same synchroniser.

## How I checked it

I wrote my own sender (`gen.py`, from TASK.md alone). It models time in ns and
samples at 20 ns with a random phase. Each frame gets a random nominal bit time in
480–1000 ns. Each bit varies ±10 % (clipped to the range), and holds are 25–50 % of
the bit time (at least 120 ns). The start and end patterns use half-bit levels, and
SDCKB takes bit 0's level before the first SDCKA fall. Idle gaps are 2–200 µs. All
cases ran through `stranger/kit/run_receive.py`, both at the model's speed and with
`--slow 220`:
- corners: fast (480 ns), slow (1000 ns), jitter (always ±10 %), hold 25 %,
  hold 50 %, 2 µs idle, 200 µs idle (also at 480 ns), and mixed random timing.
  That is 3 seeds × 8 messages each, at both host speeds;
- 12 zero-length messages with 200 µs gaps (the worst case for the read budget):
  97 reads against a limit of 448;
- 5 back-to-back 255-word messages, at 480 ns and with 2 µs idle (DMA and host
  keep-up): pass;
- 20 more random seeds (10 messages each, rotating corners) with `--slow 220`:
  20/20 pass.

Every run returned exactly the messages sent, with the rules OK. This covers the
whole timing range in TASK.md. I did not test on the RTL (there is none here).

## Hard, missing or unclear in the manual

- isa.md §"Sources": "PINS (inputs rotated right by IN_BASE)" is short. It is only
  clear by deduction that bit 15 is pin IN_BASE−1, which makes `mov x, ::pins` a way
  to read a second input line. I checked this in `sw/pemu/model.py` (`rotr`).
- §2.6 and §3 do not say directly whether `mov y, isr` changes the ISR count
  (I assumed not, and the tests agree).
- The DMA section does not say clearly that `DMAn_ADDR` read back gives the live
  ring address. I confirmed it in the model's register read.
- `run_receive.py`/the bench: I could not tell whether the RTL bench offers
  `read_burst`. The host uses it if it is present, and otherwise falls back to
  single reads.

## Decisions I was unsure about

- No wait timeouts: a malformed or cut-off frame would leave the firmware waiting,
  and that would desynchronise the host. I accepted this because the judge sends
  well-formed frames only.
- The start pattern is not checked beyond "SDCKA falls while SDCKB is high, then
  rises". The four SDCKB pulses are not counted.
- The checksum is not verified, on the chip or on the host. It is dropped, as
  TASK.md allows.
- `receive()` stops when it has `info["messages"]` messages, or 200,000 clocks after
  the signal's length has passed.
