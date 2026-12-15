# f11a (STAIRCASE-RUNS) receiver: notes

## Claimed grade

**pass.** All of the decoding happens in the firmware: finding edges,
measuring runs, recovering U from the staircase, turning runs into digits,
assembling bytes, checking the count against N, the CRC-8, the gap and every
timing window. The host does only this: it waits for the signal to end, reads
how many words DMA channel 0 wrote, reads those words from the packet RAM, cuts
the list at the firmware's 0xFFFF "message OK" markers and takes the N data
words of each message (N comes from the message's first word).

## Programs and instruction counts

| File | Engine | Words | Of which padding | What it does |
|---|---|---|---|---|
| `rx.pasm` | 0 | 127 | 1 `nop` (to put `dloop` at word 64; one more `nop` is a timing slot) | the receiver: edges, runs, digits, bytes, count, CRC, gap, output |
| `win.pasm` | 1 | 103 | 25 `nop` (to put `run` at word 64; one more is a timing slot) | the exact window check \|64n - 4kS\| <= S on every digit run and the end pulse |
| `stair.pasm` | 2 | 162 | 0 (one `nop` is a timing slot) | the exact staircase check: 600 <= S <= 2700, runs 8, 4, 2, 2 units (uses the MAC) |

All three run at CLKDIV 0 (one tick = one sample). The programs are longer
than 64 words, so they are loaded at origin 0 over several pages. The
assembler has no `.org`, so `nop`s (never executed) pad page 0, and a
`ljmp` crosses into the per-run loop in page 1.

### How engine 0 works

- **Timestamps.** Each edge ends a wait. A fixed instruction sequence then
  stores `~time` and adds `time` back at the next edge. The read and write
  offsets differ by one tick, so X holds the exact run length n in
  samples (isa.md 2.1: TIME reads the value before its own tick's increment).
  Only differences are used, so the 16-bit wrap of TIME does no harm.
- **Unit.** S = t5 - t1. U = (S + 8) >> 4 is computed with the bit-reverse
  trick (`mov isr, ::x` / `in null, 4` / `mov x, ::isr`), and V (the CRC
  register) holds -U.
- **Digits.** One code path handles both levels (`wait any edge 0`). The run
  is classified to the nearest unit: x = 2n, then -U is added repeatedly and
  `skip !xneg` is tested at 3, 5, 7, 9, 11 and 13 half-units. Engine 1 checks
  the spec's exact windows. Those windows lie inside the nearest-unit bands
  with at least S/64 - 3.5 samples to spare, so the two engines agree on every
  run that is in a window.
- **Bits and CRC.** Each digit feeds two `in ..., 1` instructions (the
  source is `x` = 1 or `null`) with CRC_IN on. The CRC-8 (CRCPOLY 0x0700)
  runs in V. The timestamp lives in H and is swapped in and out. A 4-bit zero
  pad means the 2 header digits make a byte of their own. `push iffull` sends
  every complete byte. The CRC of [N-1, data, C] is 0 exactly when C matches.
- **Count.** Y = 1 at the start of a message. The second digit takes the
  `jmp y--` fall-through, which sets flag 0 and loads Y = 4N+4 from the
  header byte in the ISR. At the end pulse, flag 0 must be set and Y = 0. A
  digit too many falls through with flag 0 already set and is an error.
- **End of message.** A high run in the 6U band is the end pulse. Engine 0
  waits for engine 1's verdict (`wake flag 4` + `wait 1 flag 3`) and requires
  engine 2's flag 2. If the CRC is 0, it pushes 0xFFFF and sets flag 1, which
  releases engine 2 for the next message.
- **Gap.** Next comes `wait 1 pin 0 timeout`. The path from the falling edge
  to this wait has a fixed length, so an edge that completes the wait is less
  than 1000 samples after the fall, which is an error. Otherwise the wait traps
  (TIMEOUT = 948) to `idle`. Idle gaps of any length work, because no TIME
  difference is taken across a gap.
- **Errors.** The firmware pushes 0xFFFF - code and halts. The codes are
  1 sample 0 high, 2 gap, 3 run out of band, 4 digit count, 5 CRC,
  6 staircase, 7 run outside its window. The host stops at the first marker
  and returns the messages before it, as TASK.md "Errors" allows.

### Engines 1 and 2

- **Engine 1** times S the same way as engine 0. During the first digit run
  it computes L2 = ceil(7S/2) as (7S-1)>>1 + 1, then -2S, and W + 1 = S | 1,
  where W = floor(9S/2) - ceil(7S/2). For each run, x = 32n - L2 must be at
  least 0. The run is in window k if x <= W; otherwise x steps down by 2S and
  must stay at least 0. These integer tests are exactly 64n >= (4k-1)S and
  64n <= (4k+1)S. The 6U window sets flag 3; a run outside every window sets
  flag 4 and halts.
- **Engine 2** (MAC owner) stores n1..n4 in registers. It computes
  64n - (4k-1)S >= 0 and 64n - (4k+1)S - 1 < 0, plus S - 600 >= 0 and
  2700 - S >= 0, in the 40-bit accumulator and reads the sign from `acc2`.
  If all of them hold it sets flag 2; a failure blocks it on
  `wait 1 flag 7`. It finishes about 150 ticks after edge 5. The shortest
  message has more than 850 samples after edge 5.

## How I checked it

There is no judge or generator here, so I wrote both test tools myself from
TASK.md. They are in this folder.

- `gen.py` builds signals. For each message, U is drawn from 40..160, all
  durations are scaled by 0.97..1.03, each edge is moved by -2..+2 samples,
  and gaps are 1000, 1001, 1000..5000 or 1000..200000. There are 8 to 16
  messages of 1 to 16 bytes, with values biased towards 0 and 255. Before
  writing a signal, `gen.py` decodes it with `ref_decode()`, a line-by-line
  reading of the spec's "Errors" and "Timing tolerance" sections. That
  confirms each test signal is itself valid, or for negative tests shows which
  messages the spec allows back.
- Every test runs through `stranger/kit/run_receive.py`, the judge's own path
  on the reference model, under the host rule. Host reads were about 0.2 of
  the limit, with 1 write.

What I ran (all passed, no rule broken):

- `sweep.sh`: about 100 captures of 8 to 16 messages each. About 55 are fully
  random over the whole range. The rest are corners: U = 40 x 0.97 (38.8) and
  U = 160 x 1.03 (164.8), and also 40 x 1.03 and 160 x 0.97, with ±2 jitter,
  gaps of exactly 1000, a 1-sample tail after the last fall and a lead of 0.
  Ten of the random captures were also run with `--slow 220`.
- `squeeze.py`: every run at the shortest length the windows accept (S = 600;
  2U runs of 66 samples), and every run at the longest (S = 2700; end pulses
  of 1054 samples), with gaps of exactly 1000.
- `sweep_gap.sh`: a gap of 999 is rejected and 1000 accepted, at U = 40 and
  U = 160. This is how TIMEOUT was calibrated.
- `edgetest.py`: for random S, odd and even, one edge of a staircase run,
  a digit or the end pulse is moved to the last position `ref_decode()`
  accepts, and then one sample further. The firmware agreed in every case.
- `negtest.sh`: broken staircase runs, S = 598 and 2701 rejected while 600
  and 2700 pass, digits outside their windows, end pulses too short or too
  long, and a CRC or count broken by a moved edge. In each case the firmware
  wrote the right error marker after the messages the spec allows.

The timing range covered is the sender's whole range (U 38.8..164.8 samples
with jitter), plus the receiver's acceptance limits (S = 600..2700 at the
window edges).

