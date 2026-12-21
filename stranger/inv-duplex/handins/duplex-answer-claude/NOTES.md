# duplex-answer (TALLYHOP answerer)

**Claimed grade: pass.** Receiving, all checks, the choice of reply, its timing
and its check digits are in the firmware, including the tables it uses
(powers of 37, run lengths): the host writes no table. The host sleeps for
`info["clocks"]` + 20,000 clocks, then copies the log (try, tag, n, n bytes per
request answered YES) out of the packet RAM. No status polls.

## Programs

| Program | Engine | Instructions | Words loaded |
|---|---|---|---|
| `answer.pasm` | 0 | 383 | 434 (51 are filler nops, never run, that align loops to pages) |
| `watch.pasm` | 1 | 154 (143 run once and build the tables; the watcher is 11) | 203 (49 filler) |

`*.src` + `build.py` only insert the filler nops; `handin.py` loads the `.pasm`.

## How it works

- Engine 0 times each run to the clock with TIME, classifies it with the
  **wire limits** (+-20, mark +-35), undoes the hop and stores digit + 1.
  Any invalid run, or a 40th run, means silence until LINE was high for 600.
- LINE high for > 600: run count checked, c computed as one MAC sum of products
  with 37^j mod 1021 and compared with the received C. R likewise, mod 251.
- The reply starts at about E + 2500. If LINE is low before that, no reply.
- Engine 1 flags any run shorter than about 75 clocks, so a glitch inside engine 0's
  busy time (measured: at most 61 clocks after an edge) still makes the ASK malformed.

## How I checked it (`check/`)

`peer.py` is a closed-loop asker written from TASK.md (it retries on what it sees
on the wire); `decode.py` is a strict decoder that follows "Errors" step by step,
and it gives the results TASK.md prints for both of its examples. `sweep.py` runs
tests of 8-16 messages through the kit's own `run_answer`, and compares the decoded
exchanges, the problems list, `receive()` and the host rule with what the peer sent.
All on the model only; I had no RTL here.

- 78 random tests, 1008 replies, no failure of the firmware. Asker rates: random in
  +-2.5 %, held at -2.5 %, held at +2.5 %; jitter to +-5; and "limits": every run
  exactly 20 (mark 35) off nominal. Gaps from 2000/8000 to 16000, ends included
  (to within 6 clocks). (Early runs showed mismatches that were errors in my peer
  and scripts: a "damaged" run that jitter had made valid again. Fixed, rerun.)
- **Reply window:** the first falling edge came 2489..2510 samples after E in every
  reply (allowed 1000..5000). Reply runs are exactly nominal on the wire.
- Damage tried: wrong try, tag, data or C digit, try 3 with C right and with C wrong,
  runs between classes, too short, too long, repeated class, class 0 first, runs
  missing or added (also 40 and 80), pulses of 1 to 30 clocks.
- `boundary.py`: 176 single bursts at the exact limits: classes at +-20 and +-21 on
  both levels, marks 464/465/535/536, pulses 1..79 wide, high runs of 590 and 599.
- `--slow 220` (23 of the tests and the TASK.md example, `example.json`) and
  random power-up memory (`PEMU_MEMINIT=random:7`): the same results.

## Decisions I was unsure about

- "A device takes the nearest class within +-30" against "judged only by the wire
  limits": I used the wire limits, so a run 21..30 off gets silence, as the decoder's
  "malformed" requires. Valid signals never get there.
- Try 3 with a wrong C is bad-check (NO), as TASK.md's definition words it.
- After a malformed burst the firmware wants 600 high again before it listens; an
  asker that broke the 8000 gap by a lot could be missed.
- The log holds at least 86 accepted requests (7 bytes each); a longer session would
  overwrite the firmware's tables.

## Hard, missing or unclear in the manual

- programming.md, "Syntax": building constants over 31 costs 5 instructions and the
  ISR each time, about a quarter of the program. A load-constant macro would help.
- programming.md, "Syntax": no alignment directive, and jumps stay in their page, so a program of
  several pages needs hand padding; my first version did not fit 512 words, and
  moving the table building to engine 1 (`mac.give`, isa.md 8.3) solved it.
- isa.md 2.2: one trap address per engine for all timeouts, so the handler must work
  out from flags and the pin which wait expired. The manual has no example of this.
- isa.md 2.3 mentions `CRC` as a spare register; that `crc swap` gives a second one
  is only implied. Both were essential.
- isa.md 8: complete and exact; the sums of products replaced all modular loops.
- The default model starts with zeroed RAM; `PEMU_MEMINIT` is mentioned only in
  isa.md's Overview, and not that the model bench honours it.
