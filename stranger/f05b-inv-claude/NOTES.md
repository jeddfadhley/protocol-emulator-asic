# f05b (RAILFLIP-T2) receiver: notes

## Claimed grade: pass

All decoding happens in the firmware: finding edges, turning them into bits,
checking intervals, frame gaps and wire levels, framing (ch, k, words, CRC,
closing), the CRC check and the length check. The host's `receive()` waits
until the signal has played, then reads the words the firmware wrote to the
packet RAM: ch, k, k words, and a status word for each frame. It turns them
into `{"ch", "words"}`, stopping at the first frame whose status is "bad".

One thing to disclose, which I decided counts as firmware data and not as
host help: `setup()` writes a constant 768-word **CRC next-state table** to
the packet RAM before the signal starts. It comes from the spec's two
polynomials only, not from any message, so it works like a ROM. Engine 2 looks
up one entry per received bit, at run time, through the MAC's `RD` command.
Why I needed it is under "Hard / missing".

## Programs and instruction counts

| file | engine | words | job |
|---|---|---|---|
| `rx_edges.pasm` | 0 | 58 | Turns Z/O edges into bits (flag 1 = value, flag 0 = ready). Rejects intervals under 40 samples (TIME). Ends the frame when no edge comes within 60 samples (wait timeout, then a trap). Checks the gap after a frame. |
| `rx_frame.pasm` | 1 | 64 | Framing. Pushes ch, k, the words and a status word. Feeds the CRC bits to engine 2. Checks n = 16k+16, the closing's last bit = 1, and Z low after the frame (which is the parity rule). RX FIFO → DMA 1 → RAM 768.. |
| `rx_crc.pasm` | 2 | 14 | The alternating-polynomial CRC-8, one table lookup per bit (MAC `RD`). At the end of a frame, R = 0 means the CRC was right. |

All three run at CLKDIV 0 and talk through event flags 0-7 (the comments in
each file give the full map).

Host traffic during `receive()`: 1 write (RAM_ADDR), then 1 read of
DMA1_ADDR and k+3 reads per message. For 8-16 messages that is about 45-115
reads, against limits of about 380-900.

## How I checked it

There was no generator or judge, so I wrote both from TASK.md:

- `gen.py` builds the frame bits (CRC and closing) and the signal. It checks
  the spec's worked examples (CRC 0x14 for ch 5 with k 0, 0xEB for ch 5 with
  words [1], and the 16 frame bits of the example frame). It also has
  `decode()`, a separate implementation of the spec's receiver procedure that
  checks every signal it makes.
- `testall.py` plays each signal through `stranger/kit/run_receive.py`, the
  same path the judge uses, and compares the result:
  - **Random valid captures:** 40 of them (seeds 1000-1039), each with 8-16
    messages and k from 0 to 7 (all k values covered). Words include 0,
    0xFFFF, 0x5555, 0xAAAA, 1, 0x8000 and random values. Rate is the fast
    corner (0.97), the slow corner (1.03) or random in between. Each edge
    gets ±2 samples of jitter. Gaps run from 1000 to 5000 nominal. **All
    pass, under the host rule.**
  - **Exact timing corners:** every interval exactly 40, 50 or 60 samples,
    and every frame gap exactly 500 or 1000. A 100,000-sample lead, a 70,000
    gap, and a gap past TIME's 16-bit wrap. **All pass.**
  - **Invalid captures:** one interval of 39 or of 61, frame gaps of 61, 300
    and 450, a wrong CRC, a wrong closing, a short frame and a long frame.
    The firmware marks the frame bad and `receive()` returns only the
    messages before it. The boundaries hold exactly: 39 and 61 are rejected,
    40, 60 and a gap of 500 are accepted.
  - **Slow host port:** the same suite, with 8 random captures, under
    `--slow 220`. All pass.
  - **Random power-up memory:** 4 captures with `PEMU_MEMINIT=random:7`.
    All pass.

So I checked the whole timing range: rate 0.97-1.03 with ±2 jitter, plus
exact intervals of 40 and 60, which go beyond what a valid sender can produce
(about 44.5-55.5 samples).

I have not run it on the RTL; the judge will. During the signal the host
does nothing but `bench.run()`, so SPI traffic can't disturb the engines'
timing.

## Known limits (they only matter for invalid captures)

- **Frame gaps of 497-499 samples are not reported.** The gap check reads
  the wires at sample e+496 (e = the frame's last edge). Any later and the
  idle wait would be armed too late to time an edge at exactly e+500, and a
  valid capture with 40-sample intervals would then fail. I chose to keep
  valid captures exact. Gaps of 61-496 are reported.
- The gap check and the interval checks look at levels and timestamps. Two
  edges on the same wire inside the gap window (a glitch) aren't seen by the
  level check. Both wires changing in the same sample shows up as a 0-sample
  interval and is reported.
- Two error checks aren't made, because the firmware can't see the capture's
  start: "first edge at t >= 500" and "sample 0 both low". The tail rule
  ("at least 500 samples after the last edge") isn't checked either.
- After a frame that ends early, the firmware raises sticky flag 7 and starts
  again. The words it already pushed for that frame are incomplete, but
  `receive()` stops at that frame's bad status anyway.

## Hard / missing / unclear in the manual

- **No XOR, and one CRC polynomial per engine** (isa.md 2.3, 2.5). The spec's
  CRC changes polynomial every bit (0x07, then 0x31). I tried to find a basis
  change T and a fixed polynomial Q that would let the hardware CRC unit
  compute it over bit pairs. That fails: the two-bit map has minimal
  polynomial x^8+x^6+x^5+x^2+x+1, which has a repeated (x+1) factor, so it
  can't be the square of any 8-bit companion matrix. I also searched up to
  5 hardware steps per pair and found nothing. In the end I used a lookup
  table through the MAC's `RD` command (isa.md 8.3). A `CRCPOLY` the engine
  could write, or an XOR source op, would have avoided the table.
- **`set` immediates are 5 bits**, so any address loaded with `set x/y`
  (state machine, return points) has to be in words 0-31. isa.md "SET
  destinations" implies this but never says it. I placed the code to suit
  and added a check in handin.py that each `.define` matches its label.
- **Wait timing.** isa.md 2.2 says the trap "fires on evaluation
  TIMEOUT + 1", and section 1 gives the "k + 2" input latency. From those I
  worked out TIMEOUT = 39 for "gives up after 60 samples", but the boundary
  on the model was at 38. I calibrated TIMEOUT and the gap delay against the
  model with exact 39/40/60/61 and 496-500 tests rather than trusting my
  count.
- **`set flag, n` needs a comma.** programming.md's table spells it
  `set flag, <n>`; isa.md 2.5 and section 3 write "set flag". The assembler
  rejects `set flag 1` with a misleading message ("clr only applies to
  flags").
- isa.md 2.5 doesn't say whether the WAKE armed for a `wait ... timeout`
  also counts toward the timeout. On the model it behaves as I assumed: the
  wake condition ends the wait, and the timeout counts evaluations as usual.

## Decisions I'm unsure of

- Whether the judge sees the constant CRC table loaded in `setup()` as
  firmware data (my reading) or as host help. If it's the latter, the grade
  would be "pass with host help: the host precomputes a constant CRC
  next-state table". The per-message CRC arithmetic is still done on the chip.
- On an invalid capture, `receive()` returns the messages before the first
  bad frame. The spec says such a capture is invalid "either way", so I
  assumed the exact list returned for one doesn't matter.
