# Examiner notes: t55xx (Round 5)

## Sources
No network in this session, so the spec is cited from memory:
- Atmel T5557 datasheet (doc 4517) and ATA5577C datasheet (doc 9187), "[DS]":
  "Downlink Protocol" / "Write Data Decoding" (gap coding, opcodes, command layouts),
  "Write Mode Exit", "Programming", "Electrical Characteristics" (Sgap, Wgap, d0, d1).
- The sigrok decoder (decoder/t55xx) was read only to learn what it measures and which
  options to fix; nothing from it is in TASK.md.

## What the wire is
The decoder runs only on edges and treats an edge-to-edge interval longer than the gap
threshold as a gap, so the line must carry the **carrier** (the reader's 125 kHz field),
not an on/off envelope. With an envelope it would measure every bit as 0 (I checked
the state machine by hand). So: pin 8 = uo_out[0], 125 kHz square wave when the field is on,
held low during gaps. FC = 8 us = 400 clocks at 50 MHz. All times are measured edge to edge,
the same way the decoder measures them (gap = last edge before it to first edge after;
bit = field-on time from first edge after a gap to last edge before the next gap). This
matches the datasheet: the tag counts field clocks between gaps.

## Settings / options
- coilfreq 125000: the standard LF RFID frequency and the decoder default.
- Bit windows 16..31 (`0`) and 48..63 (`1`) FC: [DS] values and the decoder defaults. The
  decoder compares with strict `<`/`>`, so TASK.md says "more than 16 and less than 31"
  (typ. 24 / 56). A difference of one 20 ns clock at the edges of a window that the tag
  itself counts in whole FCs; I chose to state the open interval rather than fail people
  silently at an exact boundary.
- Gap minimums: [DS] Sgap 10..50 FC, Wgap 8..30 FC. The decoder defaults (20 FC) are
  stricter than the spec, so they are lowered to start_gap 9 / w_gap 7 (the decoder uses `>`),
  and limits() enforces the spec's 10 / 8 minimums and 50 / 30 maximums itself.
- em4100_decode off (display only, another annotation class).
- 50 MHz: the longest frame (70 bits) is under 3 M clocks.

## Annotation class
`bit_value`: one '0'/'1' per decoded bit, so it carries every field of every command
(opcode, page, password, lock, data, address). The field classes (Data, Password ...) each
cover only part, and only for 38/70-bit frames. Since bits alone do not show command
boundaries, limits() also splits the trace into commands (a field-on time > 64 FC ends one)
and requires exactly one command per message with exactly its bit count.

## Messages
10 commands, dicts: write (standard and password), read (direct access, with/without
password), AOR wake-up, reset. Lengths 2, 6, 34, 38, 70 bits. Every draw has at least two of
each write kind, a read, a password read, a wake, a reset; extremes forced in: data
0xFFFFFFFF / 0 / 0x80000001, passwords 0xFFFFFFFF and 0, blocks 0 and 7, page 1, lock 1.
Payload bits = the command's bits on the wire (each is information: opcode/page, fields).

## Limits (limits()) and sections
- start gap 10..50 FC, write gap 8..30 FC ([DS] Electrical Characteristics).
- each bit's field-on time in a bit window ([DS] Write Data Decoding); redundant with the
  decoder but gives a clear message.
- carrier period 100..150 kHz ([DS] operating frequency range). I fix 125 kHz but only check
  the spec's range; the spec gives no tolerance for the reader's oscillator.
- field on before each start gap, after the previous command's last gap: write 64 + 700 FC
  (write mode exit + 5.6 ms programming), reset 64 + 192 FC (exit + initialisation), read /
  wake 64 FC (exit). First command: 192 FC of field (power-up initialisation). After the last
  command the same as before a next one (the tag still needs the field to program, and the
  decoder only closes a frame on a carrier edge more than 64 FC after the last gap).
- one command per message, exact bit count.

**Unsure:** the 5.6 ms programming time (T5557 nominal; E5550 needs ~18 ms, ATA5577 may
differ) and the 192 FC initialisation are from memory. Also whether "16..31" is inclusive.
I did not make the non-write commands wait for programming (no EEPROM write happens), as a
uniform 764 FC rule would be tighter than the spec.

## MAX_CLOCKS / TAIL_CLOCKS
Worst correct case: at most 436 bits per draw, each 63 + 30 FC, 10 start gaps of 50 FC,
764 FC before each command and after the last: ~49,500 FC = 19.8 M clocks -> 40 M (2x).
synth() takes ~10-11 M clocks. TAIL_CLOCKS 500,000 (10 ms) > 764 FC = 305,600 clocks.

## Broken waveforms
- lsb_first: password, data and block sent LSB first (wrong bit order) -> texts differ.
- no_lock_bit: write commands without the lock bit -> texts / bit count differ.
- long_write_gap: write gaps of 35 FC (> Wgap 30) -> limits.
- no_programming_time: next command 80 FC after the previous (exit, but no programming /
  init time) -> limits.
- bit_period_includes_gap: bit lengths 24/56 FC taken gap-start to gap-start, so field-on
  is 12/44 FC -> decoder finds no bits.
