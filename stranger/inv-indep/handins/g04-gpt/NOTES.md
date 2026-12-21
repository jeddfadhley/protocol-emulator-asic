# Threaded Scan receiver

**Claimed grade — pass** for the specified 8–16 message receive test.
I used the reference model, including slow host accesses. I haven't run
the RTL. See the SPI boundary caveat below.

| Engine | Program | Assembled 16-bit words |
|---|---|---:|
| 0 | edges.pasm | 228 |
| 1 | pack.pasm | 132 |
| 2 | rate.pasm | 253 |

These are lengths from `pemu.assemble_file`, counting two words for
each `ljmp`. All three run at CLKDIV 0 with DATA on pin 8. No pin writes.

## What runs where

* Engine 0 alternates level waits and stamps TIME on the next tick.
  Subtracting stamps cancels the input pipeline and works across timer
  wrap. Engine 1 guards the next 100 samples after each transition, so
  even a one-tick pulse during timestamp bookkeeping is an error. The
  shortest legal spacing is 192 ticks. A low run times out and a very
  long high run sets flag 2 via engine 2, saturating the gap before
  wrap can be ambiguous. Inside a valid frame even nine cells take at
  most 1840 ticks.
* RX DMA writes RAM[128..928], one marker for the first falling edge,
  up to 799 spacings and a complemented tail duration. The firmware
  finishes processing after capture. Engines use the MAC and RAM in
  order 1, 0, 2, handing over with GIVE and flags. Engine 1 splits at
  2000 ticks, advances by the rounded cell count and replaces spacings
  in place with cell indices and timing residuals. Gap markers separate
  the frames, with a distinct marker for the end.
* Engine 0 toggles DATA at the placed edges and checks all five start
  and stop cells. It feeds just the 40 data bits to the CRC with
  polynomial 0x0100. This rotates an eight-bit register once per bit
  and XORs in the bit, so after five bytes reversing the register gives
  the byte XOR. Only columns 2 through 7 must vanish. The header and
  records go to RAM[7..11]. Starting at the head, the engine reads
  records by ID, overwrites each with -1 to catch a repeat, and checks
  closure. It writes four (ID << 6) | reading words in visit order.
* Engine 2 validates one common rate and every period as detailed below.
  Flag 0 is a sticky fatal error. Flag 5 means acceptance, with flag 6
  indicating a nonempty capture. Since the API returns a list only,
  `receive` returns [] on fatal error and exposes no partial messages.
  The host sends capture boundary markers, waits for status, reads the
  output pointer and RAM[32..end), and splits each pair into its fields.
  It does no wire, checksum, timing or link decoding. The maximum is
  62 + 4k reads and 4 writes for k messages, independent of idle time.

## Exact rate search

Write the trial ticks/cell as 196 + p/q, initially p = 0 and q = 1.
For each edge at index i, engine 1 stores r = t - t0 - 196i + 4,
where t0 is the frame's first observed edge. Valid r lies in 0..400.
The packed word is (r << 6) | i. The implicit first edge has r = 4.
Engine 2 forms R = qr - pi with the MAC.

For each trial find the biggest rise of R from a preceding minimum
in the same frame, over all frames. A rise above 4q supplies a
violated pair. Set p = r_later - r_earlier - 4 and q = i_later -
i_earlier for that pair and repeat. This strictly increases the rate
to a required lower bound and never overshoots the least feasible
rate. Reject above p = 8q. R below zero is already too early relative
to the first edge and a larger rate cannot fix it. Products and
differences fit signed 16 bits, with q at most 49.

For a bound on passes let F be the biggest positive violation in ticks
(rise/q - 4), and d the chosen pair's span in cells. The trial increases
by F/d. A new positive maximum from span e is at most F(1 - e/d).
Thus e < d and either the span or F at least halves. Span starts at
most 49 and F lies between 1/49 and 392 for a legal capture. This
allows at most 20 updates, followed by the converged and final passes.
There are at most 800 edge words per pass. Even allowing 80 clocks per
ordinary edge plus 150 per frame per pass, and 200,000 for packing and
decoding, this fits the 1.8 million clock polling window.

At convergence set B = q(b - t0 + 6). Every edge requires
R <= B <= R + 4q. Take the largest R or the carried lower bound,
whichever is greater, and check against min(R) + 4q. For start-to-start
distance D the carry is B + 60p + (11760 - D)q. For the final frame
use D = N - t0 and require the same expression <= 6q. Encoding
D - 11760 + 4 capped at 500 is sufficient because B <= 8q and
60p <= 480q. Longer idle cannot constrain the next start.

## Tests

I generated the waveform from the message permutation and readings in
`sender.py`, using rational ideal times and choosing integer edge ticks
within the allowed interval. For example, from the repository root

```sh
python3 stranger/g04/sender.py --count 16 --scale 1.02 --jitter alternate
python3 stranger/kit/run_receive.py g04 stranger/g04/SIGNAL.txt stranger/g04/MSGS.json --slow 220
```

* The worked example decoded in order. Two 16-message, minimum-period
  runs used alternating -2/+2 jitter. At scale 0.98 the model returned
  16/16 with 70 reads and 4 writes. At 1.02 with --slow 220 it returned
  16/16 with 71 reads and 4 writes. These include repeated readings,
  zeros, 63s and alternating bit patterns.
* Fractional scales included 0.99267, 0.99877 and 1.01417 with random
  jitter and gaps. I also exercised 68,000 ticks of leading idle and
  extra gaps up to 100,000 ticks. The runner reported exact lists and
  rules OK. I tested all idle and an edge at sample zero on the model.
* Two more 12-message runs through `rxcommon.run` covered all 24 ID
  permutations at the two endpoint rates. I checked the acceptance
  and fatal flags directly. At scale 0.98 with extreme jitter, removing
  just the last required tick set the fatal flag. Single-tick glitches
  also set it.
* With `--count 2` and each of `--damage xor`, `cycle`, `closure`,
  `early`, `glitch`, `tail`, `stop`, `partial`, `gap` and `rate`,
  the runner got [] even though the first frame was good. The rate
  case changes the cell length by one tick only in the second frame.

## Manual feedback and boundary assumptions

* ISA sections 1 and 2.1 were clear about the two synchronizer clocks
  and when TIME is read. The bench adds one clock from device step to
  input sampling. I got that last detail from `sw/pemu/bench.py`.
  Programming Chronium, “Test bench”, could show a device-to-WAIT
  timeline. I used the kit's `info["clocks"]`, which includes the
  2,000 lead clocks. Playback holds sample zero during setup. On the
  model the setup FIFO marker aligns the first WAIT to that sample
  even if it is already low.
* ISA sections 2.3 and 8.2–8.3 made the CRC trick and MAC stalls
  predictable. The hard part was keeping pointers live across CRC
  swaps and jumps inside 64-word pages. An assembler listing with
  page boundaries would help. The “Test bench” call table in the
  programming guide omits `dma_wide` and `ram_read`. I used their
  signatures from `sw/pemu/hostapi.py`.
* ISA section 4 specifies the SPI write strobe, while “Test bench”
  gives total call time. Neither fixes the strobe's offset within
  the bench call. On the model a write commits on its last clock,
  including with the kit's added pad, and the correction is exact.
  For SPI I subtract only the guaranteed 23 full SCK periods before
  the final rising edge. This avoids rejecting a legal minimum tail
  but can accept a slightly short final idle by the remaining strobe
  offset. The first wait can also arm a few clocks early on SPI.
  I assume the runner's stated idle first value on that interface.
  All internal edge differences and inter-frame periods are independent
  of these host markers. The published test supplies legal signals.
