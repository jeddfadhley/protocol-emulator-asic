# PLAID transmitter

**Claimed grade — pass.** Engine 0 runs `plaid.pasm`, **47 instructions**
as assembled (one page, origin 0). The other engines are unused.

## Division of work

The host writes the list length C and the C unmodified integers to the TX
FIFO in order. This uses C + 1 writes, from 2 to 9. I treated C as input
metadata because every 12-bit value is legal and the FIFO has no list
boundary. The host sends no slot count, bits, parity, timing or delimiters.
It reads one completion token before returning from each `send`.

I chose one frame per burst because TASK.md permits a gap after every frame.
The firmware collects all input before SYNC so a slow host can only extend
idle time. It stores C at packet RAM address 0. At addresses 1 through C it
stores each 12-bit value followed by its column XOR and three zeros.

With polynomial 0x8000, each single-bit OUT replaces CRC bit 15 with its
XOR with the outgoing bit. The preparation loop starts at zero, processes
the twelve bits and reverses CRC to append the result with `in y, 1`.
During transmission each row starts with zero CRC. The engine sends the
top bit of each channel word and writes the shifted word back in place.
It sends the complemented XOR for odd row parity, including on row 12.
The channel words supply the column parity bits on that last row.

## Timing decisions

I targeted the nominal sender timings, including the exact DAT offsets,
because the receiver windows alone would permit other waveforms. CLKDIV 4
gives five samples per tick. Side-set drives CLK. DAT goes high five ticks
before SYNC, which lasts 30 ticks. Measured from each fall, DAT updates
at tick 5, CLK rises at tick 10 and falls at tick 20. The next channel
and next row take different paths through the first three ticks but both
reach `channel` at tick 3. After the last fall DAT goes low at tick 5.
The gap loop alone holds CLK low for 1,040 samples before acknowledgment.

## Checks

Run `python3 -B stranger/f12b/check.py` from the repository root. It calls
`stranger/kit/run_tx.py` with the normal 100,000-clock tail and checks the
trace from setup return. It reads DAT at each CLK fall, checks exact high
and low lengths, infers C from each burst, tests all row and channel
parities, reconstructs the integers MSB first and compares the lists in
order. It also compares the complete DAT edge list with the transitions
required by the sampled pulse values and idle levels. The closest allowed
transition in that list is 25 samples from a fall, satisfying the hold rule.

The empty capture and three runs of 16 messages passed, including the
worked example, all channel counts, zeros, maxima, alternating and single
bits, seeded random values and 16 full-width messages. The runner reported
the host rule OK throughout. The shortest inter-frame gap was 1,310 clocks.
The longest run took 329,140 clocks including setup and tail.

I also tested 16 messages on ModelBench with 219 extra clocks before each
write and 217 before each read, for 220 clocks per access. The same decoder
passed in a run of 329,900 clocks. This approximates SPI latency. I did
not run RTL or the two hidden decoders.

## Manual feedback

- The hardest timing detail was combining ISA §2.1 (ticks) with §§8.2–8.3
  (MAC busy time in core clocks). A read and its immediately following
  result instruction are five clocks apart here. The two busy clocks fit
  because the host uses only the FIFO and status register while sending,
  and no DMA is active. A divided-clock example in §8.2 would help.
- ISA §2.4 and §3, “JMP conditions”, together explain the two loop bounds.
  The four discarded bits count toward OSR empty, leaving twelve single
  OUTs. The first `jmp x--, prepare` targets the very next instruction
  deliberately, to subtract one before the channel loop.
- The “Host side” section of programming.md shows register writes. I had
  to consult `sw/pemu/hostapi.py` for which bench calls poll for FIFO space
  and wait for a result. I chose `send` and `drain` so the four-word FIFO
  works with both the model and slower host accesses.
