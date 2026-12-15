# f04 second decoders: where the spec was unclear and what I decided

Common to both:
- Only the wire bits are used (bit 0, or bits 0-1). Higher bits of a sample are
  ignored. Inputs that are not ints become one "cannot decode input" problem. The
  decoder never raises.
- A frame with any error gives no message. Good frames in the same capture are still
  returned, even though the capture as a whole is invalid.
- `problems` lists the errors found. After the first error in a frame, that frame
  reports nothing more, so a capture can have more errors than are listed. The list is
  empty only when the capture is valid.

## f04a (QUARUN)

1. **"A run a frame still needs is the last run of the capture"**: any run the frame
   must classify (flag, body, the run after a 4U run, the tail) is never classified if
   it is the last run. Its length is truncated, so it is always "message cut off". The
   only exception is the idle low run after the frame, which is allowed to be the last
   run at any length.
2. **Capture starts high**: report it, then skip to the next low run of 600 or more
   samples. The opening high run is never treated as the start of a frame.
3. **Capture ends high**: reported once for the whole capture. If a frame is open when
   the capture ends, that frame also reports "cut off".
4. **Where the skip-to-idle starts after an error**: the search starts at the run that
   caused the error and includes it. So if a low run of 600 or more caused the error
   (for example, idle arriving mid-body: a timing error), that run counts as the idle.
   For content errors (symbol count, byte count, CRC) found after a well-formed
   tail and idle, the next frame starts right after that idle.
5. **Order of checks**: structure first (opening flag, body, closing flag, tail, idle
   of 600 or more after the frame), then content (multiple of 4 symbols, 2..17 bytes,
   CRC). Either way the frame is invalid; only the wording of the error changes.
6. **Run after a 4U data run that is in no class**: reported as a timing error, not
   as "missing stuff". Both make the capture invalid.
7. **Idle before the first frame / outside frames**: any length is accepted, as the
   spec says ("first run ... any length"; "outside a frame, low runs are idle"). The
   600-sample minimum applies only to the low run right after a frame, unless that
   run is the last one in the capture.
8. No upper limit on body length while reading runs. The 2..17 byte limit is checked
   when the closing flag is reached.

## f04b (TURNSTILE)

1. **The example contradicts itself.** The bracketed bit string and the F/R step string
   for `{"addr":5,"data":[128]}` show the data byte as `000[1]000[1]01`, as if the
   zero count restarted at each byte boundary. That would put four R steps in a row
   inside the body (the last bit of H is 0), which breaks "the body never has four R
   steps in a row". It would also make the normative receiver find a false closing
   turn. The example's wire-change list and state list agree with the normative
   rule: one continuous count across H, data and C (`00[1]000[1]001`). I followed
   the normative text and the wire/state lists, and my test checks against them.
2. **Timing error inside a frame** (spacing outside 43..57 and below 500): the frame is
   marked bad, and the edge still belongs to the same frame. That frame gives no
   message. A new frame starts only at a gap of 500 or more.
3. **Both wires changing in one sample**: the frame is bad. State tracking continues
   with the new state, so later frames are judged against the real line state.
4. **The frame's start state** is the state just before its first edge. It must be
   (1,1).
5. **Order of frame checks**: timing → start state → both-wires change → opening
   FFFF → closing run found → what follows it (0..3 F only) → end state (1,1) →
   de-stuffing → bit count (a multiple of 8, at least 16) → length nibble → check
   byte. Only the first error is reported.
6. **Closing run longer than 4 R**: the extra leading R steps go into the body, as
   the spec says. They are then checked by de-stuffing: 3 zeros followed by an R is
   "stuffed F missing", and 3 zeros at the end of the body is also "stuffed F missing".
7. **Leading and trailing quiet time**: no minimum before the first edge or after the
   last edge. Only the state at the start and end of the capture, which must be
   (1,1), is checked.
8. **A capture that does not end at (1,1)** is reported once for the capture. The
   frame it cuts also reports its own error, such as no closing turn or ending away
   from (1,1).
9. Bits above bit 1 of a sample are ignored. Wire A = bit 0, wire B = bit 1.
