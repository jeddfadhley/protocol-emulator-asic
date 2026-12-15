# LFAST receive

**Claimed grade — pass.** Engine 0 runs `rx.pasm`, **50 instructions**
(assembled words 0–49). Engines 1 and 2 are unused. The only signal access
is input through pin 8, which maps to `ui_in[0]`.

## Reception and timing

With CLKDIV zero, a rising-edge WAIT completes at tick 0 of each frame.
The engine samples bit i at tick 5 + 10i, starting with sync bit 0. Both
WAIT and IN see the same two-clock input synchronizer delay. Comparing
the resulting sync word with 0xA84B takes place before tick 165, the
first header sample. I stored the constant in CRC with updates disabled.

After the first three header bits, the low six ISR bits are the verified
sync suffix 011 followed by the size code. MOV PC therefore selects
instruction 24 through 31. Setup checks the table address. Every path
takes five ticks from the selected jump to the common header routine.
Y now holds the actual byte count, including 64 for code 6 and 36 for
code 7. The engine copies Y to ISR and appends the channel and CTS at
ticks 195 through 235. The first payload bit is at 245.

Within a field, IN, the delayed counter jump and the delayed NOP take
1 + 4 + 5 ticks. Across a boundary, IN, the counter jump, PUSH,
the byte-count jump, SET and JMP take 1 + 4 + 1 + 1 + 2 + 1 ticks.
Each PUSH clears ISR. After the last byte the engine waits for low and
rearms on idle, well before the next start even at the minimum gap.

The last possible data bit is index 535. At its far boundary, accumulated
period error is at most 536 × 0.001 = 0.536 clocks. Opposite jitter on
the start and a later edge adds at most 0.1 clock. Sampling both edges
on the clock grid changes their separation by less than one more clock.
That puts the total below 1.636 clocks against a five-clock half bit.
This is why I chose fixed timing within each frame, including through
512 identical payload bits. Each new sync starts a fresh timing reference.

## Storage and host

Wide RX DMA writes one word per header and one per byte. The maximum
even ignoring the signal duration limit is 14 × 65 = 910 of 1,024 words.
DMA has the port to itself during capture and can drain each PUSH on
the next clock, with 80 clocks between successive pushes within a frame.
The stop and trailing idle cover the last transfer.

The host waits for playback, reads the DMA write position once and reads
that many RAM words from address zero. It splits the header into length,
channel and CTS and collects the specified number of already assembled
bytes. With B bytes and F frames this costs B + F + 1 reads and one
write, against W = B + 5F. There is no FIFO service deadline.

## Checks

Run `python3 -B stranger/lfast/verify.py` from the repository root.
The generator builds serial bits from TASK.md, shifts each transition
by the chosen jitter and takes the first clock on or after the resulting
edge. It writes the runner's signal and expected message files locally
and removes each pair on success.

- Eleven signals ran through `stranger/kit/run_receive.py` both normally
  and with `--slow 220`. Bit periods were 9.999, 9.9996, 10, 10.0007 and
  10.001 clocks. Tests included near-clock and fractional phases,
  independently randomized jitter up to ±1 ns, and both extremes of
  pulse widening and narrowing. Gaps were 16, 40 or randomly selected
  whole bit times in that interval.
- Cases included 10 and 14 frames, all single-byte frames, seven
  successive 64-byte frames, constant 00 and FF, AA and 55, repeated
  sync bytes and seeded random bytes. The largest capture used 495
  reads and one write against limits of 2,200 and 550.
- Sixteen additional normal-speed runs covered every combination of
  eight sizes, eight channels and both CTS values at the two period
  limits collectively.

All 38 runs returned the exact lists and passed the host rules. These
were model tests. I did not run RTL or the hidden judge.

## Manual and decisions

- In `docs/programming.md`, “Host side” gives register-write lists.
  I needed the async bench equivalents and found `setup`, `start`,
  `dma_wide` and `ram_read` in `sw/pemu/hostapi.py`. The distinction
  between `dma` and `dma_wide` matters here because the short form wraps
  at 128 words (ISA §3a).
- The timing detail I had to piece together was using ISR as a computed
  jump target after more than 16 input bits. ISA §2.4 specifies that
  ISR keeps shifting when its count saturates, and §3 specifies the
  six-bit PC selection. Together they permit this one-page table.
- I assumed valid frames as specified. The stop bit supplies a low level
  for rearming. There is no malformed-frame reporting or search for
  sync within a payload. I used the runner's `info["clocks"]` directly
  because its count already includes the 2,000-clock lead.
