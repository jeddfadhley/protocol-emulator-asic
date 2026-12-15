# CAN on PEMU: notes

## Grade claimed: **pass**

Judge's last output line (`python3 stranger/judge.py can`):

    can: PASS  (119606 clocks, decoder can)

The second judge (real sigrok-cli) could not be run here: `sigrok-cli` is
not installed in this sandbox. `judge.py --export` writes the session and
manifest without errors. The `compare` step then fails with
`FileNotFoundError: 'sigrok-cli'`.

## Files

- `can_tx.pasm`: the transmitter firmware (engine 0). **55 instructions**,
  one page.
- `attempt.py`: the judge's input. It sends 12 random frames (40 % extended
  29-bit IDs, otherwise standard 11-bit IDs; DLC 0-8; random bytes) and
  expects the decoder's `data` annotations (`Data byte i: 0xNN`) in order.
- `check_local.py`: my own extra check, not used by the judge. For many
  seeds it compares the decoder's CRC-15 against an independent Python
  CRC-15, and also checks the DLC, full IDs, ACK, EOF, that there are no
  warnings, and that every edge inside a frame is a multiple of 100 clocks.
  Seeds 0-39 all pass. A scratch test (`.tmp/edge_cases.py`) also passes on
  forced edge cases: all-0x00 and all-0xFF data, ID 0, and frames where a stuff
  bit follows the last data bit or the last CRC bit.

## What the firmware does and what the host does

The firmware makes every bit on the wire:
- bit timing: 20 ticks per bit with CLKDIV 4, so 100 clocks per bit, which is
  500 kbit/s at 50 MHz. Every path through a bit cell is exactly 20 ticks.
- bit stuffing from SOF through the CRC sequence, including a stuff bit after
  the last CRC bit.
- the CRC-15, computed by the engine's CRC unit (`SHIFT.CRC_OUT`, CRCPOLY
  0x8B32) while the bits go out, then sent MSB-first and stuffed.
- CRC delimiter, ACK slot (recessive from us), ACK delimiter, 7-bit EOF and
  intermission.

How it works: it needs four pieces of state (bits left, equal-bit run
length, last level, current bit) but has only X and Y. The last level is
kept in the program counter: there are two copies of the bit-cell code,
one for "last bit was 1" and one for "last bit was 0". The current bit is
read back from the bus pin with `jmp pin` (JMP_PIN = the CAN pin) one tick
after it is driven, the way a CAN controller reads back RX. X counts the
bits left in the phase, Y counts the equal bits still allowed before a stuff
bit, and flag 0 marks the CRC phase.

The host only feeds data. For each frame it sends one word holding N-1
(N = number of unstuffed bits from SOF to the last data bit), then those bits
packed MSB-first into 16-bit words. The host builds the header fields (SOF
0, ID, RTR/SRR/IDE, r1/r0 = 0, DLC) and the data bytes. It does not compute
the CRC, the stuffing or the timing, so I claim plain **pass**, not "pass with
host help".

The other side: CAN needs a receiver to ACK. `attempt.py` attaches
`AckNode`, a Python model of a receiving node on the same wire. The pin is a
GPIO, which the bench models as a wired-AND bus with a pull-up. The node
samples mid-bit, destuffs, follows the DLC, and pulls the ACK slot dominant.
The decoder shows `ACK slot: ACK` for every frame.

Setup by the host: pin 0 (uio[0]) is set high, then its output is enabled
(recessive idle), as the example does for UART.

## Decisions (unsure points)

- **Annotation class `data`.** The judge compares one class only. I chose
  the payload bytes because they are the "message". Frames with DLC 0 add no
  text. IDs, DLC and CRC are checked by `check_local.py` instead.
- **Identifiers with ID[10:4] all recessive** (`(id & 0x7F0) == 0x7F0`) are
  redrawn. CAN forbids them and the decoder warns on them. This is a protocol
  rule, not a way to make the messages easier.
- **Remote frames are not sent.** This decoder reads data bits for any DLC,
  even when RTR = 1, so a remote frame with DLC > 0 would decode
  differently from what the protocol means.
- **SOF is fed into the CRC.** CRC-15/CAN covers SOF, and with init 0 a
  leading 0 leaves the CRC unchanged anyway.
- **The gap between frames is free-running.** After the 13 recessive trailer
  bits the engine waits on `pull` for the next frame. Only the bits inside a
  frame are cell-exact.
- **Push-pull drive.** The engine drives the pin push-pull (OE = 1) rather
  than open-drain. A real controller's TXD feeds a transceiver, and the
  bench's wired-AND still lets the ACK node pull the line low.

## Manual: hard, missing or unclear

- **programming.md, "Syntax"**: `.define` exists, but delays and operands
  cannot be expressions (`[B-5]` fails with "bad number or unknown symbol").
  I wrote the delays as numbers and put the formulas in comments.
- **isa.md 2.5 (`skip`)**: "a cancelled instruction still takes its
  `1 + delay` ticks". This is easy to miss when the skipped instruction is a
  `jmp` with a long delay, because the delay is paid either way. I arranged
  the skip so the cancelled `jmp` has no delay.
- **isa.md 2.3 / SHIFT**: the manual does not say outright that `CRC_OUT`
  feeds the bit of *any* `OUT dst, 1`, not only `out pins`. I read it in the
  model (`n == 1`, any destination). I use only `out pins, 1`, so it did not
  matter here.
- **programming.md, example list**: it names `can_tx.pasm` and
  `can_rx.pasm`, which were removed for this test, as expected.
- **isa.md section 1** gives the input synchronizer delay (seen two
  clocks later) only for inputs. It was clear enough that a read-back with
  `jmp pin` one tick (5 clocks) after the write is safe. Clarification 1 pins
  this down exactly.
