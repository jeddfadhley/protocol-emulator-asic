# Follow-up 1 to the counted ni-all run: the 8 UNKNOWN programs, longer limits (declared before it runs)

Written and pushed on 12 Dec 2026, before any follow-up run starts. Not edited after the run starts;
results go in `formal/niall/FOLLOWUP-1-results.md` on this branch.

## The result of record does not change

The counted run is GitHub run 48915501079 (branch `ni-all`, commit `6ad9b957`, `RULES.md` with
amendments 1-3): **9 PASS, 8 UNKNOWN, 0 FAIL of 17**. That stays the headline. This follow-up can only add,
next to a program that was UNKNOWN, "proved in follow-up 1 (7.5 h limit)", or report a FAIL. It never
replaces a counted verdict, and a program that stays UNKNOWN here is reported as such.

## The 8 programs, and why each was UNKNOWN in the counted run

| program | counted run: how far it got | why not proved |
|---|---|---|
| pdm_mic | BMC to 96 passed; induction at 96 failed (183 s) on `claim_opp_oe` + `h_e0_oe_mask`; 11 helpers dropped as not inductive | induction not closed at 96 (end of ladder), 9 min of 300 used |
| prbs_tx | induction at 96 failed (877 s) on `claim_opp_pos`; 5 dropped | induction not closed at 96, 19 min used |
| reflex | induction at 96 failed (239 s) on `claim_opp_pos`; 4 dropped | induction not closed at 96, 19 min used |
| spi_fast | induction at 96 failed (149 s) on `claim_opp_pos`; 6 dropped | induction not closed at 96, 11 min used |
| spi_master | induction at 96 failed (359 s) on `claim_opp_pos`; 10 dropped | induction not closed at 96, 34 min used |
| vga_sync | induction at 96 failed (664 s) on `claim_opp_pos` + `h_e0_out_mask`; 54 dropped | induction not closed at 96, 65 min used |
| vga_plasma | induction at 48 failed after 5 more helper drops (46 dropped); induction at 96 ran out of its 30 min | solver step timeout at 96 |
| vga_pixels | induction at 48 failed (57 dropped); induction at 96 ran out of its 30 min; claim-only BMC ran out of its 40 min (depth 91 clocks) | solver step timeouts at 96 |

In every case the claim-only BMC found no counterexample. Six of the eight stopped because the ladder ends
at 96 half clocks, not because of the 300-minute limit; the two vga engine-1 programs stopped on the
30-minute limit of one induction step.

## What changes (and only this)

Three limits, all through mechanisms `run.py` already has; `run.py`, `gen.py`, `jobs.py` and `src/` are
byte-identical to the counted run's commit `6ad9b957`:

1. **Per-program time limit**: 450 minutes (7.5 h) of `run.py` instead of 300 (`--budget-min 450`). The
   20 minutes for the reachability cover are kept inside it, as before.
2. **One induction step**: at most 120 minutes instead of 30 (`run.py`'s module constant `IND_MIN`, set to
   120 by the launcher before `main()`; the file is not edited).
3. **Ladder**: 6, 12, 24, 48, 96, **192, 384** half clocks instead of ending at 96 (`run.py`'s
   `NIALL_LADDER` environment variable). Depths 6-96 run exactly as in the counted run, from no helpers
   dropped, so each program replays the counted run's ladder first.

Nothing else changes: the same generated harness, the same claim (`claim_*`), the same helper rule
(dropped from reset, and from k = 12 on dropped as not inductive when every claim holds), the same
80-helper cap, the same claim-only BMC (40 min, host script + 66 clocks) and cover (20 min), the same
tools.

