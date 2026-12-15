# SEESAW transmitter

**Claimed grade — pass** for all 1–16 byte messages. Engine 0 runs
`seesaw.pasm`, **40 instructions** (40 assembled words). Engines 1 and 2
are unused.

## Host and firmware

I treated the list length as a message value. The host places the length
and the unmodified bytes in packet RAM, each in its own 16-bit word.
Including RAM_ADDR and the short DMA command, this takes n + 3 writes
against a limit of n + 4. The host waits for one RX completion word before
reusing RAM. It computes no symbols, checks or delays.

I chose DMA so a slow SPI link cannot stretch a pulse. The complete message
is in RAM before DMA starts. Only DMA 0 uses that RAM during transmission.
The length is pulled first, then there are six engine ticks before even the
first A pulse, so the first byte is already available. Subsequent data pulls
are at least 400 clocks apart. The engine uses Y to count down n + 1 bytes,
including the check, and emits one final A when the count is exhausted.

With CRC_OUT and polynomial 0x0100, the state stays in the high byte.
Each one-bit OUT rotates that byte left once and XORs the outgoing bit
into its low bit. The engine starts with n shifted left by eight. For each
data word it discards seven padding bits in one OUT, then feeds the last
padding zero with a one-bit OUT. This rotates the check once. The eight
MSB-first data bits cause eight further rotations (a full turn) and XOR
in the byte. The engine copies the final check to OSR before transmitting
it, so later CRC steps cannot change the transmitted value.

## Timing

CLKDIV 4 gives five clocks per tick. Each pulse lasts eight ticks. The
data, check and final A paths all reach the falling edge after eight
ticks. Each gap costs 12 ticks plus 30 for a set high bit and 15 for a
set low bit, giving 60, 135, 210 or 285 clocks. The midpoint NOP balances
the byte-boundary jump. I used the sender's 2500-clock minimum for E
because the 1500-clock threshold is for recognition. The firmware waits
20 iterations of 25 ticks after driving low, then acknowledges completion.
Further host latency only extends idle.

## Waveform checks

I ran `python3 stranger/f14b/check.py` from the repository root. It calls
`stranger/kit/run_tx.py` with the default tail and clock limit. It clips
the trace to the judged interval, masks the low two pins and measures
runs between transitions. It checks initial idle, alternating A/B pulses
of exactly 40 clocks, exact nominal symbol gaps, E of at least 2500
clocks, frame size and alignment, and a separate rotate/XOR calculation
on the decoded bytes. It compares the entire decoded list to the inputs.

All three 16-message runs passed decoding and the host rule.

| Test | Total clocks including tail |
| --- | ---: |
| Every length, including the worked example | 268,722 |
| All 256 byte values in shuffled order | 373,092 |
| Repeated patterns at lengths 1 and 16 | 256,047 |

I also compared the example trace by hand. Relative to the first A, the
rises were 0, 100, 275, 375, 625, 950, 1050, 1225, 1325, 1650, 1900,
2150 and 2250. The last fall was at 2290. The check was 0xE8.

In a separate model run I padded each host read and write to 220 clocks.
Eight messages including 16-byte all-zero and all-one payloads decoded
correctly in 239,480 clocks including the tail. I checked that both output
enables were set and the pins low after setup and after each send. This
exercises slow host access on the model. I did not run RTL.

## Manual feedback

- ISA §2.3, “CRC unit”, gives the recurrence. The hard part was seeing
  that polynomial 0x0100 implements the rotate/XOR check. I understood
  “every completed OUT dst, 1” to exclude wider OUTs and include NULL.
  The distinction matters for skipping padding. I confirmed it in
  `sw/pemu/model.py` and with the waveform checks. An explicit sentence
  covering both cases would help.
- ISA §2.4 and §3, “MOV destinations and ops” and “JMP conditions”,
  together explain the byte loop. I used `mov osr, osr` to preserve the
  aligned data while resetting the bit count. With autopull off,
  PULL_THRESH still controls `jmp !osre`. A short example in §2.4 would
  make that use easier to find.
- The programming guide's “Host side” shows register writes. I used
  `sw/pemu/hostapi.py` for the async RAM, DMA and drain calls. A worked
  example there of sending a packet and waiting for firmware completion
  would clarify when the host can reuse the buffer.
