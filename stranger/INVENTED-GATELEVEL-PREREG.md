# Invented protocols on the gate-level netlist: pre-registration

Sealed on 20 December 2026 in the private repository `jeddfadhley/pemu-builds`, branch `inv-gatelevel`,
before any counted run. The seal is the commit that adds this file. Its hash, its commit time and the
time of the push are in `SEAL.txt` beside the results. The seal is not public, so an outside reader has
only our word and the private repository's record for the order of events. Later changes go in
`stranger/INVENTED-GATELEVEL-DEVIATIONS.md`, never here.

No invented hand-in had run on the gates when this was written.

## Question

The 60 hand-ins of the invented round passed on the Python model and on the RTL
(`stranger/INVENTED-RESULTS.md`, `stranger/results-invented/rtl-verdicts.txt`). Do the same hand-ins
put the same signals on the pins of the signed-off netlist, with its cell delays, at all three corners?

## What runs

All 60 hand-ins, at three corners: **180 gate-level runs**. There is no draw and nothing is left out,
including the hand-ins graded "pass with host help". Their grade does not change here.

| Item | Value |
|---|---|
| Hand-in | `stranger/<id>-inv-<vendor>/`, as committed on 15 December |
| Messages and timing | the round's own seed (`stranger/invented/beacon-seed.txt`), as in the RTL record |
| Netlist | gds run 48342849016 (05ab6850), sha256 `3b48a100...b6732b` |
| Delays | that run's SDF, cell delays only, at typ (1.20 V, 25 C), slow (1.08 V, 125 C) and fast (1.32 V, -40 C) |
| Clock | 20 ns (50 MHz) |
| Simulator | Icarus 12.0, cocotb 2.0.1, on the owner's Mac |
| Harness | `test/wire_gl.py` and `test/test_wire_gl.py` at the seal commit; the driver checks every input hash |

```sh
python3 test/wire_gl.py --in IN --prereg stranger/INVENTED-GATELEVEL-PREREG.md --out OUT -j 3 --all
```

Order: the hand-ins sorted by `sha256("inv-gatelevel:<hand-in>")`, so an early stop does not favour a
family, a direction or a vendor. Each hand-in runs on the RTL, then at typ, slow and fast. The RTL step
records the bus operations. It is a harness check, not a result.

## Pass

A run (one hand-in, one corner) passes when all of these hold:

1. Both of the round's decoders return the exact messages, and the host rule holds
   (`stranger/invented/invjudge.py`, unchanged). For receive, `receive()` returns the exact messages.
2. On every clock the netlist's output pins and enables equal the model's. The model replays the RTL
   step's bus operations.
3. The pin trace equals the RTL step's clock for clock and has the same length.
4. Every byte the host read over SPI equals the RTL step's.
5. The simulation ended normally with a complete record, no SDF error or warning, and output delays
   above zero.

A hand-in passes when it passes at all three corners. An X on an output pin after reset is a fail.

## Prediction

**180 of 180 runs and 60 of 60 hand-ins. Any fail is a miss.** The reasons: these hand-ins already match
the model on the RTL, the layout is proved equal to the RTL (`docs/layout-eq.md`), and 73 of our own
programs match the model on this netlist (68 at typ only, 5 at all three corners).

So a full pass is weak news about the chip. What it adds is direct: programs written by others, for
protocols made after the freeze, run on the final netlist with cell delays.

## Harness faults

A harness fault is one of these, and nothing else:

- the RTL step does not pass, or does not give the published clock count and read count;
- a simulation stops before its end (a kill, a crash, a full disk, no memory);
- a simulation reaches the 3-hour limit (about 10 minutes is expected);
- an SDF error or warning, or a record that contradicts itself.

A faulted run is tried again with nothing changed, up to 3 attempts in all. A run cut off because the
driver or the Mac stopped is started again and does not use up an attempt. After 3 faults the run is
**no result**: it is reported by name, it is not a pass, and its hand-in does not pass. A run that
reached the time limit is named as such, because the chip could be the cause.

A decoder fail, a pin difference, a read difference or an X, after a good RTL step, is a **result**. It
is never a fault and is never run again. A finished run never runs again.

If the harness itself must change, the fix is committed first and all 180 runs start again in a new
folder. The first set is kept and reported.

## If the run is not complete

The runs take many hours and may stop early. Until all 180 have finished, every statement gives both
numbers: "x of y finished gate-level runs pass; y of 180 finished". Hand-ins count only with all three
corners finished. Unfinished runs are listed. They are never called passes, and "60 of 60" is not used.
The run may be resumed at any time from the same commit. Stopping early is allowed only for a reason
that does not depend on the results (machine, disk, time), and that reason is stated.

## If something fails

- The hand-in, corner, clock and pins go first in the results page, and the count is quoted wherever
  the round's gate-level result is quoted.
- The raw files are kept as they are. Diagnosis is a separate section and does not change the verdict.
- If the cause is the chip, every claim it touches is corrected.

## What is published

The owner decides whether and when anything is made public. If any of it is, all of it is: this file,
the seal record, every result line, record, pin trace and log, the faults and the deviations. A full
pass is not published without its faults, and a fail is not dropped.

## Limits

- **Cell delays only.** No wire delays, and no setup or hold checks. Those rest on static timing.
- The SRAM macros run as their behavioural model, without timing.
- One clock (50 MHz) and one seed, the round's own. It tests the netlist, not new messages.
- Simulation, not silicon. The pad ring is outside the netlist.
- The model gets the RTL step's bus operations, so check 2 is not independent of the RTL. The decoders'
  verdict (check 1) is.
- The same organiser wrote the harness and judges the result.

## Before the seal (not counted)

The harness ran the organiser's example hand-ins `xuart-tx` and `xuart-rx` (`stranger/invented/example`,
the original round's harness check) at the three corners. All 6 runs passed, and the RTL steps gave the
original CI run's clock and read counts (148,359 and 160; 81,290 and 172). A model pin flipped at clock
3000 was caught at clock 3000.

The same examples also tested the driver: a time limit, a killed simulator and a full disk each gave a
fault and no pass; after the driver was killed, the cut-off run started again and finished runs did not.
