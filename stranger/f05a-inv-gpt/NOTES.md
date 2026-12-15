# GAPQUAD-251 transmitter

**Claimed grade — pass.** One program, `gapquad.pasm`, assembles to **46
instructions** on engine 0. The other engines are unused.

## Host and frame boundaries

Setup selects pin 0 for SET, writes the idle value before enabling the
driver (ISA §1), then starts the engine. For a message of n bytes the host
writes RAM_ADDR once, copies the n unchanged byte values to RAM_DATA and
starts a single n-word TX DMA transfer. That costs n + 2 writes against
the n + 4 limit. The host waits for one RX acknowledgement before it
reuses RAM. There is no finish routine.

One DMA transfer represents one message. The firmware blocks on its first
word, then waits 25 × 32 clocks high before starting. This gives the first
run and every inter-frame gap at least 800 clocks regardless of host speed.
The acknowledgement is pushed after the final rising edge. The line stays
high until another frame starts, including throughout the runner's tail.

## Timing and check

CLKDIV is zero. The low start lasts 24 + 3 + 128 + 1 + 4 = 160 clocks.
OUT discards the top eight bits of each 16-bit word, then takes four
two-bit groups from the most significant end. The OSR count reaches 16
exactly after the fourth group.

ISR holds the one-based data dibit position. With Y initially d, the
high loop runs d + 1 times, adding ISR to X once each time. Rewriting
the same high level creates no edge. Each iteration takes 1 + 7 + 32
clocks. The check loop uses 8 + 32 clocks per iteration and leaves X alone.

At each data falling edge, X is at most 250 + 4 × 64 = 506. The firmware
builds 0xff05 (−251) in the inactive CRC register at startup. Each trial
subtraction saves X in Y, adds that constant, then restores Y's value to
X if the result is negative. The signed test is safe at these bounds.
Two trials leave X in 0..250, even for 502..506. SKIP consumes the same
time either way. Thus X after the last data dibit is the required residue.

Each data low lasts 22 + 8 + 10 clocks. The last ten include the OSR
test and preparation for the next rising edge.

| Next dibit | Clocks after the two reductions |
| --- | --- |
| Same byte | 1 + 5 + 4 |
| Next byte | 1 + 2 + 3 + 4 |
| First check dibit | 1 + 2 + 1 + 5 + 1 |

Each check low lasts 32 + 7 + 1 clocks. A NOP replaces the next OUT on
the last one. Even with 68 longest symbols the active frame is at most
160 + 68 × 200 = 13,760 clocks.

## Waveform checks

Run `python3 stranger/f05a/check.py` from the repository root. It invokes
`stranger/kit/run_tx.py` with its default tail, clips the trace at setup
return, and measures maximal runs of bit 0 through the reported end clock.
It requires exact nominal starts, highs and closing lows, and at least 800
clocks for every idle. It groups the recovered dibits into bytes, recomputes
the weighted sum directly from the data dibits, verifies the check, and
compares the entire ordered message list with the input.

All 542 frames passed and the runner reported the host rule satisfied.
The shortest idle was 808 clocks. The tests cover the three examples,
all lengths, long uniform and mixed patterns, every single-byte value,
and a four-byte sweep producing all 251 check values. Two 16-byte cases
reach 502 and 506 before the last reduction. I also compared the first
example's edge offsets by hand with TASK.md, including the final rise
at 1160.

In a separate model test I padded each host read and write to 220 clocks
and checked pin 0 output enable on every captured sample. Sixteen frames
of sixteen 0xff bytes decoded correctly in 412,620 clocks including setup
and tail. This approximates host latency. I did not run RTL or the hidden
decoders.

## Manual feedback and decisions

- The hardest part was deciding when an empty FIFO reliably means end of
  message. Programming Chronium, “Tips” (bursts), describes feeding the
  FIFO but gives no end-of-transfer indication for firmware. I used
  `txdata` (ISA §2.5) only at byte boundaries. Under §3a the sole DMA
  channel in use can refill a free slot in a few clocks. There is no RAM
  contention during transmission, since the host only polls STATUS and
  reads the acknowledgement. A byte takes at least 320 clocks. A further
  word is therefore already visible if one remains, and the host cannot
  have queued the next message.
- In “Assembler” and “Host side” of Programming Chronium I missed an
  example of sending a low-aligned byte MSB first. I used ISA §2.4 and
  §3 (“JMP conditions”) to count the discarded bits toward the threshold
  of 16. The worked UART example shifts in the other direction.
- TASK.md requires 400 clocks for receiver recognition of the initial
  high and 800 for sender gaps. I chose the full sender gap even for the
  initial high so the same firmware path handles every frame.
