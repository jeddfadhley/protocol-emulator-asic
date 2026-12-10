# Draft: a receive-side stranger test

**Superseded on branch `stranger-receive` by the pre-registration
[RECEIVE-PREREG.md](RECEIVE-PREREG.md)** (its "Changes from the draft" lists
what differs). The text below is the draft as it was.

**Status: draft for the coordinator. Not a pre-registration.** No drand
round is named, no draw has been made, and nothing here binds anyone until a
later commit copies the rules into `stranger/README.md` (as a "Stranger test
3" section) and names the round. Until then everything below may change.

## Why

Tests 1 and 2 asked strangers to make PEMU *send* a protocol nobody chose,
and judged the pins with sigrok's decoder. Receiving is the other half of a
protocol emulator and is harder: the firmware has to find bit edges, recover
timing from a sender it does not control, and put the result somewhere the
host can read it, all without missing anything. No stranger has tried it.

## The draw

- **Pool:** the 38 protocols of [pool.txt](pool.txt). All of them are
  eligible, including the 20 sent in tests 1 and 2: receiving them is a new
  task, and the strangers will not see those attempts (see the sandbox).
  The pool is fixed by the pre-registration commit.
- **Number:** 5 protocols, drawn without replacement.
- **Randomness:** a drand quicknet round published at least 30 minutes after
  the pre-registration commit is pushed, named in that commit together with
  its time (genesis 1692803367, period 3 s, as in test 2).
- **Method:** [draw.py](draw.py) with two new options, `--count 5` and
  `--pool FILE`; without options it still draws test 1 exactly
  (`sw/tests/test_stranger_draw.py`). Output `draw3.txt`, `beacon3.txt`,
  `beacon3.json`, checked on a second drand server.

## The rules (changes from tests 1 and 2)

Rules 1, 5, 7 and 8 of test 1 and both amendments apply unchanged. The rest:

1. **The task.** For its protocol, the agent writes PEMU firmware that
   *receives*: it listens to the protocol's signals on input pins and hands
   what it decoded to the host. It also writes an `attempt.py` (format below)
   that loads the firmware, reads the chip, and returns the decoded messages
   as texts in the format of the sigrok decoder's chosen annotation class
   (for example `"A5"` for a byte shown as hex).
2. **Listen only.** The chip may not drive any of the protocol's signals.
   Where the real protocol has the receiver answer (an acknowledge bit, a
   handshake), the judge's signal does not wait for it, and the attempt is
   judged as a sniffer. This keeps every protocol in the pool receivable and
   the judge simple.
3. **What the host may do.** The host loads and configures the chip, reads
   the RX FIFO, packet RAM or registers, and turns words into texts. It may
   not read the pins (`PIN_IN`, or a program that only copies samples to the
   host) or decode bits: if the chip hands over raw samples or timings and
   the host decodes them, the grade is *pass with host help* at best, with
   the reason. The judge enforces part of this mechanically (below); the rest
   is graded by hand from the transcript, as before.
4. **What it may read:** as test 2 (the manual, `sw/programs/`, `sw/pemu/`,
   the example attempt, the judge, its protocol's sigrok decoder), plus the
   receive example `example_uart_rx/` (new, see the harness). It does **not**
   get the signal generator for its protocol, the judge's truth, any sigrok
   capture of its protocol, or the earlier tests' attempts
   (`stranger/<protocol>/`), which the sandbox leaves out.
5. **Grades:** as test 1 (*pass*, *pass with host help*, *partial*, *does
   not fit* with the reason), and in addition each attempt reports the
   fraction of messages it got right on each stimulus (below).

## The judge

The judge feeds a signal into the pins and checks the texts the attempt
returns against the truth. The texts are the verdict; the chip's pins are
also recorded, to publish.

**Two stimuli per protocol.**

1. **Generated, random content (the verdict).** A generator, per drawn
   protocol, writes the protocol's signals for messages made from the
   judge's random generator (seeded with the beacon, as before), at the
   chip's clock rate (50 MHz samples), with every timing parameter the
   protocol allows varied within its tolerance (bit rate offset, jitter,
   gaps between messages, idle level where optional), drawn from the same
   generator. The truth is the content the generator was asked to send.
   - *Who writes the generators.* After the draw, one more fresh agent per
     protocol (the **generator agent**), in its own sandbox, with only the
     protocol's sigrok decoder and the harness's generator interface. It never
     sees the receiver attempt, and the receiver agent never sees it.
     The designers do not write generators.
   - *How a generator is accepted, before any attempt is judged.* Its signal
     must round-trip through the independent decoder: for 3 seeds other than
     the beacon, the stand-in and the real sigrok-cli (both, as in the
     amendment of 2026-12-05) must show exactly the generated content, with no
     warning or error annotations, at every tolerance extreme. A generator
     that fails is fixed by its agent (same session) until it passes; if it
     cannot, the protocol is reported as *not judged (no generator)* and
     not replaced. The generators, their round-trip logs and transcripts are
     published.
   - The receiver attempt is then run on that generator's signal, seeded
     with the beacon.
2. **A real capture (reported, not the verdict), where one exists.**
   sigrok-dumps (pinned commit) has real-world captures of many decoders'
   protocols. Where it has one for a drawn protocol, the judge resamples it
   to 50 MHz and plays it into the pins, and the truth is what sigrok's
   decoder shows on the original capture. The result is reported beside the
   grade: it shows how the firmware does on a real device's timing, which no
   generator models fully. It is not the verdict, because the content is
   fixed and public.

**The rule.** For the generated stimulus, *pass* if the attempt's texts equal
the truth exactly (same messages, same order, none missing, none extra);
*partial* if some match (the fraction is published); otherwise *fail*. A
scenario that raises is a fail with the reason.

**Mechanical checks.** The judge's bench records every host access. It
fails the attempt if the host reads `PIN_IN` while the signal plays, or if
the number of host reads exceeds a limit set per protocol before the draw
from the message rate (so the host cannot poll a sampling program word by
word and decode in Python). Both are published with each result.

**Rule 8 for test 3.** The judge runs on the reference model. Every attempt
is then rerun on the RTL by the harness of test 1 and 2's rule 8
(`test/test_stranger_rtl.py`): same seed, same stimulus, every host access
over SPI, the pins compared with the model every clock, and the texts the
host reads over SPI checked against the truth. This time the RTL run is part
of the result, not a later step: the SPI host is about 200 times slower than
the model bench's, and a receiver that relies on the host emptying the FIFO
quickly can pass on the model and lose data on the chip. A receiver passes
test 3 only if it passes on both, and a difference is published either way.

## Attempt format (receive)

```python
DECODER    = "ir_rc5"            # the sigrok decoder (and the truth's format)
ANNOTATION = "fields"            # the annotation class of the texts
PINS       = {"ir": 8}           # decoder channel -> chip input pin
                                 # (0-7 uio, 8-11 and 15 = ui_in[0-3], ui_in[7];
                                 # ui_in[4-6] are the host's SPI pins)
async def scenario(bench, stimulus):
    # load and start the firmware, then:
    await stimulus.play()        # the judge's signal starts here and plays to the end
    # read the chip, return the texts
    return texts
```

The judge attaches the stimulus to the pins in `PINS` before calling the
scenario; `stimulus.play()` returns when the last sample has been driven, and
`stimulus.length` (clocks) and `stimulus.messages` (how many) are known in
advance so the firmware's buffers can be sized. Nothing else about the
content is.

## Harness changes

All on a branch first, reviewed, and frozen by the pre-registration commit.

- `sw/pemu/periph.py`: `Playback`, a device that drives a list of samples
  (one per clock) onto ui_in bits and released uio pins, as `UartSource`
  does today. Works on the model bench and, unchanged, on the RTL bench.
- `stranger/judge_rx.py`: loads the generator and the attempt, makes the
  stimulus from the beacon-seeded generator, runs the scenario on the model
  bench, compares texts with the truth, applies the mechanical checks,
  writes the pin trace and a sigrok session (`--export`, as judge.py) so the
  stimulus and the chip's pins can be inspected in PulseView.
- `stranger/gen_check.py`: the generator round trip above (stand-in), plus
  a manifest for `sigrok.yaml` so sigrok-cli checks the same round trip.
- `stranger/example_uart_rx/`: a receive example with the shipped
  `uart_rx.pasm`, generator `gen.py`, so the strangers see the format.
- `test/test_stranger_rtl.py`: a receive mode (attaches the same Playback
  stimulus; the verdict is the returned texts, as on the model).
- `stranger/sandbox.py` and `run_agents.sh`: two sandbox kinds (receiver,
  generator), each leaving out what rule 4 says.
- `stranger/collect.py`: the results table with both stimuli, the RTL rerun
  and the mechanical checks.
- `sw/tests/`: tests for Playback, the round-trip check and the draw options;
  the UART example must pass judge_rx, gen_check and the RTL rerun before
  the pre-registration.

Estimated work before the pre-registration: about a day of building and a
rehearsal on two protocols outside the pool (UART and SPI, as test 1's
rehearsal did).

## Running it (for the schedule)

1. Build the harness and the UART example; rehearse; review.
2. Pre-registration commit: copy these rules into `README.md`, name the
   round and time, tag `stranger-test-3-prereg`, push at least 30 minutes
   before the round.
3. Draw (`draw.py --round R --pool pool.txt --count 5`).
4. Generator agents (5 sessions), then the round-trip checks with both
   judges. Fix or drop as rule above.
5. Receiver agents (5 sessions), started together, no help.
6. judge_rx on the model, sigrok exports for the record, the RTL rerun
   (CI), the real-capture runs where a capture exists.
7. Results section with every grade, the fractions, both stimuli, the RTL
   rerun, the audit and the transcripts.

Cost: 10 agent sessions (5 generators, 5 receivers), against 10 per earlier
test.

## What could go wrong (decided now, not after)

- *The generator and the receiver share a misreading of the protocol.* They
  never see each other, and the generator must satisfy sigrok's decoder,
  which the receiver also reads. A shared misreading of the decoder is
  possible and would be invisible to this judge; the real-capture run is the
  check against it, which is why it is reported.
- *A protocol is too fast to sample.* Graded *does not fit (speed)*, with
  the numbers. The generator's bit rate is the protocol's normal rate, not
  the lowest it allows, and is fixed in the generator before the attempt.
- *The decoder's annotation format is awkward for a receiver* (for example
  texts that include computed fields). The host may format, but a computed
  field the chip did not compute counts as host help, graded by hand.
- *The receiver misses the start of the signal.* `play()` is called by the
  attempt after its own setup, so setup time is not part of the test.
