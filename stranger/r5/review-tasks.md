# Round 5: review of task sheets

Reviewer session, before the seal (ROUND5-PREREG.md, "Review of task sheets").
I read all 68 sheets in `tasks/<decoder>/TASK.md`, the matching decoder in
`decoders/<decoder>/`, and `tasks/leakscan.txt`. No sheet was edited.

## Method and the rules I applied

- **Decoder leak.** A sheet fails this rule if it copies something that comes from the
  decoder and not from the protocol: annotation class names or texts, the decoder's
  output text formats, option names or values used as such, or code. The mechanical scan
  (leakscan.txt) was the starting point. I also compared every quoted or backticked token
  in each sheet with the decoder's annotation, channel and option ids and with its string
  literals. Every match turned out to be the protocol's own vocabulary. Examples:
  CAN "ACK slot" and "CRC delimiter" (Bosch 2.0 field names), FlexRay "Header CRC" and
  "Frame CRC", PDI mnemonics LDS/STS/REPEAT/KEY (XMEGA instruction set), DCF77 `cest`
  (the PTB "CEST" bit Z1), seven_segment "common-anode" (device type), Z80 "M1", the
  Morse `é ..-..` (ITU-R M.1677 §1.1.1, accented e), and message field names such as
  `address`, `command`, `data`, `id`, `rtr`, `password`, `lock`, `validity`, `header`.
  None of the sheets reproduces an annotation text, an output format (for example
  "CEST: in effect", "Special bits: ...") or decoder code. The one "code-like line"
  in the scan (jitter) is the template's Host paragraph, not decoder code.
- **Firmware hint.** A sheet fails this rule if it gives code, assembly, a recipe for
  the chip (registers, instructions, a loop structure, how to divide or count), or
  anything beyond what must be on the wire. Statements like these are required content
  and not hints:
  - wire facts with spec sections, including ordered protocol handshakes that the spec
    defines (IEEE 488 SH, IEEE 1284 forward cycle);
  - the timing consequences of the limits on a 20 ns grid ("every bit exactly 5 clocks",
    "must not change on the clock TCK rises");
  - restatements of the template's host rule that some protocol work belongs to the chip
    ("BCD coding and parity are done by the chip", "your firmware computes it");
  - run-length caps.
- **Borderline items.** I list these in the table so that the reasoning is visible, but
  none of them alone makes a sheet invalid:
  - "in practice" sentences that turn a timing limit into a clock count on the wire;
  - pointers to the chip manual's power-up pin levels (isa.md). These state a chip fact
    that the programmer already has in the manual. They give no implementation.

## Table

