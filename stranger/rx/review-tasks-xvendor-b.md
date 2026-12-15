# Task-sheet review: cross-vendor receive round, phase B

Reviewer: one Claude Opus 5.5 session. Inputs: XVENDOR-PREREG.md, RECEIVE-PREREG.md
("Examiner failures, task-sheet review, the seal"; "The hidden test and the task sheet"),
tasks/task_template.md, tasks/leakscan.txt, the 30 sheets tasks/<decoder>/TASK.md and
decoders/<decoder>/. No sheet was edited.

## Method

1. **Host and Judging paragraphs.** Each was compared with the template after whitespace
   normalisation. 25 sheets match it word for word. Five differ only by shortening or by
   adding a count or timing fact. None adds anything that would help build firmware:
   - ac97: both paragraphs condensed; Judging adds "one frame lasts about 1,042 clocks";
   - aud: Judging says "draws 10-16 messages";
   - flexray: Judging says "draws 10-14 frames";
   - dsi: Host drops "(shifts, masks, byte order)" and "not a pass".

   No sheet has any text after Judging.
2. **Decoder strings.**
   - For every decoder I listed the `options`, `annotations` and `annotation_rows` from
     its pd.py.
   - I searched each sheet for every multi-word string literal from its decoder.
   - I also searched for any run of 5 words that appears in both the sheet and the
     decoder source, comments included.
   - I checked every hit in leakscan.txt in context.
   - I compared each sheet's message format with its decoder's `put` output formats.
3. **Firmware hints.** I searched every sheet for chip or implementation wording: pasm,
   register use, FIFO, interrupt, timer, counter, loop, poll, state machine, "implement",
   "you should". I then read every sheet in full.

## Decisions on unclear points, with reasons

- **Spec terms that are also decoder class names are not leaks.** Examples: aud `"dest"`;
  dcf77 `cest`/`cet`; flexray "Frame CRC", "Reserved bit", "Channel idle delimiter",
  `"ppi"`; ir_sirc `command`/`address`/`extended`; lfast "Payload Size", "Logical
  Channel Type", "Sleep Bit"; lpc "I/O read"; t55xx "start gap"/"write gap";
  seven_segment "common-cathode"; pjdl "Communication modes". Each is a term or
  abbreviation in the cited public spec. The task brief excludes the protocol's own
  vocabulary.
- **Spec URLs and titles are not leaks** when they also appear in a decoder docstring
  (ac97, caliper, ir_sirc, lfast, morse, pjdl, sdq, xy2-100). They are the required
  public-spec citation.
- **The Morse code table** (morse lines 28-32) is the protocol itself, from ITU-R
  M.1677-1. It matches the decoder's table only because both copy the spec.
- **Timing limits that match decoder option defaults are not leaks** when the datasheet
  states them. Examples: t55xx 16-31 / 48-63 FC and "More than 64 FC of field without
  a gap ends the frame" (ATA5577/T5557 downlink). em4305's numbers differ from its
  decoder's defaults.
- **Restating the wire timing is not a firmware hint**, as long as it says nothing about
  the chip. Examples:
  - sdq line 43: "So: low < 3 us is a 1, low 5.7..9 us is a 0, low >= 13 us is a break."
    This restates lines 38-40. Its thresholds are not the decoder's (the decoder uses
    0.5 and 1.2 bit widths).
  - stepper_motor line 41: "So any gap > 50 us ends a move."
  - spdif line 25: pulse widths in clocks.
  - tdm_audio lines 43-45 and ac97 lines 49-52: where edges fall relative to a 20 ns
    sample.

  Each one only works out what the stated limits mean at the fixed 50 MHz clock. None
  says how to sample, count or store anything.
- **Expressions that define the message are not code hints.** Examples: ook line 27
  `id = n0<<12 | n1<<8 | n2<<4 | n3`; qi line 21 `2 + (h-32)//16`. They define what
  receive() must return (the template's "message format", which the brief says is
  required). The qi expression encodes the spec's header-to-size table.
- **The miller message format** (a plain `'0'/'1'` string without start/end bits) is not
  the decoder's output. The decoder's bitstring puts a space every 8 bits.
- **leakscan's one "code-like line"** (ir_rc6) is the template's own Host text,
  `async def receive(bench, info)`.

## Table

