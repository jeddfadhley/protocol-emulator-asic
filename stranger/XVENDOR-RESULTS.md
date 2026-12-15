# Cross-vendor receive round: results

Rules, prediction and pass rule: [XVENDOR-PREREG.md](XVENDOR-PREREG.md)
(pushed 14 Dec 15:45 UTC, before any session). The programmers are OpenAI
GPT (Codex), writing receivers from the manual only. The judges are the
receive round's: the model with the hidden tests, the RTL in lockstep with
the model (Verilator), and sigrok-cli (Ubuntu package and a source build) on
the test signals.

## Headline

| phase | decoders | pass every judge | prediction (range) |
|---|---:|---:|---|
| A | 8 | **8** | 6 (4 to 8) |
| B | 30 | **29** | 17 (11 to 23) |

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
