# Task-sheet review: cross-vendor receive round (phase B)

Reviewer session under XVENDOR-PREREG.md, "Review of task sheets (phase B)",
which follows RECEIVE-PREREG.md, "Examiner failures, task-sheet review, the
seal". A sheet is invalid only for decoder text or a firmware hint that I can
quote. Inputs: `tasks/*/TASK.md`, `decoders/*/`, `tasks/leakscan.txt`,
`tasks/task_template.md` and the two prereg files.

This sandbox holds **one** sheet (`tasks/wiegand/TASK.md`), not the 8 that
RECEIVE-PREREG.md's role table lists for its own round. I reviewed what is
here and did not go looking for more sheets outside the directory.

| decoder | leak | hint | verdict |
|---|---|---|---|
| wiegand | none. The leak scan finds only `Bits`/`bits`: these are the decoder's annotation-row label (`('bits', 'Bits', (0,))`), but here they are just the protocol's word, e.g. l.27 "Payload bits of one message", l.31 "Bits go first to last". The sheet does not use the decoder's output format `'%d bits %s'` / `'%d bits'`. It does not use the state texts `data`/`invalid` ("idle" on l.15, 33, 41 and 43 is the line state, as in the spec). It does not use the option ids `active`/`bitwidth_ms` (l.16 "Active-low pulses" is the SIA signal polarity, not the option), and it has no code. The message format (l.18-19: `str` of `'0'`/`'1'` in the order sent) holds the same bits as the decoder's `accum_bits`, but that is simply the bits on the wire, which the template asks the sheet to define. The sheet does not copy the decoder's text. | none. The sheet has no code, assembly or register/engine recipe. l.41-42 "idle for longer than 20 ms after a falling edge means the frame has ended" defines where a message ends for this test: the spec gives no value, the bound comes from the 20 ms Tpi maximum on l.37, and the gaps the test uses (40-60 ms) are stated. It is a fact about the signal, not a way to build the receiver. l.12-13 (why the clock is 5 MHz) is a reason for a setting. l.25-26 "do not check parity or interpret formats" defines the message. The "finding edges, recovering bits and timing" sentence (l.55-56) is the template's standard Host paragraph, word for word. | valid |

## Invalid sheets

None.

## Notes on judgement calls

- **"Bits" in the leak scan.** Every Wiegand description uses "bits" (the SIA
  standard's "26-Bit ... Format"), so it is protocol vocabulary. The test I
  applied: is a decoder *format* or *label* used as a label? `N bits <string>`
  never appears in the sheet.
- **The 20 ms end-of-frame rule.** This was the closest call. A receiver needs
  some way to tell where a frame ends. Without it, "One message" would be
  undefined, because Wiegand has no length or stop field (l.31-32). The
  examiner says the spec has no value and takes the bound from the spec's own
  longest Tpi. That makes it a fact needed to define the message, like a
  setting, not a recipe. The decoder ends a frame differently (a
  `bitwidth_ms` timeout, 4 ms by default), so the rule was not copied from the
  decoder either.
- **Things I checked that do not affect validity.** The example on l.19-20
  matches the format it describes: even parity 1, facility `00000001`, card
  `0000000000000010`, odd parity 0, 26 characters. The sheet is 69 lines,
  under the template's 70.

TASKREVIEW: 1 sheets, 0 invalid.
