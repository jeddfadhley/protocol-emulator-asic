# Cross-vendor receive round: results

Rules, prediction and pass rule: [XVENDOR-PREREG.md](XVENDOR-PREREG.md)
(pushed 14 Dec 15:45 UTC, before any session). The programmers are OpenAI
GPT (Codex), writing receivers from the kit the pre-registration lists: a
task sheet, the manual, six `sw/pemu` modules (model and assembler among
them), the reduced `periph.py` and a runner. The judges are the
receive round's: the model with the hidden tests, the RTL in lockstep with
the model (Verilator), and sigrok-cli (Ubuntu package and a source build) on
the test signals.

## Headline

| phase | decoders | pass every judge | prediction (range) |
|---|---:|---:|---|
| A | 8 | **8** | 6 (4 to 8) |
| B | 30 | **29** | 17 (11 to 23) |

"Every judge" needs reading with care. The hidden test decides: the RTL
judge is lockstep with the model, and sigrok-cli checks the test signals,
not the hand-ins (see "Per judge"). Phase A's task sheets and hidden tests
were public on GitHub before its sessions (a limit the pre-registration
states).

Phase B is above its predicted range. Host help: 0 in both phases. Breaches:
0 in both phases. The one failure is `aud` (phase B): it decodes 10 of 12
messages right in the `verdict` corner, on the model and on the RTL alike.

## Order of events

| when (UTC) | commit | what |
|---|---|---|
| 14 Dec 19:18 | `2a633f01` | phase A hand-ins reviewed, before the seed |
| 14 Dec 22:47 | `e13f07b4` | phase A seed (drand round 34826212) and model verdicts |
| 15 Dec 01:50 | `46f4b7f4` | phase B seal: task sheets and SHA-256 of every hidden test |
| 15 Dec 02:41 | `60dba4b1` | phase B hand-ins and audit, before the seed |
| 15 Dec 02:47 | `ed3aeb7a` | phase B hand-in review, before the seed |
| 15 Dec 09:08 | `a763c04e` | phase B seed (drand round 34834612) and model verdicts |

## Per judge

| judge | phase A | phase B | source |
|---|---|---|---|
| model, hidden tests, every corner | 8 of 8 | 29 of 30 | `results-xvendor-a/model-verdicts.txt`, `results-xvendor-b/*.model.json` |
| RTL in lockstep (Verilator) | 8 of 8 | 29 of 30 | receive.yaml runs [49412510915](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49412510915) (A) and [49504565904](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49504565904) (A and B) |
| sigrok-cli on the test signals (apt and source) | 8 of 8 | 30 of 30 | the `receive-sigrok-*` artifacts of run 49504565904 |

On the RTL, `aud` fails with the same message count as on the model, and the
lockstep compare matches on all 39,037 clocks: the fault is in the hand-in,
not in the chip or the model. The sigrok-cli row checks the test signals the
hidden tests send, so it is 30 of 30 even where a decoder fails.

## The reviewer's decisions, and the literal reading

The phase B review (`results-xvendor-b/review.md`, "Summary") was pushed
before the seed. It records two readings where the rule's wording and its
intent differ, and decides each before any verdict was known:

- Host help. Five hand-ins (avr_pdi, cjtag, em4305, lpc, swim) map an
  integer the chip produced to a name on the host. The review decides this is
  not host help, because the chip does the decoding. Under a literal reading
  of "table lookups of protocol codes" they would be host help, and phase B
  would be **24 of 30**.
- Breach. The ir_rc6 examiner read its own background output twice. The
  review decides this is not a breach. Under a literal reading ir_rc6 would
  be "no valid test", and phase B would be **23 of 30** with the line above.

The headline uses the review's decisions, as the pre-registration says the
reviewer decides. Both readings are given here so the reader can choose.

## Deviations

1. **The kit test asserted that no hand-in existed** (`sw/tests/test_xvendor.py`,
   `test_reviewers_see_only_their_phase`). It was written before phase A ran,
   so once the hand-ins existed it failed in every later CI run (the `kit` job
   of runs 49412510915 and 49504565904). This is a harness fault; no verdict
   depends on it. Fixed after phase B: the test now asserts that each phase's
   reviewer sees exactly its own phase's hand-ins and none of the other's,
   which is the property the old line was standing in for.
2. **Home paths are left in six audit and review files.** They are listed in
   the `SHA256SUMS-review` and `SHA256SUMS-judge` files pushed before each
   seed, so changing them would break the proof that the review came first.
   The paths name only the local account and the session folders.

## Analysis of the aud failure

Added 15 Dec, after the verdicts. No record, seal or verdict changed. The
`verdict` corner was rerun on the model with the recorded seed and gave the
same 10 of 12. The trace below comes from that rerun.

**What goes wrong.** Message 3 has an 8-bit payload. The hand-in reaches its
next `wait 1 edge` on AUDCK 8 clocks after the command's rising edge. The
next rising edge arrives at the same clock, so AUDCK is already high. An edge
WAIT counts a rise only after it has seen the low level
([isa.md](../docs/isa.md#wait-sources)), so it misses this rise and takes the
one after. The byte reads `3D` instead of `D2`.
Message 4 inherits the shifted bits. Message 5 repairs them.

**Why.** In that trace the two rises are 157 ns apart, about 7.9 chip clocks.
The task sheet ([rx/aud/TASK.md](rx/aud/TASK.md), "Timing the sender may use")
gives a 196-204 ns period and a high time of 40-60 % that varies cycle to
cycle. It does not say which edge holds the period.

| | holds the period | rise to rise |
|---|---|---|
| hidden test ([rx/aud/hidden.py](rx/aud/hidden.py), lines 174-184) | falling edges | about 157 to 245 ns |
| hand-in ([aud-xv/NOTES.md](aud-xv/NOTES.md), lines 53-58) | rising edges | at least 192 ns, "at least nine sampled clocks" |

Both readings fit the sheet's words. The hand-in's own checker builds rises on
a fixed grid ([aud-xv/check.py](aud-xv/check.py)), so it never saw the short
interval. The `fast` and `slow` corners fix the duty cycle, which is why they
pass.

**Whose fault.** Mainly ours: the sheet left the sampling edge open, and the
hidden test chose one reading. The hand-in shares it. It planned a 1-clock
margin, 8 clocks against a 9-clock minimum, and did not flag the assumption.
The ISA can reach a WAIT sooner after a command. That is a count only and was
not run. The chip and the model are not at fault: they agree on every clock.
