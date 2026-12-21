# duplex-ask (TALLYHOP asker): notes

## Claimed grade: pass

The host packs tag, length and bytes into 1 to 4 words (one TX FIFO full) and
then reads one result word (result, tries, total). Digits, classes, C, the
sum, every repeat, the gaps, the window, decoding the reply and checking R
all come from the firmware. The firmware writes everything in the packet RAM.

## Programs

| Program | Engine | Words |
|---|---|---|
| `ask.pasm` | 0 (owns the MAC) | 504, of which 69 are `nop` padding to page starts: 435 real |
| `gap.pasm` | 1 | 28 |

- `ask.pasm`: load message; compute C; digits to run lengths; wait for the
  gap flag; send; find E; time every edge of the reply; decode afterwards.
  Both engines run at CLKDIV 0, so 1 tick = 1 sample.
- `gap.pasm`: times how long LINE has been high since its last rise, whoever
  made it. Flag 0 at 3000, flag 1 at 10000; any fall starts it again.
- E is taken from the pin, not from our release, so noise that holds LINE low
  moves E as the spec says. A fall less than 600 after E counts as the ASK
  still going on; 600..970 as an early (invalid) reply; none by 5200, no reply.

## How it was checked

`peer.py` is my answerer: it decodes the ASK from the pins, answers YES, NO or
nothing, and makes the noise. `check.py` makes random sessions of 8 to 16
messages and runs them through the kit's `run_ask`. It then decodes the
capture with a strict decoder written from TASK.md "Errors" and compares the
exchanges with what the peer did, and the outcomes with what the spec requires.
The decoder gives the stated result on both worked captures of TASK.md.
`test.json` is one such session, for `run_duplex.py`.

- Final sweep: 34 sessions (seeds 41-47 and 51-56), 716 ASKs, 295 valid YES and 70 valid NO:
  all 34 passed. Gaps were 3019 to 10315; host reads at most 57 % of the limit.
- Reply start: 1000, 5000 and random between. Rate -2.5 % to +2.5 %, jitter
  up to +-5 per edge; `--corner` holds start, rate and jitter at the limits.
- Noise of 1 to 80 samples; missing replies; giving up as refused and silent;
  1 to 7 bytes, all 0 and all 255; equal messages in a row.
- `--rough`: replies that break the spec (wrong R, wrong total, about 700-900
  or 5260+ after E, bad mark, repeated class, bad length, extra or missing
  runs, 50 runs). All count as no reply.
- With 0 and with 220 clocks added to every host access. The RTL was not run
  (it is not here).
- In the `test.json` traces every ASK run is exactly its nominal length
  (the last run is not compared, because noise may lengthen it).

One thing found on the way: in the first sweep 8 of 40 sessions showed
"try-order" or "retry-late". The cause was my peer, not the firmware. It
accepted an ASK run up to 30 off, as a device may, while the wire decoder
allows 20, so noise of 21..39 samples was answered by the one and malformed to
the other. The peer now uses 20 for the ASK, and those sessions pass. A judge
whose device answers such noise would see the same clash with any asker.

## Hard, missing or unclear in the manual

- isa.md 3, "JMP conditions" / 2.5: no jump on "pin low" and no add-immediate.
  Constants over 31 cost 3 to 7 instructions each (programming.md, "Syntax",
  does explain how), and this program needs many of them.
- isa.md 2.2: one trap vector and one timeout per engine. Only the
  end-of-burst wait uses it; the reply window is a counted loop.
- isa.md 3, "Program memory and pages": jumps stay in a page and there is no
  alignment directive, so the padding had to be made by hand (a small script).
- isa.md 8.3: whether MUL/WR keep each other's state (ACC during WR/RD) is only
  implied. I assumed ACC survives RD and WR; the runs agree.
- programming.md, "Tips", was useful: the MAC as the engine's way to the RAM.

## Decided unsure

- After an invalid reply the next ASK waits 10000 ("no valid reply"), not 3000.
- First ASK after power-on: 3000 of idle LINE or more.
- A line stuck low is waited out for ever, as the spec never lets the asker
  start then; `send()` would not return.
- On a retry after NO the 3000 gap is kept.
