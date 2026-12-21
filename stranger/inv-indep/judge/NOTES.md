# How the judge uses one record

I use the Host and Judging sections of the two sheets for the hand-in
rules. I use the timing descriptions to check whether the recorded
intervals can fit, and JUDGE-RECORD.md for the evidence and verdicts.
Quoted text below identifies the source of each check. Limits are inclusive.

## Verdict and evidence

- JUDGE-RECORD.md, Receive records, says “if the two decoders do not both
  decode exactly `messages` from `signal` with no problem, the test is not
  valid, whatever the hand-in returned.” For a record identified as RX,
  missing or malformed target messages, an unusable signal, or failure of
  either decoder to establish this proof gives **NO VALID TEST**. This
  takes precedence even with independent failures such as a timeout or
  wrong return. A TX capture is the hand-in's output, so the corresponding
  faults give **FAIL**.
- JUDGE-RECORD.md, What to write, says “everything else that is not a pass
  is ‘FAIL’” and “`why` lists every reason for a verdict that is not PASS
  (empty for PASS).” An unknown direction cannot establish an RX case.
  Other record defects, including a test size outside the specified range
  with a proven signal, give **FAIL**. I collect independent reasons,
  including each event, each computable excess and both decoder results.
  I skip dependent checks when their inputs are unavailable. For example,
  I cannot compute a total RX budget from missing payload sizes.
- JUDGE-RECORD.md calls the input “the parsed JSON object” and labels the
  common table “Fields in every record.” I require all common fields and
  the fields in the appropriate direction table, with the documented
  nesting. Extra fields have no specified meaning and are ignored.
  `format` must be integer 1, `direction` must be `tx` or `rx`, and `handin`,
  `protocol` and `bench` must be nonblank strings. There is no whitelist
  of names or benches. Counts are nonnegative integers. Booleans,
  floats, numeric strings and missing values cannot stand in for counts.
  Zero accesses and zero payload bits are possible.
- JUDGE-RECORD.md says “`verdict` must not raise on any record and must
  not change it.” Validation only reads the record. The decoders receive
  separate new lists of integers, never the record. Unexpected validation
  exceptions become reasons for rejection.

## Test messages and wire evidence

- SEND Judging says “A test of 8 to 16 messages that you do not know,
  drawn over the spec's whole range.” RECEIVE Judging adds “sent with
  timing you do not know (inside the tolerances).” I require a list of
  8 through 16 messages. The sheets specify no uniqueness or distribution
  test for one draw. The bench supplies the targets, timing and payload
  sizes. Neither a random seed nor the programmer's prior knowledge is
  recorded.
- SEND Judging requires “both decode exactly those messages, in order,
  and both report no error.” RECEIVE Judging requires that “`receive()`
  returns exactly those messages, in order, under the host rule.” I use
  exact JSON structure for targets, decoded lists and returns. List
  lengths, order and duplicates matter. Object keys and values must
  match, with key order immaterial. I distinguish integers, finite floats,
  booleans, strings and null, including inside nested messages, to avoid
  Python accepting e.g. `true` for `1`. I do no protocol-specific coercion.
- JUDGE-RECORD.md describes “the sample `value` (bit k = wire k) repeated
  `count` times, in order” and says “the counts sum to N.” Both wire
  counts must be positive integers and agree. I require a positive
  integer length and a list of two-element lists with a nonnegative
  integer value fitting the width and a positive integer count. A run
  represents at least one sample, and an empty waveform cannot evidence
  a transmission. Adjacent equal runs are fine because they expand to
  the same samples. I validate the sum before expansion. A missing or
  malformed outer `wires` field fails the record, but a self-contained
  RX signal can still be decoded. Conflicting valid widths leave the
  signal ambiguous and prevent proof.
- SEND Judging calls for “two strict decoders of this spec, written
  independently by two different people from the text below.” The RX
  proof also requires both decoders. I require two distinct files,
  including checking for aliases of one file. Authorship is the
  organiser's responsibility. Different files can contain identical
  code, as in the practice pair.
- JUDGE-RECORD.md says “Load them by path. A decoder that raises rejects.”
  I use the supplied paths (relative paths use the working directory)
  and execute each file afresh. These are trusted organiser Python
  modules. Execution is in process, with no sandbox or decoder timeout.
  Missing files, import or call errors, including `SystemExit`, or an
  unusable result reject that decoder. I still try the other decoder
  when the waveform can be expanded.
