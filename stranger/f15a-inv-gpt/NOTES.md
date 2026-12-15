# TURNSTILE receiver

Claimed grade — **pass** for the specified valid transmissions. All three
engines run at CLKDIV 0. Instruction counts are the lengths returned by
`pemu.assemble_file`, in 16-bit words.

| Engine | Program | Words | Work |
| --- | --- | ---: | --- |
| 0 | edges.pasm | 48 | Time and classify edges, check turns, detect gaps |
| 1 | bytes.pasm | 55 | Assemble bytes, check length and K, push payload and commit |
| 2 | guard.pasm | 9 | Detect short pulses during engine 0's processing time |

## Timing and data path

At a START or any later edge, engine 0 saves the complement of TIME at
tick +2 relative to the successful WAIT. At +1 after the next edge it
adds TIME to that saved value. The result is the interval minus two,
modulo 65536. Synchronizer latency cancels. The next wait starts at +27
on every path, before the shortest legal interval of 42. The guard waits
for the opposite level starting at +1 through +34, covering even a
one-clock glitch during those first 27 clocks.

The three lower bounds are 42, 90 and 138. Adding -40 to the measurement
and then -48 twice gives offsets from each in turn. Unsigned comparisons
against 17, 21 and 25 implement the inclusive windows. Underflow fails
the comparison. Engine 0 remembers whether the last interval was T and
rejects a second T. A closing T needs no special data action.

The edge wait times out at +27 + 367 = +394. The handler checks the
saved level, sends END at +396, checks for premature rises through +399
and waits for START from +400. A high pulse entirely inside +395..396
would also trip the guard. The idle wait has no timeout, so an arbitrarily
long gap never has to fit in TIME.

On a data edge engine 0 latches the new level and the A/B bit in two
flags, then signals DATA at +21. Engine 1 shifts them into ISR in this
order. Its longest path back to the flag wait takes under 50 ticks.
Data events are at least 90 ticks apart, and a turn leaves both bits
alone. OSR counts two bits per symbol. Y counts down from 16 once per
byte. A gap requires a whole number of bytes and at least two of them.

ISR holds a complete byte until a further symbol proves it is payload.
Only then does engine 1 push it and update the check. With polynomial
0x0100 and c in the high byte, a one-bit OUT rotates c left and XORs
the outgoing bit into its low bit. Feeding a zero followed by b MSB
first gives nine rotations (equivalent to one) and XORs b into the
result. At END the held byte is K. Engine 1 compares it with c and
pushes 0xffff on success. No check byte is sent to the host.

Wide RX DMA writes engine 1's words from packet RAM address zero. At
most 16 × (15 + 1) = 256 words are produced in the stated test. The
host reads status, the DMA address and those words, grouping the byte
words at the firmware's commit markers. Model cost for P payload bytes
and k messages is P + k + 4 reads and one write (RAM_ADDR). No input
reads, wire decoding, checksum calculation or message-count hints are
needed. The programs never drive pins.

## Tests

From the repository root, run `python3 -B stranger/f15a/check.py`.
It constructs the signal from TASK.md, including a direct Python
rotate/XOR in the **sender**, checks the [165] edge list against the
printed example, and calls `stranger/kit/run_receive.py` for each case.
Seed 0xf15a. I ran this on the model, including its `--slow 220` option.
I had no RTL bench to run.

* All 12 valid captures matched exactly, 130 messages total, with
  `rules: OK` for each. They cover both examples, every payload length
  1..15, every byte value, both closing cases and the empty capture.
  For idle LINE the test toggles ui_in[1] because the CLI requires at
  least one set bit somewhere.
* Rate factors 0.97, about 1.020813 and 1.03 with independent integer
  edge offsets drawn from -2..2. The 0.97 case ran with slow accesses.
* Additional receiver stress used all minima (42/90/138, gap 776),
  all maxima (58/110/162, gap 824), and independent widths across the
  inclusive windows with gap 400. These stress cases deliberately go
  beyond what a single sender rate and jitter would generate. A 70000
  clock gap tested TIME wrap. The final low tail was exactly 400.
* Both extreme-width captures used 16 messages of 15 bytes with repeated
  symbols and alternating directions. Each used 260 reads of 1280
  allowed and 1 write of 320. The minimum-width run used slow accesses.
* All 19 negative tests produced the expected exception. They include
  initial high, a 399-sample tail on both host speeds, odd edge count,
  forbidden widths and a one-clock glitch, double T, partial byte, only
  K, 17 bytes, incorrect K and a gap of 399. The CLI treats exceptions
  as failures, so the test checks the specific rejection in its output.
* Separately I used the kit's rxcommon.run with a HostApi wrapper around
  the model to exercise the SPI scheduling path. I placed the snapshot
  60 and 72 clocks into a 220-clock access. Both runs returned all eight
  messages with a 400-sample tail, 40 reads, one write and no violations.
  This simulated transaction timing only.

## Manual feedback and decisions

* ISA 2.2 and 3, “WAIT sources”, were the tricky timing combination.
  The first any-edge evaluation arms the wait and is also the first
  stalled evaluation. I counted it toward the timeout. A worked example
  counting from the previous edge through a timeout would help.
* ISA 2.3 and 2.4 describe CRC steps and OSR counts separately. I relied
  on exactly one-bit OUTs stepping CRC, multi-bit OUTs leaving it alone,
  and OUT continuing to shift past PULL_THRESH with autopull disabled.
  This made the unusual check possible without a general XOR instruction.
  The byte sweep exercises that interpretation.
* “Host side” in programming.md and ISA 4 give the bus timing, but no
  bench-call-to-snapshot latency. TASK.md says signal length. I used
  the kit's convention that info["clocks"] already includes the lead.
  Playback applies a drive for the following clock and the input takes
  two more clocks to reach WAIT. Engine 1 clears ACTIVE at +400. I
  schedule a status read at the capture boundary, accounting for the
  ModelBench pre-read and any measured padding before it. I read again
  after 32 clocks to allow K comparison and DMA to finish.
* On SPI I allow seven full minimum SCK periods for the command before
  the snapshot. This is conservative for valid tails. Without an exact
  SPI call latency or an end-of-capture pin, a slightly truncated low
  tail could look complete by the time SPI samples ACTIVE. The 399 vs
  400 distinction was verified on both model speeds only.
* TASK.md specifies no JSON error form. I chose to raise ValueError for
  an invalid capture and stop on the first error. I don't attempt to
  salvage other messages in such a capture. The initial-level check
  assumes the first sample is held during setup as in the kit.
