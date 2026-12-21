# SEESAW transmitter

**Claimed grade — pass** for all messages of 1 through 16 bytes.
Engine 0 runs `seesaw.pasm`, **53 instructions** in one page.
Engines 1 and 2 are unused.

## Host and FIFO

I treated the byte count as a message value. The host writes it once,
then packs successive raw bytes into the high and low halves of a FIFO
word. For odd lengths the last low half is zero and firmware discards it.
That costs `1 + ceil(n/2)` writes per message, at most 9. The host does
no check calculation, symbol selection, pulse generation or framing.

I would have used packet RAM and DMA to buffer a whole message ahead
of transmission. With both unavailable, I used the four-word TX FIFO
and `bench.send` with engine 0. The first two blocking pulls take place
at idle. After the first data word arrives, the engine gives the FIFO
1024 more clocks to fill. Every subsequent word within a message takes
at least `8 * (40 + 60) = 800` clocks to transmit, apart from a possible
final half word. A status read and a write take about 440 clocks together
over SPI. If polling finds the FIFO full, there are already four words
buffered. At a message boundary any wait for more data extends idle.

I omitted `finish` because the runner records 100,000 more clocks.
After the last write, at most one message is in progress and at most
two more complete messages fit in the FIFO (each needs at least two
words). Even counting all three at full length, each takes under 26,000
clocks including the priming loop, at most `68 * 325 + 40` clocks of
signalling and 2529 clocks of trailing idle.

## Firmware and timing

The firmware seeds the low ISR byte with the length. At each data byte,
`in isr, 8` duplicates the check byte into both halves. Shifting that
word left once puts the rotated check in the top half, because bit 7
of the lower copy enters bit 8. For each data bit, reversing ISR into X
puts the old top bit at the bottom. The one branch complements X, so
`in x, 1` appends the XOR bit. After eight shifts the new check occupies
the low byte. Once Y reaches zero the engine duplicates the check into
both halves and copies it to OSR for the same MSB-first transmit loop.
Further ISR changes during that byte have no effect on the wire.

At CLKDIV 0 each pulse is 32 + 8 clocks. The two flag bits count symbols
modulo four, so the pulse following each gap is respectively B, A, B,
A. The gap code spends 48 clocks plus 150 for a high first bit and 75
for a high second bit. All paths from there to the next rise cost 12
clocks, including paths that load a new byte or start the check. That
gives exactly 60, 135, 210 and 285 clocks. After the final A falls the
engine holds both pins low for `32 + 1 + 26 * 96 = 2529` clocks before
wrapping. I used the sender's 2500 minimum for E even though receivers
accept 1500.

## Waveform checks

Run from the repository root with

```
PYTHONPATH=sw python3 -B stranger/f14b/check.py
```

I first checked the worked example against the edge list in TASK.md.
The first trace was one clock short entering the check byte. After adding
one delay tick, all 13 rises matched, the check was 0xE8 and the last
fall was 2290 clocks after the first rise.

The script runs the supplied runner through the ablation checker. It
clips the trace at setup return, masks to A and B and includes the final
run through the reported end clock. It requires exact 40-clock pulses,
correct alternation, nominal gap lengths, complete frames, low initial
idle and at least 2500 clocks for each E. It reconstructs bytes from the
gaps, independently computes rotate/XOR and compares the decoded list
with the inputs in order.

Five 16-message batches passed both the waveform and host/ablation
checks. They cover every length, the worked example, all 256 byte
values, repeated 16-byte all-zero and all-ones messages, and back-to-back
single-byte messages. The largest run took 482,028 clocks. Two additional
model runs padded each host access to 220 clocks for mixed lengths and
300 clocks for sustained all-zero 16-byte messages. Both passed the same
waveform checks. These are host latency simulations. I did not run RTL.

## Manual feedback and decisions

- In ISA §2.4, I had to combine the low-bit source rule, left shift
  direction and count saturation rule to reason about `in isr, 8`
  when ISR was already full. I took the source from the pre-shift
  register and kept shifting after count saturation with autopush off.
  A worked self-shift example would make this easier to spot.
- In Programming, “Test bench” says 204 clocks per RTL access and
  describes `send` as reading status before each push. TASK.md says
  about 220 clocks and `sw/pemu/hostapi.py` caches an upper bound on
  FIFO occupancy between reads. I budgeted a read and a write at 220
  clocks each per word when space is available, then tested with extra
  margin. Neither the exact access latency nor the polling cadence
  sets any pulse or symbol duration.