- The record contract specifies `decode(samples) -> (messages, problems)`
  and “a decoder accepts a capture when `problems` is empty.” I accept
  a two-item tuple or list and require a problems collection of length
  zero. A false scalar such as `None` supplies no collection. Each decoder
  gets the entire expanded waveform, one integer per clock. This uses
  memory proportional to the waveform length. If expansion raises, the
  decoder cannot establish acceptance. I report
  disagreement even if problems were also reported. There is no generic
  timing tolerance, idle constant, encoder API or message schema in the
  decoder contract. I rely on the two strict decoders for protocol
  details, including wire levels, checks and edge timing. I never trim,
  retime or regenerate samples.

## Events and host evidence

- SEND Host says “No writes to PIN_OUT, PIN_OE, PIN_SET, PIN_CLR,
  PIN_LATE or an engine's PINMAP or PINCFG in `send()` or `finish()`.”
  RECEIVE Host also says “no read of PIN_IN” and forbids the same writes
  during `receive()`. RECEIVE Chip and pins says “The chip only listens.”
  JUDGE-RECORD.md defines `bench_events` as “one for each thing the bench
  saw that the task sheet forbids outright or that stopped the run.”
  Only an empty list clears this check. All strings count, including
  unfamiliar events and early stops. Malformed entries also fail.
- SEND Host says “The host gives the message's values only” and “The
  signalling (bits, symbols, their timing), framing and checks must come
  from the firmware”. RECEIVE Host says “Finding edges, recovering bits
  and timing, framing and checks happen in the firmware.” Both exclude
  a “pass with host help”. The record exposes events, counts and results,
  with no source code, access data or computation trace. I reject any
  reported violation and enforce every access limit. I cannot infer
  unreported host computations, setup knowledge or firmware internals
  from these observations. I assume the bench follows the specified
  call interfaces and reports its violations.
- JUDGE-RECORD.md defines `payload_bits` as “the payload bits of each
  message, in order (as the spec counts them)”. I require one count per
  target and use these authoritative counts. The only required decoder
  function is `decode`. I compute each allowance as
  `(bits + 7) // 8 + 4`, preserving exact integer rounding.

## Send

- SEND Host says “`send(bench, msg)` ... called once per message, in
  order” and specifies “optionally, `async finish(bench)`.”
  JUDGE-RECORD.md specifies “k from 0, in message order”. I require
  exactly `send #0` through `send #<last index>` in order, optionally
  followed by a single `finish`. Omission of finish is allowed because
  there is no flag for its implementation. Missing, duplicate, reordered
  and extra calls fail. Every entry needs its own name and write count.
- SEND Host says “During `send()` every host write counts one word” with
  “at most ceil(payload bits / 8) + 4 words per message” and
  “`finish()` may use 4.” I compare each named call against its own
  allowance. No unused words carry over. There is no TX read budget.
- SEND Host says “The whole run must end within 16,000,000 clocks.”
  I check `clocks`, including setup. SEND Chip and pins says the capture
  “starts on the clock `setup()` returns (every wire must already show
  its idle level then) and ends 100,000 clocks (2 ms) after `finish()`
  (or the last `send()`) returns.” Hence the capture must fit in the
  run and include at least 100,000 clocks. A capture longer than the
  entire allowed run is rejected before expansion. The final call's
  return clock is absent. Transmission may continue after that return,
  so I impose no 100,000-clock idle suffix. The record cannot reveal a
  change to idle padding that still fits these bounds and passes both
  decoders.

## Receive

- RECEIVE Host says “`receive()` returns the k messages, in order, as
  a list in the JSON form of the spec's ‘Message’ section”. I check the
  returned list independently of signal proof. A null return, a missing
  field or a different result fails even with a perfect played signal.
- RECEIVE Host specifies “W = the sum over the messages of ceil(payload
  bits / 8) + 4” and “at most 4 W + 64 host reads (every read counts,
  status polls too) and at most W + 16 host writes”. I sum the individual
  allowances, including four words for **each** message. Both totals
  must fit independently.
- RECEIVE Host gives setup “at most 2,000,000 clocks”, says “The signal
  starts 2,000 clocks after `setup()` returns and plays, one sample per
  clock, while `receive()` runs”, and requires return “at most 2,000,000
  clocks after the signal ends.” Thus `clocks - signal.length - 2000`
  must be between 0 and 4,000,000. The record has no separate setup and
  return timestamps. I rely on the bench's clock-limit events for the
  individual deadlines. I apply no SEND clock ceiling to RX.

Both Judging sections say “It is then rerun on the chip's RTL with every
host access over SPI (about 220 clocks each), the pins compared with the
model on every clock.” The record represents a single run, with no
paired trace. I judge each bench by the same rules. I cannot verify a
later rerun here or turn “about 220” into an exact clock charge.

## Reproduction

Run `python3 -B -m unittest discover -s stranger/judge -v` from the
workspace root. Tests use the bundled decoder paths in place of checkout
specific absolute paths, damage copies of the practice records, and
create temporary decoder files under the test directory.
