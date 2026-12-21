# ORDINAL-4 transmitter

**Claimed grade — pass.** All tag values and data lengths 0 through 15.
Firmware computes the check, maps the nibbles, generates SOF and EOF, and
times the edges. The host only supplies lengths and packed message bytes
and copies a firmware result between FIFOs.

| Engine | Program | Instruction words | Clocks per tick |
| --- | --- | ---: | ---: |
| 0 | check.pasm | 32 | 1 |
| 1 | ordinal.pasm | 32 | 4 |
| 2 | wires.pasm | 32 | 4 |
| Total | | 96 | |

All three start at word 0. These distinct programs would exceed a single
shared 32-word block. I would have used the unavailable MAC for the weighted
sum and packet RAM for a table of pin patterns. Instead I used decrement
loops and a computed jump with side-set.

## Host and check

Let n be the number of input bytes including the tag. Engine 0 gets the
data length n-1 and then the bytes in reverse order, two per word, low
byte first. It starts with weight n and counts down. Engine 1 gets the
length n, the payload in forward order and the byte returned by engine 0,
two per word, high byte first. A lone final byte has unused zero padding.
There are 1 + ceil(n/2) + ceil((n+2)/2) writes, either n+2 or n+3.
I treated copying the check byte unchanged as FIFO transport under
PLAINPIO.md, "The host". No check arithmetic or conversion to symbols
happens in Python.

Engine 0 keeps the complement of the accumulating sum in Y. It starts at
~7 and decrements i times for each unit in byte i. Even 7 + 255*136 =
34687 fits. During this phase, pins 0 through 11 are high. Storing the
complement of i-1 on pins 12 through 15 makes an inverted read with
IN_BASE 12 return exactly i-1. This frees X for the two nested loops.
The last phase inverts Y and counts it down, decrementing X modulo 251
from 250. The result is 250-X. Engine 0 forms that difference by subtracting
X+1 from 251, then pushes one word.

## Lookup and wire timing

Loopback connects the programs. Only Q0 through Q3 carry the protocol.
I used the unjudged outputs as scratch and as a bus, so some of those
pins also switch. Pin 15 is internal. Setup sets data high before enabling
the GPIO drivers. Engine 2 is enabled in a flag wait, then CTRL restarts
all engines together to align the two divided clocks.

Engine 1 shifts the input length left and appends a one. This counts the
2n+1 nibbles after the first, including the two for the check. For each
nibble, OUT PC selects one of eight entries using its high three bits.
The two permutations in an entry share their first two wires. Their
first mask is a side-set value. Just five different unordered pairs occur,
so the eight entries share five routines for the remaining masks. Each
routine presents the second mask and the even third mask simultaneously,
then the low three bits of the odd third mask. For odd values the largest
remaining wire toggles third, so wire 3 has always toggled by then.
Engine 2 supplies that high bit with an ISR prefilled with ones.

Engine 2 sends SOF on flag 2 and raises flag 1 for each subsequent group.
Relative to that request, it tests pin 7 at tick 4 for EOF, samples the
first mask at 6, the second and even third at 8 and 9, the odd third at
11 and the low bit on pin 7 at 14. Both choices take the same time.
With IN_BASE 4, the low six bits of bit-reversed PINS come from Q3, Q2,
Q1, Q0, pin 15 and pin 14, in that order from the LSB. Engine 0 sets the
last two to 1 and 0 before pushing the check. Hence MOV PC goes to 16
for rising edges and 31 for falling edges. Falling groups invert the masks.

The first rising edge (including EOF) occurs 17 ticks after the request,
the first falling edge 18 ticks after it. The preceding fourth edge is
8 or 7 ticks before the request respectively. This gives 25 ticks between
groups and 10 ticks between edges inside a group, exactly 100 and 40
clocks. The tag is in the initial length word. After that, a word lasts
four groups (880 clocks), leaving time for STATUS and FIFO accesses over SPI.
The last send can return while the engines are running. Even a full frame
takes under 8,000 clocks once started, well inside the 100,000-clock tail.

Engine 2 raises flag 3 eleven ticks before the first EOF edge. Engine 0
then waits another 32*32 clocks before reusing the pins. The check for
the next message can take much longer. I used TASK.md "Timing tolerance"
and the error list to resolve the silence wording in "Framing". The only
hard inter-message bound is the 400-clock minimum. The sender can exceed
the nominal 15–50 microseconds, especially on large weighted sums.

## Manual feedback and decisions

- In isa.md §1 "Loopback mode" and §3 "Sources" the individual rules are
  clear. Combining input rotation, bit reversal and the six-bit computed
  jump took care. I used pin 15 because loopback explicitly includes it
  even though it has no output pad. I kept bit 5 of the jump address zero.
- In programming.md "Test bench", the start table describes a simultaneous
  start. The implementation in sw/pemu/host.py uses a subsequent CTRL2
  enable for engine 2. I used the common restart sequence above to avoid
  a phase dependency on the time between host writes.
- In programming.md "Assembler / Syntax", the restart-at-zero rule matters
  when a dispatch table occupies word 0. The initial dummy lookup disturbed
  the first check in development. I gave engine 1 48 setup clocks to reach
  its idle pull before engine 0 can receive a length.
- "Test bench" gives 204 clocks per SPI access while TASK.md says about 220.
  I tested both with extra model clocks. I did not run RTL here.

## Verification

From the repository root, with PYTHONPATH=sw, run
`python3 stranger/f10b/verify.py` with the options below. Without
`--slow` this writes test.json and test.txt alongside the verifier, using
pio_check.py with run_tx.py and its default tail. The normal runs reported
both host rule OK and PLAIN-PIO RULE OK. The slow runs use ModelBench
with padded reads and writes.

| Options | Messages | Q edges | Total clocks |
| --- | ---: | ---: | ---: |
| default | 23 | 1,872 | 1,028,599 |
| --empty | 0 | 0 | 100,186 |
| --all-bytes | 16 | 2,304 | 1,506,055 |
| --slow 204 | 23 | 1,872 | 1,074,964 |
| --slow 220 --stress | 16 | 2,304 | 1,730,908 |

The default includes both examples, every data length, all-zero and all-255
payloads, residues 0 and 250, every nibble in each position and seeded
random data. The all-byte run sends 0 through 255 across 16 full frames.
The stress run repeats four maximum-length cases.

The verifier reconstructs the low four bits starting at setup return,
checks idle at both ends and the 400-clock tail, takes single-bit XOR
changes and splits at gaps of at least 400. It checks exact nominal edge
intervals, group size and count, looks up toggled wire tuples in
itertools.permutations(range(4)), validates both delimiters and all data
ranks, recomputes the weighted sum independently, and compares all decoded
messages in order. All passed. The default trace had inter-message gaps
of 1,424 to 156,888 clocks. The worked example gave 05 C8 A1.
