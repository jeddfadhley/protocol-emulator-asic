# WEAVE-8 receiver

**Claimed grade — pass with host help.** I targeted all payloads of
1–16 bytes, including a corrected header and a correctable error in
every data codeword.

| Engine | Program | Instruction words | Jobs |
| --- | --- | ---: | --- |
| 0 | `capture.pasm` | 32 | Sample both edges, time CLK low, frame, count and check length |
| 1 | `decode.pasm` | 32 | Normalize parity, correct and assemble bytes |
| 2 | `check.pasm` | 32 | Time CLK high, then classify syndromes |
| Total | | 96 | Does not fit a shared 32-word block |

## Division of work

The host buffers tagged FIFO octets up to each firmware end record. It
sends the header with a zero codeword through the byte decoder and
passes the count record and corrected length field back to engine 0 for
comparison. **The host does the de-interleaving.** It computes the row
width 2N from the corrected header, takes every 2N-th bit starting at
each column and packs adjacent encoded columns into one TX word, high
column first. Engine 1 returns one assembled byte per word. The host
also tracks the read allowance, strips FIFO tags, checks error flags
and groups the returned bytes by frame.

I could not fit the transpose too. At N=16, buffering the first seven
rows verbatim takes 224 bits, against 192 bits across all X, Y, ISR and
OSR registers even before counters. The engines cannot read their own
RX FIFOs back. I would have used packet RAM and DMA for staging and
more instruction pages for a transpose loop. Instead I used host
storage and a second pass through the same loaded programs. This is a
limit of the design I found, not an impossibility proof.

## Firmware

* In place of edge waits and timeouts, engine 0 waits for high, then
  low, then polls for high relative to that falling edge. It checks
  low at +37, looks for high every two clocks from +38 through +62,
  and tests for illegal activity at +64, +96, +128 and +149 before
  closing the frame. Engine 2 independently requires high at +37
  and low at +62 from each rising edge. The two synchronizers have
  equal latency. Relative to the synchronized edge, DAT is sampled
  at +1 on falling, +1 or +2 on rising within the frame and at most
  +6 on the first rise after a minimum gap. The permitted DAT change
  at distance 11 is outside those sampling windows.
* Engine 0 seeds the ISR with 1 at count zero. Autopush emits
  0x100–0x1ff every eight edges. The end record is X = 11 − E/2
  modulo 65536. Thus its complement must equal 8(N−1). Restart
  preserves X, now 11 at the next wait, selecting the comparison
  loop. Engine 2 uses Y to switch from pulse timing to decoding.
* Only after acquisition, loopback connects the two decoding engines
  through logical pin 15, which has no output pad. Flags 0 and 1
  strobe the data and parity bits. Flag 2 acknowledges a decision.
  In engine 2, `mov pc, ~pins` uses the bus bit and five released
  GPIOs that read high in loopback, so the only targets are 0 and 1.
  Flags 3 and 4 latch code and timing/length errors respectively.
* Let t be the XOR of the four received data bits n. The expected
  parity nibble is reverse(n) XOR four copies of t. Engine 1
  conditionally complements the received parity to get r. Engine 2
  compares r serially to reverse(n), counting mismatches. This gives
  the syndrome weight without an XOR instruction. At weights 0 and 1
  keep n. At weight 3 the one matching position identifies the data
  bit to flip, so reverse(~r) gives the corrected nibble. Weights 2
  and 4 set the error flag. Autopush after two four-bit appends gives
  the byte, with a nonzero tag even for zero.

## Checks

From the repository root, for example, I used

```sh
python3 stranger/f13b/sender.py min --damage cycle
python3 stranger/kit/pio_check.py stranger/kit/run_receive.py f13b stranger/f13b/test.txt stranger/f13b/test.json --slow 220
PYTHONPATH=sw python3 stranger/f13b/check_words.py
```

I generated signals directly from the parity equations and row order in
TASK.md. I checked the nominal [92] example, lengths 1 through 16 in
one run, repeated single-byte frames and repeated 16-byte frames.
The model runs included factors 0.97, 1.03 and random interior rates,
independent integer jitter up to two samples and nominal gaps drawn
from 300–1100. I also tested constant 38 and 62 sample spacings with
150-sample gaps, DAT changes as close as 11 samples and a 150-sample
tail. I used clean words, random zero or one flips per word, and
cycling one flip through all eight positions including header words.

Both ordinary and slow-host runs returned the expected lists with
host rules OK and PLAIN-PIO RULE OK. The 16-length minimum-spacing
run with cycling errors and --slow 220 took 497/864 reads and 190/216
writes. The maximum-spacing run with random errors took 570/864 reads
and 190/216 writes on the fast model host. I did not run RTL.

The separate model test checked all 256 received patterns in each
nibble position against the explicit syndrome table. Negative signal
tests returned [] for two flipped bits in a codeword, 16 extra edges,
a truncated frame and 37- or 63-sample high or low intervals. For those
tests I checked the returned list directly since the runner expects
valid messages.

## Decisions and limits

* TASK.md defines a list result for valid captures and no error result.
  I return [] on a detected problem. I assumed valid sender captures
  for judging. This is not a complete invalid-waveform detector. In
  particular there is no continuous DAT setup/hold monitor, no exact
  capture-boundary idle or tail check and no guarantee of detecting
  arbitrary short glitches. The runner holds the first and last samples
  beyond the capture. I rely on the given message count to stop.
* Gaps have no stated maximum. The FIFO has four slots. I poll every
  240 clocks after data and 750 after an empty read, including the
  access time. This allows for SPI snapshot-to-pop delay. For B payload
  bytes in k frames, nonempty capture reads cost 2B+2k, decoding and
  flag reads B+2k+2, and writes B+3k+6. I limit empty polls to the
  remaining B+12k+62, crediting extra bytes as they arrive. Extremely
  long idle periods can therefore cause an early [].
* In isa.md sections 2.4 and 3, I had to combine the count rules for
  MOV, OUT and !OSRE. Discarding the first eight bits does not start
  a new four-bit count. My first version stalled on the second nibble.
  Reloading OSR via X fixed it. The count reset on MOV ISR also makes
  the marker technique possible.
* In programming.md, “Test bench”, starting several engines together
  sounded like a single simultaneous enable. The CTRL/CTRL2 description
  in isa.md section 4 and the host API showed how engine 2 is enabled
  separately on first start. I rely on idle setup time, waits and
  flags, not simultaneous first ticks. Section 4 also explains why
  an empty pop is safe even when a word arrives during an SPI read.
