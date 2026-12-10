# Receive round: review of the task sheets

Reviewer session, one per round (RECEIVE-PREREG.md, "Roles" and "Examiner failures, task-sheet
review, the seal"). Read: the 8 sheets `tasks/<decoder>/TASK.md`, their decoders
`decoders/<decoder>/`, `tasks/leakscan.txt`, `tasks/task_template.md`, RECEIVE-PREREG.md. No
sheet was edited.

Rules applied:

- **Leak**: the sheet copies something that comes from the sigrok decoder and not from the
  protocol: annotation class ids or texts, the decoder's output text formats (e.g.
  `'Write to %02X: %02X'`, `'DAC select: %s'`), option names or values used as such, or code.
  The protocol's own vocabulary, field names, and command or symbol names taken from the cited
  spec are not a leak, even when the decoder uses the same word.
- **Hint**: code, assembly, a chip-side implementation recipe (instructions, engine
  setup, sampling algorithm, state machine), or anything beyond what the protocol puts on
  the wire. Pins, clock, settings, message format, wire timing with spec sections (including
  figures derived from them) and the template's "Host" and "Judging" paragraphs are required,
  not hints.
- Template deviations that are neither leak nor hint are noted but do not change the verdict
  (the prereg makes only "decoder text or firmware hint" invalid).

| decoder | leak | hint | verdict |
|---|---|---|---|
| ir_rc5 | none. Scan words (address, bits, command, extended, fields) are RC-5 vocabulary. "extended RC-5" (l.18) is the sbprojects/Philips name, not the decoder's `protocol='extended'` option used as an option; l.28 calls S2 the "field" bit (sbprojects' name), while the decoder calls it `startbit2`/"Startbit 2", so it was not copied; the message keys `address`/`command`/`toggle` are the protocol's fields, not the decoder's `'Address: …'` texts. | none. l.39-43 turn the receiver-module pulse distortion into run lengths on the pin ("a one-half run … lasts 650 to 1162 us, a two-half run 1450 to 2140 us"); that is a wire-timing fact derived from the stated tolerances, not a decoding recipe. l.32-33 ("first visible edge is the falling edge in the middle of S1") describes the waveform. | valid |
| maple_bus | none. l.15 "no CRC, occupancy or reset patterns" names Maple wire patterns to exclude them; it does not copy the decoder's texts ("SDCKB occupancy pattern", "RESET pattern", "Start pattern with CRC"). Field names follow mc.pp.se (command, recipient, sender, length), not the decoder's ("Destination AP", "Source AP", "Data size"). | none. l.28-35 describe start, bit phases and end pattern on the wire; l.37-43 give timing ranges and say plainly that they are the examiner's choice (the spec gives none). | valid |
| microwire | none. Only scan word "status" (l.33-34, "Ready/Busy status", the 93Cxx datasheet's term); decoder texts are "Status check ready/busy". The bit-string message format (l.21-23) is not a decoder format (the decoder emits per-bit SI/SO annotations). | none. Opcode table, frame contents and AC timing are wire facts from the datasheet. | valid |
| sae_j1850_vpw | none. Scan words (Data, bits, byte, bytes, data, fields, values) are ordinary; field names (priority, target, source, H, K, Y, ZZ) follow J1850, not the decoder's ("Destination", "Src", "Mode", "Pid"). | none. l.24 gives the receiver EOF threshold (Tv4, 239 us), a timing table value with its spec section; the CRC definition and worked example (l.16) are spec facts. | valid |
| sda2506 | none. Message keys `"op"`, `"addr"`, `"data"` and op values `"read"`/`"write"`/`"erase"` (l.21-22) are the data sheet's operations and ordinary abbreviations; the sheet does not reproduce the decoder's output formats (`'addr: %02X'`, `'Write to %02X: %02X'`). | none. l.34-35 "(sample at the falling edge)" says where the memory's output is valid on the wire, consistent with the stated output delay and hold; it is a timing fact, not a chip recipe. | valid |
| st7735 | none. l.26-27 gloss command examples as "(column address set)" and "(display on)"; the decoder's META table has `'Column address set'` and `'Display on'`, but these are the ST7735 datasheet's own command names (CASET "Column Address Set", DISPON "Display On", "Command list", cited on l.7) used only as glosses; the decoder's text format `'CASET: Column address set'` is not reproduced and no other META entry appears. Protocol vocabulary, not a leak. | none. "SPI mode 0" (l.22) and "D/CX is read with the last bit (D0)" (l.31) are interface facts from the datasheet. Note: the Host paragraph deviates from the template ("recovering bits and framing" for "recovering bits and timing"; "it may drop check fields" omitted, l.57-58); ST7735 has no check fields and the host rule is unchanged in substance, so not a hint. | valid |
| tlc5620 | none. Scan words (bits, data, fields, load, registers, value) are ordinary or pin names (LOAD). Keys `dac`/`rng`/`value` follow the data sheet (A1 A0, RNG, D7..D0); the decoder says "DAC select", "Gain", "DAC value" and its options `vref_a`..`vref_d` do not appear. | none. Framing (11 or 16 pulses) and timing are from the data sheet, maxima marked as the examiner's choice (l.47-48). | valid |
| usb_power_delivery | none. `sop` strings (l.17) follow the USB PD spec's names (SOP', SOP'', SOP'_Debug, SOP''_Debug, Hard Reset, Cable Reset); the decoder writes `'SOP"'`, `"SOP' Debug"`, `'Hard Reset'`, so they were not copied. The 4b5b table (l.30-32) and K-code ordered sets (l.25-26) are USB PD Table 5-1 / 5.5; the short labels S1..S3, R1, R2 abbreviate the spec's Sync-1..3, RST-1..2 and are defined on the sheet itself; the programmer never outputs them. "Preamble", "Header", "Payload", "4b5b" are spec terms. | none. BMC, CRC-32 parameters and timing (fBitRate, pBitRate, eye mask, tInterFrameGap, tTransmit) each carry a spec section. Note: l.4 shortens the template's "You have no network; the facts below are the ones the judge relies on." to "The judge relies on these facts." Not a leak or hint. | valid |

## Invalid sheets

None. No sheet contains code, assembly, a chip-side recipe, or a decoder annotation text,
output format, option name or code. Each word the mechanical scan found is either ordinary
vocabulary or the protocol's own term, as the rows above show.

Decisions worth recording (no one to ask, so decided here):

- st7735 "(column address set)", "(display on)": these match decoder META descriptions
  letter for letter in lower case. I count them as protocol vocabulary because they are the
  datasheet's command names in the cited "Command list", appear only as glosses on example
  values, and do not reproduce any decoder output format. A sheet that had written
  `CASET: Column address set` (the decoder's text) would have been invalid.
- sda2506 "(sample at the falling edge)": counted as a wire-timing fact (where the data is
  valid), not as an implementation recipe.
- Template wording changes (st7735 Host paragraph, usb_power_delivery protocol line) are
  noted. They are not grounds for invalidity under the prereg's rule.

TASKREVIEW: 8 sheets, 0 invalid.