**Not checked:** the RTL. I only ran the model, which the task says matches
the RTL on every clock. `--slow 220` stands in for the SPI host. The host is
idle while the signal plays (one `bench.run`), and nothing writes
instruction memory during `receive()`, so no fetch freezes occur.

## Manual: what was hard, missing or unclear

- **isa.md "Program memory and pages", programming.md "Syntax".** There is
  no `.org` or `.align`, so starting a page-1 loop at word 64 takes hand-counted
  `nop` padding. I wrote `labels.py` to print the addresses.
  `skip` + `ljmp` does not make a conditional far jump: the skip cancels only
  the `page` half. The manual implies this but never says it. I used local
  `jmp` stubs, and in engine 2 a cancelled `wait 1 flag 7` as a halt.
- **isa.md 2.2 (wait timeouts).** It is exact about evaluations, but it gives
  nothing that ties the first evaluation of a timeout wait to input samples.
  My first estimate of TIMEOUT was one too high, so I calibrated it on the
  model; the margin is exact (999 rejected, 1000 accepted).
- **isa.md 2.3/2.4.** "Every completed `IN src, 1` feeds its bit" does not
  say outright that `in null, 1` feeds a 0 bit. I assumed it does, and the
  CRC results confirm it.
- **Arithmetic.** There is no shift-right of a register, no AND and no way to
  test the ISR count. Division by 16 or 2 uses the bit-reverse trick through
  the ISR, which the manual hints at only in the autobaud text, where the shift
  needs IN_RIGHT. Constants above 31 need `set` plus doublings, or the MAC.
- **isa.md 8.4.** It states that `acc2` (ACC[39:32] sign-extended) gives
  the sign of a 40-bit compare. I relied on that.
- **isa.md 3, `set flag`.** The syntax needs a comma (`set flag, 0`); my first
  draft left it out. The manual is right here; the mistake was mine.
- The host API docstrings did not say whether `bench.ram_read` counts one
  read per word. It does (`HostGuard`), which is within budget.

## Decisions I was unsure of

- **Error output.** At the first error the firmware stops: it writes a marker
  and halts. The host returns the messages before it, which TASK.md allows
  ("may be returned"). The judged captures are valid, so this path should
  not run in judging.
- **Order of reported errors.** Staircase errors are reported at the end pulse
  (by engine 2's flag), not at edge 5. The outcome is the same, because the
  same messages come back. In the `--move 1 0 -1000` case, engine 0 reported a
  band error (3) before the staircase error the spec names first. Both
  invalidate the same message.
- **Runs longer than 65535 samples inside a message** alias through the 16-bit
  TIME. Runs of 2048 samples or more alias in engine 1's 32n arithmetic, but
  engine 0 rejects anything at 6.5U or more (U <= 169). Such captures are
  invalid anyway. Gaps of any length are fine.
- **What the host takes.** The firmware also writes N-1 and C. The host
  takes `words[1 : 1+N]`, slicing fields only; it does no checking of its own.
- **`F11A_DEBUG`.** When this environment variable is set, `receive()` prints
  the raw words to stderr. It changes nothing else, and I left it in as a
  development aid.
- **Test tools.** `gen.py`, `sweep*.sh`, `edgetest.py`, `negtest.sh`,
  `squeeze.py` and `labels.py` are my test tools. They are not part of the
  firmware.