**Same harness.** The generator at this commit reproduces, byte for byte, the counted run's starting
harness (`h0.v`, no helper dropped) and its final harness (with that run's dropped helpers) for all 8
(checked 12 Dec on the Mac, generation only, no solver). The launcher checks the starting harness's sha256
against this list before any solver step, and stops the program as ERROR (not a verdict, not a run) if it
differs:

| program | starting harness `h0.v` sha256 (= counted run's) | counted run's final harness sha256 |
|---|---|---|
| pdm_mic | e6de717cfb95003990c93fb60b49359ea3899c3b56649c58fe42587d9161dfb9 | a7f7a68f86c41b4ed054b01e2cb711718c7e4f4f4c822a57b29e41c2785f2df6 |
| prbs_tx | bea553a7627b2eb8133a45b87292c38c7129cc96a3e2cd1f49c190317a6d8d30 | 12e21a5277d5491d87ab57e87db7709b0c088b37b121e57a66ea58fa77a26110 |
| reflex | 40d7a1a1e05f22913cd1166c55277b942c10b2991decbb8aa368d3b5b390f624 | cb376e37ce0c81fbe1fffa3eb1382d2217ab25ca1ae24b4fc591e2942583f6b5 |
| spi_fast | 6f10cc1bd5299c27c8c298cf7434e2e6e3193e9ca26cb30ab51318cab85a4e01 | a556c10a38bbcb7590a5d03333c44b581973c4bef5102fb1a01d6a18371cd4c3 |
| spi_master | f69955b50023f41189b1e44a451047ef0ba5ef72fe4ea3f523b3d4396dba3a02 | bed6cf21bb79c616e015b135965e080aff02bcb96a8f1a1b35ee53b24081e0eb |
| vga_sync | aea5f27c3d60ce0f88f60ef812f7a2606a5f68f3205f00f93a71306791f19c5e | e9636c80d5f7293bd5e1bca7d6cbb285d6d020d47ac5547c90a9be046446fa34 |
| vga_pixels | 67f988c68d7be0870d40b179a1b271fd36b0e9490123acee002a922e2121d8a9 | 860edbf7ee4b7883e0569c19bf109a0f093fcade25dd68ae77ca9e447381ba01 |
| vga_plasma | f9f816278edb2eabbbdc9b69ef3afaf476ced7137768169093700d9fc8548576 | b72ecb7d1c2b99d2d571515a70bdaa279c83f9ed8758d2e64fc0304459293618 |

Whether the follow-up's ladder passes through the counted run's final harness at k = 96 is reported (it
should for the six that were not stopped by a timeout; the solver is deterministic with the same tools).

**Same RTL.** `src/` must equal tag `v5-final` (`f730c7fc`); the launcher checks it and stops if not.

**Same tools.** OSS CAD Suite release 2026-12-11 (Yosys 0.71+234, git sha1 0cf34cb68; Yices 2.8.0), the
release the counted run downloaded; the launcher prints and checks the Yosys version.

## Where it runs

On the owner's PC (AMD Ryzen, 14 cores, 23 GB RAM, WSL2 Ubuntu 24.04, Docker container `ubuntu:24.04`),
through the private repo's self-hosted runners, not on GitHub-hosted machines. The 8 programs run as 4
pairs (2 programs at a time per runner, 2 runners), each pair in a container capped at 10 GB of memory:
vga_pixels + pdm_mic, vga_plasma + spi_fast, vga_sync + reflex, spi_master + prbs_tx. Peak memory is
recorded per program. The machine differs from the counted run's (GitHub ubuntu-24.04, 4 cores, 16 GB);
solver results do not depend on it, solver seconds do.

## Verdicts

Exactly as `RULES.md` ("Verdicts", with amendments 1-3), with the limits above:

- **PASS**: for some k in the ladder, BMC from reset to depth k with every remaining assertion passes and
  k-induction at depth k passes. Reported as "proved in follow-up 1 (7.5 h limit, k = ...)".
- **FAIL**: a BMC from reset violates a `claim_*` assertion (or any assertion not named `h_*`). Published as
  it falls, with its trace, whatever it does to the story; never rerun.
- **UNKNOWN (not proved)**: neither within the limits (induction does not close at 384, a step runs out of
  time, more than 80 helpers dropped, or the 7.5 h limit is reached), then the same claim-only BMC. A
  program whose solver is killed by the 10 GB memory cap, or whose job is killed by its timeout, is UNKNOWN
  for this follow-up (with the reason), not rerun.
- **ERROR** before any solver step (checkout, tools, harness sha256 or `src/` mismatch, runner lost): not a
  run; it may be dispatched again, and the errored attempt is listed.

## Which run counts

This follow-up runs once. Its first run that reaches a verdict for all 8 programs (workflow
`ni-followup.yaml` in the private build repo, dispatched with this branch's commit) is the result; per
program, the first verdict reached is the result. Run ID, every verdict, k, solver and wall seconds, peak
memory, dropped helpers and harness sha256 go in `FOLLOWUP-1-results.md` with the artefacts, whatever they
are. The write-up is changed only with the owner's say-so, and only to add follow-up wording beside the
counted 9 of 17.
