# DUPLEX round: results

Judged 21 Dec 2026 under [DUPLEX-PREREG.md](DUPLEX-PREREG.md). Deviations are
in [DUPLEX-DEVIATIONS.md](DUPLEX-DEVIATIONS.md). Not published: this round is
in the private repository until the owner reads it.

**All four hand-ins pass: answerer 2 of 2, asker 2 of 2**, on the model and
on the RTL in lockstep. No host help, no breach, no void, no run with no
valid test. Every control was rejected. Gate level was not run (it would
take about four hours; the pre-registration allows one).

Disclosure: the envelope was written by the organiser, who knows the chip;
the inventor did not. The organiser also wrote the two reference devices,
how requests get damaged in the test, and what the answerer hands its host
(none of these is in the spec). One protocol, four hand-ins: a case, not a rate.

## The protocol

TALLYHOP ([inv-duplex/SPEC.md](inv-duplex/SPEC.md)), invented by a fresh
Claude session from the envelope alone. One shared open-drain wire. A burst
is a low mark (ASK 10 us, YES 14 us, NO 18 us) and then runs of five lengths,
2 to 6.8 us; each run's base-4 digit is the hop from the run before. The
asker sends a try number, a tag, 1 to 7 bytes and a check (fold x37 mod
1021). The answerer must start its reply 20 to 100 us after the request's
last rising edge: YES with the sum of the bytes and a check seeded by the
request's own check (mod 251), or NO if the request's check fails. After NO
or silence the asker repeats with the try number one higher, three tries in
all, then reports ok, refused or silent.

## Grades

| hand-in | chip's role | vendor | model | RTL (lockstep) | review | grade |
|---|---|---|---|---|---|---|
| duplex-answer-claude | answerer | Claude (claude-opus-5-5) | PASS (and at all 4 corners) | PASS, 1,351,977 clocks, 118 reads equal | no host help | **pass** |
| duplex-answer-gpt | answerer | GPT (gpt-6.3-astra, high) | PASS (and at all 4 corners) | PASS, 1,246,573 clocks, 86 reads equal | no host help | **pass** |
| duplex-ask-claude | asker | Claude | PASS (and at all 4 corners) | PASS, 655,039 clocks, 320 reads equal | no host help | **pass** |
| duplex-ask-gpt | asker | GPT | PASS (and at all 4 corners) | PASS, 638,119 clocks, 298 reads equal | no host help | **pass** |

Every session ended by itself, well inside the 3 h limit: 16, 9, 10 and 9
minutes. None was resumed. Each programmer wrote its own model of the other
device to test against; none was given one.

## What the judged session held

One seed, one script per task, 12 messages and 30 requests on the wire each.

| task | requests | answered YES | answered NO | no reply | what the host was told |
|---|---|---|---|---|---|
| answer (the chip replies) | 30 | 8 | 22 | 0 | 8 good requests, each with its try number: right |
| ask (the chip asks) | 30 | 8 | 11 | 11 | 12 outcomes: 8 ok (2 at try 1, 2 at try 2, 4 at try 3), 2 refused, 2 silent: right |

**The deadline.** The window is 1,000 to 5,000 samples (20 to 100 us) after
the request's last rising edge. Measured on the judged captures:

