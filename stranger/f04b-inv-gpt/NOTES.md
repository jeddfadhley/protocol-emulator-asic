# TURNSTILE sender

**Claimed grade — pass** for all addresses 0–15 and lengths 0–15.

| Engine | Program | Assembled 16-bit instructions |
| --- | --- | ---: |
| 0 | `frame.pasm` | 64 |
| 1 | `step.pasm` | 28 |

I counted the words with `len(assemble_file(path))`. Both programs run at
origin 0 with CLKDIV 0. Engine 2 is unused.

## Host and firmware

Setup sets A and B high before enabling their drivers. For a message with
n data bytes, the host writes the packet RAM address, n+2 separate values
(address, list length, data bytes), and one DMA command. That is n+4 writes
against a limit of n+5. The length is the size of the supplied list. The
firmware packs it with the address to form H. The host reads one completion
token before reusing RAM. No finish hook is needed.

Engine 0 waits for the address, then spends 1,600 clocks in the gap loop.
The full message is already in RAM before DMA starts. With no competing RAM
traffic during a frame and hundreds of clocks between data pulls, the TX
FIFO can refill well ahead of every byte boundary.

The two CRC halves store the running check and the remaining data count.
CRC feedback is off. The first check value is H. For each data byte the
firmware shifts a copy of c right seven places, appends its low bit to c
shifted left once, then adds the new byte. Only the low eight bits of the
result matter. Bits above bit 7 can never feed back into them. OUT shifts
right, with an empty threshold of eight. Y counts down across byte
boundaries and stuffing runs before the end-of-byte test, including on
the last bit of C.

Engine 0 strobes STEP every 50 clocks within a frame. The offsets in
`frame.pasm` count from the preceding strobe. Each bit path, including a
stuffed F, reaches `advance` at tick 23 relative to its latest strobe.
The next bit starts at 46 and strobes four ticks later, or closing starts
at 27 and strobes at 50. Engine 1 tracks the phase in its PC and changes
the pins five clocks after each strobe. It publishes IDLE on the following
clock. After the fourth R, engine 0 checks IDLE at tick 26 and requests
another F only if needed. A full forward cycle visits idle exactly once,
so this needs at most three additional steps.

## Waveform checks

Run `python3 stranger/f04b/check.py` from the repository root. This local
test runs `stranger/kit/run_tx.py` with its default tail and reads the change
trace starting at the reported setup return clock. It checks the host rule,
idle levels, single-wire transitions, exact 50-clock spacing within frames
and at least 1,500 clocks of leading, intervening and trailing idle. It
infers direction from the changed wire and prior equality, takes the last
four R of the first qualifying run, checks parking, de-stuffs, rebuilds
bytes, verifies length and rotate-add check, and compares the ordered
messages with the input. It also checks the example wire by wire.

| Model run | Frames | Edges | Total clocks including tail |
| --- | ---: | ---: | ---: |
| Boundary values, example and repeated patterns | 16 | 1,732 | 212,875 |
| Maximum-length lists with ascending bytes | 16 | 2,474 | 250,078 |
| Empty capture | 0 | 0 | 100,119 |
| All address/length pairs, seeded random data | 256 | 23,256 | 1,681,084 |

All passed. The shortest leading gap was 1,625 clocks and the shortest
inter-frame spacing was 1,675. The runs exercised all four parking lengths,
closing runs of 4, 5 and 6 R, and 19 cases of stuffing after the last bit.
In a separate model check I extended each host read and write to 220 clocks
and monitored PIN_OE on every captured clock. Both enables stayed high and
the pattern run matched all 1,732 edges and their within-frame spacings.
I did not run the RTL or the hidden decoders.

## Manual and interpretation

- ISA §2.5, “Conditions, skip, wake and add”, was easy to misapply. I
  initially put a delay on a conditional jump. The cancelled jump still
  took the delay, producing 49- and 51-clock intervals at direction changes.
  A NOP at each forward destination now balances the extra reverse jump.
  The manual specifies this correctly.
- ISA §2.4, “FIFOs and shift registers”, and §3, “JMP conditions” and “MOV
  destinations”, were needed together. I used PULL_THRESH as an eight-bit
  counter with autopull disabled, since MOV OSR resets the count and
  `osre` compares it with the threshold. A short byte-loop example showing
  this combination would have helped. I found no missing instruction.
- TASK.md's example has an inconsistent direction group for 0x80. The
  header leaves one trailing zero. Counting across bytes gives
  `RR F RRR F RR F` for the data, whereas the step line says
  `RRR F RRR F R F`. I followed the normative stuffing rule, which agrees
  with the bracketed bits, changed wires and states in the example. The
  trace has 36 edges, C = 0x22, a six-R closing run and zero parking steps.
  I took the example's 30 µs start as the specified minimum gap.
