# Invented protocols on the gate-level netlist: results

Run on 20 December 2026 under [INVENTED-GATELEVEL-PREREG.md](INVENTED-GATELEVEL-PREREG.md).

**60 of 60 hand-ins pass on the signed-off layout's gates, 180 of 180 runs.** That was the
prediction. The delays are cell delays only, with no wire delays.

| | Result |
|---|---|
| Hand-ins that pass at all three corners | 60 of 60 (30 by Claude agents, 30 by GPT agents) |
| Runs at typ, slow and fast | 60, 60 and 60 of 60 |
| Clocks compared with the model | 39,555,246 |
| Harness faults, repeated runs, deviations | none |

Each run had to do three things: satisfy both of the round's decoders, match the model's pins on every
clock, and match the RTL's pins and host reads exactly.

## What this does not change

- The round's grades stand: Claude 27 of 30, GPT 23 of 30, and ten passes with host help
  ([INVENTED-RESULTS.md](INVENTED-RESULTS.md)). Those ten are among the 60 here, with the same host help.
- A full pass was expected. The layout was already proved equal to the RTL
  ([layout-eq.md](../docs/layout-eq.md)), and these programs had passed on the RTL.

## Limits

- Simulation, not silicon. No wire delays and no setup or hold checks in these runs.
- The memories run as untimed models. One clock, 50 MHz, and the round's own messages.
- The organiser wrote the harness and judged the result.

## Order of events

| Step | When (UTC, 20 Dec) |
|---|---|
| Rules and harness committed, `7aa114a9` | 02:18:55 |
| Pushed to a private repository | by 02:19:43 |
| Run started | 02:19:53 |
| Run finished | by 09:24:15 |
| Published here, with the sealing commit in this repository's history | later the same day |

**The seal was private until the result was known.** An outside reader has only my word, and the private
repository's record, that the rules came first. The earlier rounds published their rules before the run.

## Records

[Table of all 60](results-invented-gl/TABLE.md) ·
[every result line](results-invented-gl/results.jsonl) ·
[run log](results-invented-gl/run.log) ·
[seal record](results-invented-gl/SEAL.txt) ·
[input hashes](results-invented-gl/INPUTS.sha256) ·
[logs, records and pin traces](results-invented-gl/runs)

The netlist and delay files are too large to keep here. Their hashes are in the list, and they come from
gds run [48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016).
