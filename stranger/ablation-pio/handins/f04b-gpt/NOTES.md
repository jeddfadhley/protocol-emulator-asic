# TURNSTILE transmitter

**Claimed grade — pass** for all addresses 0–15 and lengths 0–15.

| Engine | Program | Words | Job |
| --- | --- | ---: | --- |
| 0 | `bytes.pasm` | 32 | Build H, stream the bytes, compute and append C |
| 1 | `frame.pasm` | 32 | Serialize, stuff, open, close and park |
| 2 | `steps.pasm` | 31 | Enforce the gap and step timing, drive A and B |
| | Total | 95 | |

Each program loads once at origin 0. The three would exceed a shared
32-word PIO memory.

## Host and wiring

The first FIFO word carries two separate values, the address in the low
byte and the list length in the high byte. Each data value gets its own
word. Engine 0 shifts the address left four bits and appends the length
to form H. The host waits for completion flag 2 and clears it. That costs
`len(data) + 2` writes per message against a limit of `len(data) + 5`.
Polling has no role in setting wire timing.

Loopback connects the engines. Pins 7–14 carry a byte and pin 15 marks
C. Flag 0 announces a byte. Engine 1 clears it by waiting, then reads
the bus on the following clock while engine 0 still holds it. Pins 4
and 3 encode an opening F, ordinary F or R with flag 1 as the request.
Engine 2 clears that flag and samples the command one clock later.
Engine 1 still drives it on that clock. Engine 2 writes A, B and the
parked indication on pins 0, 1 and 2 together. The extra links use
otherwise unjudged pins, including driven GPIOs 2–4 and 7.

## Fitting the check and timing

I would have used the unavailable add instruction (ISA 2.5) for C.
Instead, X holds the check in its low byte. Its initial value is H.
Appending X bits 6 through 0 and then bit 7 to ISR forms the rotate
in the low byte, regardless of older ISR bits. Y's remaining count
then moves into ISR to free Y for arithmetic.

For a byte b below 128, decrementing inverted X exactly b times and
inverting back adds b. For b at least 128, decrement X once and then
another 255 − b times. Both paths add b modulo 256. The sign branch
reads the byte's high bit from loopback. This takes at most 128 trips
through a two-instruction loop. With input available the next byte
is ready in under 280 clocks, inside the minimum 400 clocks per byte.
The opening delay lets the host fill the FIFO ahead of transmission.

Engine 1 uses the OSR threshold of eight only for the byte boundary.
It shifts out the ninth bit separately to detect C. Y counts down
from two across byte boundaries. Its third zero forces F before the
boundary test, even on the last bit of C.

All engines tick every clock. Engine 2 spends 32 + 15 + 1 + 1 + 1
clocks per step outside the parked state. At (1,1) it spends
32 + 14 + 1 + 1 + 1 + 1, including the jump selected by `out pc, 2`.
Only an opening command from (1,1) inserts the extra 24 × 64 clock
delay loop. The other three opening steps start away from (1,1).
After closing, engine 1 waits for the parked indication to update
before deciding on each further F. It reports done only once parked.
The runner's idle tail covers the final gap.

## Decisions and manual feedback

- TASK.md “Example” conflicts with “Stuffing” and the normative receiver.
  H = 0x51 ends in zero. For 0x80 the example shows `RRRFRRRFRF`,
  creating four consecutive R steps across the boundary. I followed
  the continuous count and sent `RRFRRRFRRF`. The frame still has 36
  edges, C = 0x22, six final R steps and no parking steps.
- ISA 2.4 and section 3 “JMP conditions” and “MOV destinations and ops”
  need to be read together. I used `mov osr, pins` to reset the count,
  `jmp !osre` to test the threshold with autopull off, and one further
  OUT to get the tag. An example of using a threshold below 16 without
  autopull would have helped. The distinction between reaching the
  threshold and actually shifting out all 16 bits mattered here.
- “Test bench” in programming.md lists `start(mask)` and describes
  starting together. I used the loopback argument in `sw/pemu/hostapi.py`.
  The sequence in `sw/pemu/host.py` enables engine 2 with a separate
  write. Flags make startup independent of that offset. The same manual
  section says 204 clocks per RTL access, while TASK.md estimates 220.
  I tested both and allowed additional margin.

## Waveform checks

From the repository root run

```sh
python3 -B stranger/f04b/check.py
(cd sw && python3 -B - < ../stranger/f04b/slow.py)
```

`check.py` runs `pio_check.py` with `run_tx.py --trace` and the default
100,000-clock tail. It masks the trace to A and B from setup return,
rejects two-wire changes, recovers direction from the previous levels,
and checks idle levels, gaps of at least 1,500 clocks and exactly 50
clocks between steps. It finds the first long R run, strips its last
four steps, validates parking, removes stuffed bits, rebuilds bytes
LSB first, checks length and recomputes C. It compares the decoded
message list with the input.

All seven captures passed the host and plain-PIO rules and the waveform
checks. They included an idle-only run and 81 messages covering every
address, length, byte value and parking count, empty and maximum-length
payloads, and the example. The smallest measured gap was 1,588 clocks.

`slow.py` adds model clocks around register accesses, sampling reads
early and applying writes late. Eight maximum-length messages passed
at each of 204, 220 and 240 clocks per access, including repeated
0x7F and 0x80. These are model tests. I did not run RTL or the hidden
decoders.