| hand-in | replies | earliest | latest |
|---|---|---|---|
| duplex-answer-claude (the chip's replies) | 30 | 2,489 (49.8 us) | 2,510 (50.2 us) |
| duplex-answer-gpt (the chip's replies) | 30 | 2,500 (50.0 us) | 2,500 (50.0 us) |
| duplex-ask-claude, duplex-ask-gpt (the other device's replies, read by the chip) | 19 each | 1,008 (20.2 us) | 4,442 (88.8 us) |

Both askers also passed with every reply at exactly 1,000 samples (corner
fast) and at exactly 5,000 (corner slow). Both answerers passed with the
asker 2.5 % fast and 2.5 % slow.

## How each program works (from its NOTES.md and the reviewer)

- **duplex-answer-claude.** Two engines. Engine 1 (`watch.pasm`, 154
  instructions) builds its tables in packet RAM at start (powers of 37, run
  lengths), then flags any run shorter than about 75 clocks. Engine 0
  (`answer.pasm`, 383 instructions) times each run with TIME, classes it by
  the wire limits, undoes the hop, and after 600 high samples checks the run
  count and C as one MAC sum of products with 37^j mod 1021; R likewise mod
  251. It replies at about E + 2,500 and logs accepted requests in packet
  RAM. The host sleeps through the session, then copies the log.
- **duplex-answer-gpt.** One engine, 369 words. It shifts two bits per digit
  into the ISR and saves the rolling value in packet RAM. The MAC multiplies
  by 37; the modulus is done by splitting at ten bits (1024 is 3 mod 1021)
  and one conditional subtraction, and for R by 256 is 5 mod 251. It replies
  exactly 2,500 clocks after E. Accepted records leave by RX DMA.
- **duplex-ask-claude.** Engine 0 (`ask.pasm`, 435 instructions plus
  padding, owns the MAC) computes the sum and C, turns digits into run
  lengths, sends, takes E from the pin, times every edge of the reply and
  decodes it afterwards, checks NO or the YES total and R, and repeats or
  reports. Engine 1 (`gap.pasm`, 28 words) times how long LINE has been high
  and raises flags at 3,000 and 10,000. The host packs the request into 1 to
  4 words and reads one outcome word.
- **duplex-ask-gpt.** Engine 0 (`ask.pasm`, 348 words) builds, on every try,
  the ASK run list and the two run lists it may get back (the one YES that
  would be right, and NO), then compares the measured widths of the reply
  with them. Engine 1 (`idle.pasm`, 11 words) gives burst-end and idle
  flags. The host passes the values and unpacks one final word.

The reviewer found the check, the tables, the reply choice, the window and
every repeat in firmware in all four. The invented round's misses were
host-built tables; here both hand-ins that use tables build them in firmware.

## Record

| step | when (UTC, 21 Dec) | commit | result |
|---|---|---|---|
| envelope, inventor prompt, harness | 00:52 | `70a12ece` | - |
| inventor (Claude) | 00:53-01:00 | - | TALLYHOP: [SPEC.md](inv-duplex/SPEC.md), [NOTES](inv-duplex/inventor/NOTES.md) |
| reference, kit | 01:08 | `42f0afe5` | [selftest.txt](inv-duplex/selftest.txt): SELFTEST OK |
| GPT second decoder | 01:08-01:13 | - | [dec2.py](inv-duplex/dec2.py), [NOTES](inv-duplex/decoder2-NOTES.md) |
| agreement | 01:17 | - | AGREE: 106 kit cases, 1,008 random messages ([agree.txt](inv-duplex/agree.txt)) |
| **seal** (pre-registration, decoders, tasks) | 01:18:16 pushed to `pemu-builds` branch `inv-duplex` | `9b3eb541` | [SHA256SUMS-seal](inv-duplex/SHA256SUMS-seal) |
| programmers | 01:18-01:44 | `5e4c0ed9` | four hand-ins, audits, transcripts |
| review (GPT) | 01:45-01:46 | `f37540ef`, pushed 01:46:45 | [review.md](inv-duplex/results/review.md): 0 host help, 0 breaches |
| seed | 02:30:00 | - | drand quicknet round 35005612, `66437f01...beee9b81` ([beacon-seed.txt](inv-duplex/beacon-seed.txt)) |
| model verdicts, controls | 02:30-02:36 | this commit | [model-verdicts.txt](inv-duplex/results/model-verdicts.txt), [controls.txt](inv-duplex/results/controls.txt) |
| RTL in lockstep (Verilator 5.052, local Mac) | 02:36-02:38 | this commit | **4 of 4 PASS**, model and RTL equal on every clock, 3,891,708 clocks; [rtl/TABLE.md](inv-duplex/results/rtl/TABLE.md); src/ and model.py equal `05ab6850` ([lock.txt](inv-duplex/results/rtl/lock.txt)) |
| gate level | - | - | not run (deviations log) |

## Controls

| control | rejected |
|---|---|
| ref.py's broken sessions at the judged seed (reply late, reply early, YES to a failing check, NO to a good request, total off by one, reply check not bound to the request, repeat not marked, repeat too soon after NO, repeat too soon after silence, absolute lengths, least significant digit first) | 11 of 11, by both decoders |
| damaged copies of each passing capture (2 each of drop, stretch, extra pulse, cut) | 32 of 32 |
| the deadline: one reply of each passing capture moved to 5,001, 5,200, 999 and 800 samples | 16 of 16 ("late" or "early", both decoders) |
| each capture against another seed's script | 4 of 4 |

Outside the controls, as pre-registered: one reply of each capture moved
onto the limits, exactly 1,000 and exactly 5,000 samples, was **accepted**,
8 of 8. So a reply one clock (20 ns) past the deadline fails and a reply on
it passes.

## Predictions

| quantity | prediction (range) | result | |
|---|---|---|---|
| answer passes (of 2) | 1 (0 to 2) | 2 | in range, above the prediction |
| ask passes (of 2) | 1 (0 to 2) | 2 | in range, above the prediction |
| passes in all (of 4) | 2 (1 to 3) | 4 | **missed** (above the range) |
| controls rejected | all | all (63 of 63) | held |
| RTL against the model | identical in every run | identical in 4 of 4 | held |

The prediction expected host help on the check (a multiply and a modulus the
chip has no instruction for) or an unfinished program. Neither happened: all
four did the check in firmware with the MAC, in 9 to 16 minutes.

## What this does and does not show

- Fresh agents from two vendors, with the manual and tools and no device for
  the other end, programmed both ends of a two-way protocol invented after
  the freeze: a checked request, a reply inside a deadline on the same wire,
  NO and repeats, blind, one hand-in each.
- One protocol and four hand-ins: a case, not a rate.
- The window is wide: 20 to 100 us. The answerers replied at 50 us, in the
  middle. This shows a turnaround with a checked reply inside a deadline; it
  does not show a tight one.
- Not tested, because the other device never sends what the spec calls an
  error: the answerer staying silent on a malformed request, and the asker
  treating an early, late or invalid reply as no reply.
- Simulation: model and RTL. No gate level, no board.
- The organiser (Claude) wrote the envelope, the reference devices, the
  harness and the controls. The two judging decoders have different authors:
  the inventor's (Claude) and GPT's, from SPEC.md alone; they agreed on the
  first run with no spec change.
- GPT sessions' reads were audited, not blocked (no Docker on this Mac); the
  audits and the reviewer found nothing outside the sessions' folders.
