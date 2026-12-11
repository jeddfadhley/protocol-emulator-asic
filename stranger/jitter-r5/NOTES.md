# jitter on Chronium: notes

## Claimed grade: **pass**

The host only passes the message's fields. Per message it writes 2n + 7 words
(limit ceil(20(n+1)/8) + 4; n = 1 uses 9 of 9, n = 8 uses 23 of 27):

- `RAM_ADDR = 0`, then `RAM_DATA` x (2 + 2n): `P & 0xFFFF`, `(n << 8) | (P >> 16)`,
  then `d & 0xFFFF`, `d >> 16` for each delay, in order;
- `DMA0`, `DMA1` (one word each): stream those words to engines 0 and 1;
- engine 2's TX FIFO x 2: the same two header words.

The host computes nothing about timing. It does not compute H = P/2; the
firmware does. It does not split delays by parity: both SIG engines get every
delay. Things I decided the host may do:
(1) pack n = len(delays) into the high byte of P's high word. Splitting fields into words is
allowed, and n is the length of the list. (2) Set the DMA word counts
(4 + 4·ceil(n/2) and 6 + 4·floor(n/2)). These are a little longer than the
message: they also cover 2 or 4 stale "padding" words that the SIG
engines read and throw away after their last pulse, so they never eat the next header.
The padding is old RAM content (setup writes zeros to words 0-127), not host data.
(3) Poll with reads (which are free) and wait until the DMA channels are done and engine 2's FIFO has room before
writing the next message. That may lengthen the gap between bursts, and any gap is allowed.

## Design

- **Engine 2 (`clk.pasm`)** drives CLK (pin 8) by side-set. From the header it
  computes H, the loop counts and n. It sets M0/M1 ("read the header") and waits
  for R0/R1 (the SIG engines are ready). For each cycle i it sets the sync flag
  S(i mod 2) **exactly 6 clocks before** that cycle's CLK rising edge. It pushes one RX word when the
  burst is over (≥ P after the last rise, after the last SIG fall), and
  `finish()` waits for these.
  There are two burst loops. P = 10 (H = 5) is fully unrolled: there the sync for the next
  cycle has to be raised inside the CLK high time. The generic loop (P ≥ 50)
  uses lo/hi counters.
- **Engines 0 and 1 (`sig0.pasm`, `sig1.pasm`)** drive SIG (pin 9) with
  `set pins`. Engine 0 handles the even cycles and engine 1 the odd ones. On its
  sync, an engine waits d (prefetched), raises SIG, waits H (so SIG falls
  d after the CLK fall), lowers SIG, then reads the other engine's delay
  and its own next one. Two engines are needed: at P = 10, SIG can fall 1
  clock before the next CLK rise and the next d can be 1. That leaves one engine no time to
  resync. With alternating engines, the P = 10 budget is met exactly: 5 instructions
  after the fall, and the sync 6 clocks ahead.
- Long waits (up to 249,999 clocks) use a 16-bit lo loop plus hi chunks of
  exactly 65536 clocks each (5 overhead ticks + a `jmp x--` loop from ~5).

## Instruction counts

- `sig0.pasm`: 40 words
- `sig1.pasm`: 42 words
- `clk.pasm`: 128 words, of which 110 are code and 18 are never-executed filler.
  The filler puts the generic loop wholly in page 1, so its jumps stay in
  one page.

## How I checked the waveform

`check.py` (in this folder) is my own decoder, written from TASK.md. It
rebuilds every CLK/SIG edge from a `run_handin.py --trace` file and checks,
exactly in clocks: CLK high = P/2, period = P inside a burst, SIG rise = CLK
rise + d_i, SIG fall = CLK fall + d_i, burst gaps ≥ P, edge counts, both lines
low at the first and the last clock, and that no other output bit changes.
I made sure it is not vacuous: it fails when given another run's messages.
`genmsgs.py` makes the message files. Runs, all OK under the host rule and the checker:

- all 16 (d_a, d_b) pairs at P = 10 in 8-delay bursts, plus extreme delays at P = 50 and 500;
- n = 1..8 at P = 10 and P = 50 with extreme delays (1 and P/2-1);
- random mixes of P ≤ 5000 (3 seeds), and also with `PEMU_MEMINIT=random:<seed>`;
- P = 500000 / 50000 with d = 65536, 65535, 65537, 131072, 196609, 249999 and 1
  (a 4.4 M-clock run).

I ran only the model; I did not run the RTL. The firmware never depends on host timing: the
data comes by DMA before the burst, and the host never writes engine memory after setup.

## Manual: hard, missing or unclear

- programming.md / isa.md 3 "SET destinations": isa.md writes `set flag` and
  `clr flag`, but the assembler needs a comma (`set flag, 2`). Only the table in
  programming.md shows it.
- isa.md 3 "Program memory and pages": programs over 64 words must keep every
  `jmp` inside a page. The assembler gives an error but does not move code, so I
  padded by hand. (`ljmp` with a condition works.)
- isa.md 2.1 / "Event flags": the manual says one engine sees another's
  flag "next tick". I confirmed by simulation that a flag set on tick s completes a `wait 1 flag`
  on tick s+1, and I relied on it for the fixed 6-clock lead.
- Side-set cannot be optional, unlike in PIO. Every instruction, including a stalled
  WAIT, drives it. So two engines cannot share SIG through side-set, and
  the SIG engines use `set pins`.
- isa.md 3a: it was not obvious that `DMA0`/`DMA1` (short form) are not banked while
  0x72-0x77 are. I keep `BANK.ENG = 1` after setup so that engine 2's FIFO and
  STATUS are at 0x4F / 0x4D without spending host words on BANK.
- Unsure: whether the judge accepts n packed into P's high word, and the DMA
  padding (see above). I think both are field packing and DMA
  bookkeeping, not protocol work.
