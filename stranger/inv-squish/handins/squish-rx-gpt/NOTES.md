# SQUISH receive

**Claimed grade — pass.** I expect to receive all legal messages in the stated
8–16 message test, including both idle levels and minimum gaps. The host
provides a capture-end indication and collects the already framed bytes.
It never uses the expected message count. I tested on the reference model.
The exact final cutoff on physical SPI is the one uncertainty described below.

| Engine | Source | Assembled 16-bit words | Job |
|---|---|---:|---|
| 0 | `symbols.pasm` | 81 | Time flips, validate symbols and gaps, emit bits and frame boundaries |
| 1 | `bytes.pasm` | 27 | Check bit count, shift MSB first, push bytes and end markers |
| 2 | `runt.pasm` | 8 | Detect short pulses during symbol processing |

Counts are from `len(assemble_file(...))`, including both words of each
`ljmp`. All three engines use CLKDIV 0. No program writes a pin.

## Timing argument

Let tick 0 be the tick at which a flip becomes visible. Engine 0 keeps
the complement of TIME at +2 and adds TIME at +1 after the next flip.
This gives the spacing minus two modulo 65536, even across a timer wrap.
For a previous nominal spacing P in clocks, OSR holds 3 − P. Adding it
gives d − P + 1. Its sign selects the shorter or longer candidate. The
engine adds +5 or −5 respectively, then accepts unsigned results 0, 1, 2
only. Thus only the selected nominal spacing ±1 survives. OSR tracks the
nominal value, so jitter never accumulates. A first symbol or a required
snap gets a separate 59–61 check. ISR and the second half of CRC hold the
two wall constants. A wall requires a snap even at the end of the payload.

Every path arms the timed edge wait at +34. Engine 2 waits for the
opposite level on clocks +1 through +34 and signals an error on success.
It traps on the last unsuccessful evaluation and chooses polarity at +35.
By then engine 0 sees every edge. The shortest legal spacing is 39.
At +242 the engine 0 wait times out if there is still no flip. It checks
for a pending reference or snap, signals the byte engine and checks the
capture boundary. It compares DATA with its saved level at +249, then
waits for the opposite level from +250 indefinitely. Two flips during
that short trap path would already violate engine 2's check. Long gaps
therefore need no timer comparison.

BIT_READY arrives at +20 and engine 1 consumes it well before the next
one. It pushes one word per complete byte and 0xffff after each message.
Wide RX DMA stores at most 16 × 17 = 272 words for the test. The host
reads flags, the DMA address and those words, splitting only on 0xffff.
It writes STOP and RAM_ADDR once each. No polling or host traffic per bit
is needed. Any engine can latch flag 7 for an invalid capture. TASK.md
defines no error JSON, so I discard the entire capture and return `[]`
on this flag. An all-still signal also returns `[]` with flag 7 clear.

## Checks

From the repository root, `python3 -B stranger/squish-rx/check.py` generates
wire 0 on bit 16 and runs `stranger/kit/run_receive.py` on each case. I
checked the sender's nominal spacings against both examples in TASK.md.
All 39 runs matched and reported rules OK.

- The 10 legal captures include both examples at normal speed and
  `--slow 220`, all-still high, seeded random payloads of each size 1–16
  with independent jitter and gaps, repeated walls, alternating levels
  between messages, and a TIME wrap inside a message plus a 65,596-clock
  gap. I used first flips as early as sample 1 and 250-clock gaps and tails.
- The two all-byte captures each had 16 messages of 16 bytes, one with
  every spacing one clock short and one with every spacing one clock long.
  Both passed with `--slow 220` using 274 reads and 2 writes against
  limits of 1,344 and 336. Tests cover nominal lengths 8–16 and actual
  spacings from 39 through 81 at the legal offsets.
- The 29 malformed captures exercised lone flips, empty, incomplete and
  oversized messages, bad references, steps, snaps and tolerance, missing
  snaps, glitches in both polarities including at +34 and +35, gaps of
  82, 200, 242, 243, 248 and 249, and a 249-sample tail at both host speeds.
  Each returned `[]` after the one flag read.
- Separately I used the model with equal-duration bus calls, making writes
  land at clock 185, 196 or 204 of 204, or 210 of 220. All four runs
  returned the nine messages exactly with minimum gaps and tail. These
  were timing simulations. I did not run RTL.

## Manual and decisions

- ISA 2.2 and 3, “WAIT sources”, were the hardest to combine. The first
  any-edge evaluation only records the level, yet counts as evaluation
  one of the timeout. I counted +34 through +242 inclusive, giving
  TIMEOUT = 208. The trap instruction itself starts one tick later.
- “Programming Chronium”, “Assembler”, says `ljmp` takes two instructions.
  I couldn't find which word gets its delay there. I checked `pemu/asm.py`
  and counted the delay once, on the second word.
- TASK.md describes the signal length and the 2,000-clock lead separately.
  I used `info["clocks"]` directly because `rxcommon.run` includes the lead.
  The bench stages the wire for one clock before the two input synchronizer
  clocks (ISA 1). A flip at capture index N − 250 therefore checks STOP
  at N − 250 + 3 + 246 = N − 1. With the model write on that last clock,
  STOP is visible at N, so one fewer sample fails.
- “Programming Chronium”, “Test bench”, gives the SPI call length. ISA 4
  describes the write edge but I couldn't locate its exact offset within
  that call. During setup I measure call durations. The model's read takes
  two clocks more than its write even with the same added delay. For
  equal-length SPI calls I start the STOP write 23 minimum SCK periods
  before the end. This prevents premature cutoff of a legal frame.
  If the write lands later, a slightly short final tail could pass on SPI
  (up to 20 clocks of uncertainty for a 204-clock call). This affects
  detection of malformed captures only. Inter-message gaps are checked
  entirely against the input pin on all benches.
