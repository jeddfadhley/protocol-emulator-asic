# NINEPAIR sender

**Claimed grade — pass** for every payload length from 1 through 120 bits.

`ninepair.pasm` is the only program. It assembles to **90 instruction words**
on engine 0, including both words of `ljmp`. Words 0–1 initialize DATA low
and enable its driver. The main loop wraps from 63 to 2. The pair table and
run generation occupy words 64–89.

## Host boundary

I treated the string length as part of the message value because the packed
words alone cannot distinguish strings ending in different numbers of zeros.
The host writes the length and the original bits packed MSB first into 16-bit
words. The firmware reads exactly n bits. It never takes protocol padding
from unused space in the final word.

Including RAM_ADDR and DMA0, this costs `3 + ceil(n/16)` writes per message
(4–11). The host starts DMA only after writing the entire message. It waits
for one RX acknowledgement before reusing RAM. There is no host computation
of groups, checks, run lengths or gaps. No finish hook is needed.

## Firmware and timing

- X starts at n−1 and decreases once per group position. When X is negative,
  the firmware skips the OUT and shifts a zero into the group. At the end,
  X = n−1−3g = −1−p, so its bitwise complement gives p.
- The two CRC halves store A and B with automatic CRC updates off. The
  firmware adds each group to A, then adds A to B, and does the same for p.
  Taking the low three bits at the end is equivalent to reducing after each
  addition because 8 divides 65536.
- At CLKDIV 0 each tick is one sample. Pair index 8 emits the marker. Each
  table entry selects a high run of 50 + 25a ticks and a low path taking
  20 + 25b ticks to reach `resume`. All four paths from there to the next
  rising edge take exactly 30 ticks, including cancelled instructions.
  Closing stays high for 25 + 25(p+1) ticks. A 32 × 32 tick idle loop runs
  before acknowledgement.
- The first payload pull has the entire marker to wait for DMA. Thereafter
  16 payload bits span at least five pairs. DMA has ample time to refill
  the FIFO since no other RAM user runs during transmission.

## Waveform checks

Run `python3 stranger/f09a/verify.py` from the repository root. This offline
checker runs `stranger/kit/run_tx.py` with the default tail and clock limit,
uses the reported setup clock, and splits trace bit 0 at low gaps of at
least 500 samples. It requires initial and final idle, sender gaps of at
least 1000, and exact nominal run lengths. It checks framing, marker,
padding and both checks, then compares every decoded string in order.
For B it uses a weighted sum of the groups and p. It also compares all
11 runs of `1011` directly with the example.

All 291 frames passed, including the host rule. The suite covered the example,
all strings of lengths 1–6, a seeded string at each length 1–120, constant
and alternating patterns at 16-bit boundaries, and 16 full-length messages
covering every repeated group. The shortest gap was 1053 clocks. The
16-message maximum-length batch took 217496 clocks including the tail.

I also ran 16 mixed messages on ModelBench with idle clocks added to make
each host access take 220 clocks. All decoded correctly, with a minimum gap
of 2305 clocks. This tested host latency only. I did not run RTL or the
judges' decoders.

## Manual feedback and decisions

- The hardest part was fitting the grouping and check work into the shortest
  low run. ISA §2.5 explains why skipping an OUT costs the same as executing
  it. I used that to keep even the last partial group on schedule.
- ISA §3, “JMP conditions”, says X decrements either way. I inferred that
  decrementing zero wraps to 0xffff from the 16-bit register width. An
  explicit zero case there would help. Partial groups in the traces tested
  that assumption.
- ISA §2.3 introduces the second CRC half under “Widths up to 32”. I took
  the swap instruction to work with CRC32 disabled because the swap has no
  mode qualification and H holds during 16-bit steps. The check pairs
  verified that reading. An example using both halves as scratch registers
  would make this use easier to discover.
- The programming guide's “Host side” shows register writes. I used
  `sw/pemu/hostapi.py` for the async equivalents and ISA §3a for DMA
  ordering. The acknowledgement avoids depending on the host access rate.
