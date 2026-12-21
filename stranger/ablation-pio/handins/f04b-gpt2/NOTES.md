# TURNSTILE sender

**Claimed grade — pass.** The host sends the address and list length as two
separate integers, then the unmodified data bytes. This takes `n + 2` writes
for `n` data bytes against a limit of `n + 5`. Engine 0 builds H. All framing,
check arithmetic, stuffing, direction choices and timing run on the chip.

| Engine | Program | Words | Work |
| --- | --- | ---: | --- |
| 0 | frame.pasm | 32 | Header, length countdown, rotating check, byte output |
| 1 | stuff.pasm | 30 | LSB-first serialization, stuffing, closing turn, park request |
| 2 | turn.pasm | 32 | Idle interval, opening turn, timed quadrature steps, parking |
| | **Total** | **94** | |

All three programs start at origin 0. They fit the three separate memories
in this run. They would exceed a single shared 32-word block.

## Design and timing

- Loopback carries bytes on pins 7–14 and a check-byte marker on logical
  pin 15. Pins 2 and 3 carry direction and a park request. These extra
  outputs are used for communication, so only pins 0 and 1 should be
  interpreted as the protocol. Setup writes the idle values before enabling
  the drivers. A and B stay enabled throughout.
- Flag 0 announces a byte, flag 1 announces a step or park request, and
  flag 2 starts a frame. A positive flag wait clears the flag. The writer
  waits for zero and holds the pins through the reader's subsequent sample.
  Engine 1 saves the marker along with the byte so engine 0 can prepare the
  next byte while that one is being sent.
- I would have used the unavailable add instruction for the check. Instead
  X holds the rotated check and the loop subtracts by counting down. For
  byte `b < 128`, compute `~(~X - b)`. Otherwise subtract `256 - b` by
  decrementing once and then another `255 - b` times. Both give the
  required low byte. The longest path has 128 decrements, well inside
  400 clocks per unstuffed byte. Duplicating the low byte in ISR and
  taking bits 14 through 7 implements the next rotate.
- Engine 1 keeps the zero count across every byte boundary and inserts the
  extra F before testing for end of byte. Its two commands for a third
  zero and the following F are consumed on separate ticks of the step loop.
- Engine 2 runs one tick per two clocks. The idle loop alone takes
  `32 × 25 × 2 = 1600` clocks. The opening starts with three 25-tick
  intervals. The fourth opening write takes 15 ticks, then the command
  path takes 10 ticks before the next write. Both directions use 14 ticks
  for the write, one jump and 10 ticks to the following write. The first
  parking step has the same timing. Later parking steps use 17 ticks for
  the write and eight for the jump, test and state calculation. Forward
  maps `(A,B)` to `(~B,A)`, reverse to `(B,~A)`. Parking tests for 11
  before each forward step.
- The initial idle and opening let the four-word FIFO fill over SPI.
  `bench.send` polls for room. As with any FIFO-fed sender, a host that
  stops supplying data mid-frame could stall it. No host delay sets the
  wire rate. There is no finish hook. The runner's 100,000-clock tail
  easily drains the pipeline and queued words. Even a maximum frame has
  at most 192 steps including stuffing, turns and parking.

## Decisions and manual feedback

**TASK.md, Example versus Framing.** H = 0x51 ends with a zero. The
example's written bits and F/R string restart the count at 0x80, which
would create four R steps inside the body. I followed the continuous count
in Framing and the normative receiver. The data portion is
`00[1]000[1]001`. This gives C = 0x22, 36 edges, no parking, and exactly
the example's printed list of pin states. I treated 30 µs as a minimum
as specified in Framing.

**ISA §§2.4 and 3, FIFOs, shift registers and JMP.** The hardest part was
fitting the arithmetic and byte fetch into 32 words. The details needed
for the solution are split between the sections. A short example of
`!osre` testing a threshold with autopull off would help. Engine 1 uses
threshold 8 to end its bit loop, then reads a ninth bit from the same OSR.
Engine 0 enables autopull instead. Both add paths shift out eight bits,
leaving the next frame's first OUT ready to fetch a fresh address.
I relied on the documented unconditional decrement of `jmp x--` even
when X is zero, with its target equal to the following instruction.

**Programming, Test bench.** The table gives 204 clocks per RTL access
and TASK.md estimates about 220. I tested both costs on the model. The
manual's ISA §1 loopback description was important because logical pin 15
has no output pad but still carries the marker internally.

## Waveform checks

`verify.py` is a local test only. It masks the recorded changes to A and B,
checks idle levels and single-wire changes, classifies steps from the
four-state cycle, and enforces exactly 50 clocks within a frame and at
least 1500 clocks of idle. It finds the first long reverse run, removes
its last four steps, checks parking, de-stuffs, reconstructs bytes, checks
length and rotating sum, and compares the decoded list with the inputs.

| Model run | Result |
| --- | --- |
| Mixed cases including every byte value, empty messages, maximum lengths, zero runs and the worked example | 42 messages, 5,050 edges, 414,508 clocks |
| Every address/length pair with seeded random data, shuffled | 256 messages, 23,256 edges, 1,665,118 clocks |
| Empty input | Zero protocol edges in 100,000 capture clocks |

The mixed and exhaustive-header runs both exercised all four parking
lengths and had a minimum idle interval of 1,620 clocks. The runner
reported host rule OK and PLAIN-PIO RULE OK. I also tested the mixed
suite with 220-clock accesses and 16 consecutive maximum-length all-ones
messages at both 204 and 220 clocks per access. Those passed the same
waveform checks. The slow tests add model clocks around reads and writes.
I did not run RTL or the hidden decoders.

To reproduce from the repository root, use the setup and end clocks
printed by the runner for each trace.

```sh
d=stranger/f04b
python3 -B "$d/verify.py" "$d/messages.json" --make mixed
python3 -B stranger/kit/pio_check.py stranger/kit/run_tx.py f04b "$d/messages.json" --trace "$d/trace.txt"
python3 -B "$d/verify.py" "$d/messages.json" --trace "$d/trace.txt" --begin 136 --end 414508
PYTHONPATH=sw python3 -B "$d/verify.py" "$d/messages.json" --slow 220
PYTHONPATH=sw python3 -B "$d/verify.py" "$d/fast.json" --make fast --slow 204
PYTHONPATH=sw python3 -B "$d/verify.py" "$d/fast.json" --slow 220
```

Use `--make headers` or `--make idle` to generate the other runner inputs.
