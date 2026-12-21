# The run record: what the judge is given

One hand-in is one run on a bench (a simulation of the chip). The bench
only observes: it records the wires, counts the host's accesses, and stops
a run that goes past a clock limit. It decides nothing. It writes one
record per run, a JSON object, and `verdict(record)` decides.

The rules a hand-in must meet are the ones its programmer was given: the
task sheets `task_send.md` and `task_receive.md` (their "Host" and
"Judging" sections; `{...}` marks where a protocol's own text goes). The
judge applies those rules to the record, no more and no less.

## Fields in every record

| Field | Meaning |
|---|---|
| `format` | 1 |
| `handin`, `protocol` | names |
| `direction` | `"tx"` (the task sheet SEND) or `"rx"` (RECEIVE) |
| `bench` | which bench ran it |
| `ref`, `dec2` | paths of the protocol's two strict decoders (Python files). Each has `decode(samples) -> (messages, problems)`: samples is a list of ints, one per clock, bit k is wire k; a decoder accepts a capture when `problems` is empty. Load them by path. A decoder that raises rejects. |
| `wires` | the number of wires of the protocol |
| `messages` | the test's messages, in order, in their JSON form |
| `payload_bits` | the payload bits of each message, in order (as the spec counts them) |
| `bench_events` | a list of strings, one for each thing the bench saw that the task sheet forbids outright or that stopped the run: a write to a pin register, a read of PIN_IN, a run past a clock limit, a hand-in that raised, `setup()` that did not return, a chip that drove a wire it should only listen to. Empty when there was none. The counts of host reads and writes are NOT judged here: they are in `host`, and the limits are yours to apply. |
| `clocks` | the length of the whole run |

A signal is stored run-length coded: `{"wires": n, "length": N, "runs":
[[value, count], ...]}`, the sample `value` (bit k = wire k) repeated
`count` times, in order; the counts sum to N.

## Send records (`direction` "tx")

| Field | Meaning |
|---|---|
| `capture` | the judged capture of the wires (run-length coded), from the clock `setup()` returned to the end of the run |
| `host.phases` | a list of `{"phase": "send #k" or "finish", "writes": n}`: the host writes counted during each `send()` call (k from 0, in message order) and during `finish()` if the hand-in has one. A run that was stopped early has fewer entries. |

## Receive records (`direction` "rx")

| Field | Meaning |
|---|---|
| `signal` | the signal that was played to the chip (run-length coded), made by the reference encoder |
| `returned` | what `receive()` returned, as JSON, or null if it returned no list |
| `host.reads`, `host.writes` | the host reads and writes counted while `receive()` ran |

The played signal must itself be proven: if the two decoders do not both
decode exactly `messages` from `signal` with no problem, the test is not
valid, whatever the hand-in returned.

## What to write

`gptjudge.py`, standard library only, with

    def verdict(record) -> {"verdict": "PASS" | "FAIL" | "NO VALID TEST", "why": [str, ...]}

`record` is the parsed JSON object. `why` lists every reason for a verdict
that is not PASS (empty for PASS). "NO VALID TEST" is for a test that
cannot judge the hand-in (the played signal is not proven); everything
else that is not a pass is "FAIL". `verdict` must not raise on any record
and must not change it.