| decoder | leak | hint | verdict |
|---|---|---|---|
| ac97 | none. Scan: 0 strings. Slot names come from the AC'97 spec. | none. Lines 49-52 give edge timing in chip clocks: a timing fact. | valid |
| aud | none. Scan `dest` (line 19, `{"dest": D, ...}`) shortens the manual's "branch destination address". It is not the decoder's text format (`0x%08X`). | none | valid |
| avr_pdi | none. Scan: bytes/data/enable/opcode. These are PDI spec terms (Enabling, opcode); op names LDS…KEY come from the PDI instruction set. | none | valid |
| caliper | none. Scan: changes/data/unit. Ordinary words; the decoder option `changes` is not used as an option. | none | valid |
| cec | none. Scan: bits/byte/frame/frames. Protocol words. | none | valid |
| cjtag | none. Scan: 0 strings. | none | valid |
| dcf77 | none. Scan: cest/minute/hour/…. These are PTB field names. `summer_announce` and `leap_announce` (line 13) are not the decoder's ids (`summer-time`, `leap-second`). | none | valid |
| dsi | none. Scan: bits/fields/level. "dimming level" (line 13) is ordinary protocol wording. | none | valid |
| em4100 | none. Scan: Data/header/coding…. Datasheet section names ("Data rate and coding"). | none | valid |
| em4305 | none. Scan: address/data/bits/fields. Command names come from the datasheet's "Commands". The decoder's texts ("Write word", "Read login: %d") are not copied. | none | valid |
| flexray | none. "Frame CRC", "Reserved bit", "payload preamble indicator null frame" (lines 20, 34) are FlexRay spec field names (ch. 4.2). | none | valid |
| ir_rc6 | none. Scan: address/command/field. SB-Projects terms. | none. The code-like line is the template Host line. | valid |
| ir_sirc | none. Scan: command/address/extended/start/remote. SB-Projects terms (12/15/20-bit versions). | none | valid |
| lfast | none. "Payload Size", "Logical Channel Type", "Sleep" (lines 7, 36) are Infineon HSCT table titles. `cts` stands for "clear-to-send", the spec's bit. | none | valid |
| lpc | none. "I/O read" and "memory read" (line 13) are LPC spec §5.1/§5.2 cycle names. The message values `"io_read"`/`"mem_read"` are not decoder texts. | none | valid |
| miller | none. Scan: data/edge/falling/rising. Ordinary words; the message format differs from the decoder's bitstring. | none | valid |
| morse | none. Scan: letter/unit/word. The code table is ITU-R M.1677-1. | none | valid |
| ook | none. Scan: data/info/preamble. `info` appears only in the template's `info["messages"]`; the field names are from the Oregon v3.0 description. | none. Line 27's shift expressions define the message. | valid |
| pjdl | none. "frame initializer", "sync pad", "Communication modes" are PJDL v4.1 spec terms. | none | valid |
| qi | none. Scan: bits/bytes/packets. | none. The line 21 size formula is the spec's header table. | valid |
| rc_encode | none. Scan: pins/none/remote/bits/data. Ordinary words; the option value `none` is not used as one. | none | valid |
| sdq | none. Scan: bits/break/byte/bytes. Datasheet words. | none. Line 43 restates the timing above; its thresholds are not the decoder's. | valid |
| seven_segment | none. "common-cathode" (line 8) is standard display vocabulary (Wikipedia, CD4511B). It is not used as the decoder's option. | none | valid |
| sle44xx | none. "between operations" (line 40) matches only a code comment, as two ordinary words. Scan "operations"/"fields": ordinary words. | none | valid |
| spdif | none. Scan: preamble/parity/sample/…. IEC 60958 terms. | none. Line 25 is timing in clocks. | valid |
| stepper_motor | none. Scan: speed/step. Ordinary words. | none. Line 41 restates the dwell limit. | valid |
| swim | none. Scan: Protocol/debug/swim/…. UM0470 title and terms. | none | valid |
| t55xx | none. Scan: Opcode/lock/password/…. ATA5577 field names; the gap names and 16-31/48-63/64 FC limits are datasheet facts. | none | valid |
| tdm_audio | none. Scan: clock/edge/frame/…. Ordinary words. | none. Lines 43-45 are a timing fact. | valid |
| xy2-100 | none. Scan: parity/position/status. Spec terms. | none | valid |

## Invalid sheets

None. No sheet copies a decoder annotation class or text, an option name, an output
text format or code. No sheet gives code, assembly or a recipe for the chip beyond the
wire facts and the template's Host and Judging paragraphs (rule: RECEIVE-PREREG.md,
"Examiner failures, task-sheet review, the seal": "decoder text or firmware hint").

TASKREVIEW: 30 sheets, 0 invalid.
