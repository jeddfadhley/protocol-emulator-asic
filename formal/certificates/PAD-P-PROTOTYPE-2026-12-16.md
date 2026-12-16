# Prototype, not counted: a checked certificate for pad theorem P (16 December 2026)

Run after the Theorem T counted run, on the same Mac and tools (`PRENOTE-2026-12-16.md`). Not
pre-registered, so it is not a result of record. It is here so the next step can be planned on
facts: does the flow scale from one engine to the whole three-engine chip at its pads?

## What was run

Pad theorem P as `NI_PAD_ONLY=P formal/ni_pad.sh` builds it: two whole chips (`tt_xh`, the
half-clock model), `ni_pad.v` with `-DNI_HALF`, on this branch's `src/` (commit 3ed88b9d for
`src/` and `formal/ni_pad*`). The netlists came from `NI_PAD_ONLY=none formal/ni_pad.sh`, then the
same Yosys passes as `export_aig.sh`:

```
read_verilog -formal build/tt_xh.v
read_verilog -formal -I. -Ibuild -DNI_HALF -DNI_XH ni_pad_lib.v ni_pad.v
prep -top ni_pad; flatten; async2sync; chformal -assume -early; chformal -cover -remove; opt_clean
formalff -clk2ff -ff2anyinit; setundef -undriven -anyseq; memory_map; opt -fast; techmap; opt -fast
dffunmap; abc -g AND; opt_clean; aigmap; opt_clean; write_aiger -zinit model.aig
```

Then `merge_bads.py`, rIC3 `kind`, and `check_cert.sh` against the unmerged model.

## Outcome

| Step | Result |
|---|---|
| AIGER | 3,751 latches, 5,191 inputs, 88,979 AND gates, 67 properties, 5 constraints (SHA-256 `7439883d…5fb2e43`) |
| rIC3 1.5.2 `kind` | `UNSAT(p0)` at bound 4, about 70 s; witness 10.3 MB (SHA-256 `711f0967…7c06864`) |
| Certifaiger | accepts; 9 of 9 queries UNSAT |
| cake_lpr | 9 of 9 `s VERIFIED UNSAT` (lrat_isa and lrat-trim agree) |
| Hardest query | Inductive: CaDiCaL 777 s, LRAT proof 476 MB, cake_lpr 24 s |
| Total check | about 15 minutes |

The SMT run of record proves P by k-induction at depth 8 (half clocks); rIC3 closed it at 4.
Not a conflict: an argument at depth 4 also holds at 8.

## What is missing before this could count

- No covers and no controls were run in this flow. The pad family's 48 controls
  (`formal/ni_pad_sanity.sh`) use mutated copies and focus defines; they would need the same
  treatment as Theorem T's 40.
- P is one of five pad results (P, C, UART, the footprint and pin-path lemmas), and the half-clock
  model `tt_xh` is itself justified by a separate BMC check (`xh`) that a certificate does not
  cover.
- The witness is too large to commit comfortably (10 MB); a counted run would publish hashes and
  keep the files in the run's artefacts.
- No pre-registration. One would be written first, with these numbers as the prototype.