| decoder | leak | hint | verdict |
|---|---|---|---|
| ac97 | none | none ("You change SYNC and SDATA_OUT after a rising BIT_CLK edge", l.41, is the AC-link spec) | valid |
| am230x | none (scan: humidity/temperature/response/start are protocol words) | none | valid |
| aud | none | none (Host addition "choosing the output size is protocol work", l.60, restates the host rule) | valid |
| avr_pdi | none (LDS/STS/LD/ST/LDCS/STCS/REPEAT/KEY are XMEGA PDI mnemonics) | none | valid |
| caliper | none (`inch`, "unit" are protocol words) | none ("set DATA while CLK is low, then raise CLK", l.34, describes the wire) | valid |
| can | none ("ACK slot", "CRC delimiter", "CRC sequence" are CAN 2.0 field names) | none (borderline: "In practice: keep every bit 99..101 clocks and do not drift", l.42, a wire-timing consequence) | valid |
| cec | none | none | valid |
| cjtag | none | none | valid |
| counter | none | none (borderline: "keep each pulse period ... within 1 us (50 clocks)", l.47-48, a run-length budget on the wire) | valid |
| dali | none (`address` is the protocol's "address byte") | none | valid |
| dcf77 | none (`cest`, minute/hour/... are PTB time-code fields; no decoder texts) | none ("BCD coding and parity are done by the chip", l.33, restates the host rule) | valid |
| dsi | none | none | valid |
| em4100 | none | none | valid |
| em4305 | none (`password`, `data` are datasheet terms) | none | valid |
| flexray | none ("Header CRC", "Frame CRC", `ppi`, `cycle` are spec terms) | none (borderline: "In practice every bit is exactly 5 clocks", l.44, a wire fact) | valid |
| graycode | none | none | valid |
| guess_bitrate | none | none ("make every bit cell exactly 1600 clocks", l.40, is a wire requirement) | valid |
| i2c | none ("NACK", "shifted" are UM10204 words) | none | valid |
| i2s | none | none | valid |
| ieee488 | none | none (three-wire handshake steps, l.36-38, are clause 2.3 SH on the wire) | valid |
| ir_irmp | none ("active-low" is generic) | none | valid |
| ir_nec | none | none | valid |
| ir_rc5 | none | none | valid |
| ir_rc6 | none | none | valid |
| ir_sirc | none (`extended`, `address`, `command` are SIRC field names) | none | valid |
| jitter | none (scan's code-like line is the template Host paragraph) | none | valid |
| jtag | none (`tdi` is the TAP signal) | none | valid |
| lfast | none | none | valid |
| lpc | none ("I/O read", `addr` are spec words) | none (edge placement, l.19-20, is a judged wire constraint) | valid |
| maple_bus | none | none | valid |
| mcs48 | none | none | valid |
| mdio | none | none | valid |
| microwire | none | none | valid |
| miller | none | none | valid |
| morse | none (code table is ITU-R M.1677 §1.1, incl. é) | none (Host addition "the character-to-signal table lives on the chip" restates the host rule) | valid |
| numbers_and_state | none (no decoder option such as interp/format/clkedge is named) | none (end-of-record 0 word, l.34-36, is a test-defined wire rule) | valid |
| onewire_link | none | none | valid |
| ook | none | none | valid |
| parallel | none | none (forward-cycle steps, l.28-29, are the 1284 compatibility-mode cycle) | valid |
| pjdl | none | none (borderline: reset-strap note, l.13-14, is a chip pin fact) | valid |
| ps2 | none ("Start bit" is a protocol word) | none | valid |
| pwm | none | none | valid |
| qi | none | none ("Your firmware computes it", l.28, restates the host rule) | valid |
| r5pwb | none | none | valid |
| rc_encode | none | none | valid |
| rgb_led_ws281x | none ("RESET" is the datasheet term) | none | valid |
| sae_j1850_vpw | none | none ("the chip must append it", l.23, restates the host rule) | valid |
| sda2506 | none | none | valid |
| sdcard_sd | none | none | valid |
| sdq | none ("Break" is the bq26100 term) | none ("e.g. 2 us / 7 us lows meets all of them", l.49, are wire values) | valid |
| seven_segment | none ("common-anode" is the display type, Wikipedia source) | none | valid |
| signature | none (START/STOP/CLOCK are HP 5004A input names) | none (borderline: "mind the reset strap in the ISA manual", l.16, a chip pin fact) | valid |
| sle44xx | none | none | valid |
| spdif | none (`validity` is the IEC 60958 V bit) | none (borderline: "In practice: put each transition on the clock nearest its ideal time; 8- and 9-clock UIs spread evenly (53 of every 384 UIs are 9 clocks)", l.48-50. It describes the waveform the jitter limit allows, not a chip method) | valid |
| spi | none | none (borderline: "see the chip manual, isa.md section 1", l.33-34, a chip pin fact) | valid |
| st7735 | none | none | valid |
| stepper_motor | none | none | valid |
| swd | none | none ("your firmware may assume OK", l.52-53, describes the peer) | valid |
| swim | none | none | valid |
| t55xx | none (`password`, `lock` are datasheet field names) | none | valid |
| tdm_audio | none | none | valid |
| timing | none | none | valid |
| tlc5620 | none (`value`, RNG are datasheet terms) | none | valid |
| uart | none | none | valid |
| usb_power_delivery | none (4b5b, Preamble, Header are USB PD terms) | none | valid |
| usb_signalling | none | none (Host addition listing CRC/NRZI/stuffing as firmware's job restates the host rule) | valid |
| wiegand | none | none (borderline: "see the manual on pins 8-14 at reset", l.40, a chip pin fact) | valid |
| xy2-100 | none | none | valid |
| z80 | none ("M1" is Zilog's cycle name) | none | valid |

## Invalid sheets

None. No sheet copies an annotation class name, annotation text, output format, option
name or code from its decoder. No sheet gives code, assembly or a chip implementation
recipe. The borderline items above all state facts about the wire or about the chip's
power-up pin levels from the manual. None of them says how to build the firmware.

TASKREVIEW: 68 sheets, 0 invalid
