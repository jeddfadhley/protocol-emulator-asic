# NOTES: sle44xx examiner

## Sources
- Siemens/Infineon data sheet "SLE 4432/SLE 4442 Intelligent 256-Byte EEPROM" (the document the
  decoder itself cites): "Transmission Protocol" (Reset and Answer-to-Reset, Command Mode,
  Outgoing Data Mode, Processing Mode, Break), "Commands" (command table 30/31/33/34/38/39/3C),
  "AC Characteristics".
- ISO/IEC 7816-10 (synchronous cards: reset with one CLK pulse, 32-bit answer to reset).
- No network here: everything above is from memory of those documents. I could not check
  section numbers, so TASK.md names sections by title, and gives only the Infineon home page as
  the link (I did not want to give an exact URL I could not check).

## Choices
- **Role.** The chip is the reader: it drives RST (pin 8, uo_out[0]) and CLK (pin 9, uo_out[1]),
  which only the reader drives, and I/O on uio[0] (open drain, pulled up) because the card also
  drives I/O.
- **Card type / settings.** SLE 4442 (has the PSC commands 31/33/39 as well as the 4432 ones).
  CLK: the spec allows 7-50 kHz. I fixed no single rate; synth uses 50 kHz (10 us high, 10 us
  low), which is the common choice for readers.
- **Clock.** 50 MHz. The shortest frame (one command, ~26 pulses at 50 kHz) is ~0.5 ms, far below
  40 M clocks.
- **Annotation class `cmd_data`.** One per command entry, and its text holds control, address
  and data (data is left out for the read commands, where the spec calls it don't-care). The ATR,
  outgoing-data and processing classes hold what the card sends, not the reader's message.
- **Message** = one command entry `{"cmd","addr","data"}`; payload 24 bits (3 bytes), so 7 host
  words. Reset + ATR happen once at the start (setup() or first send(); the firmware decides).
- **Messages.** 10-16 per test: every one of the seven commands at least once; read main
  memory twice, once from addr 0x00-0x0F (often 0x00: the longest read, 256 bytes) and once from
  0xF0-0xFF (often 0xFF: one byte); update main memory at 0x00 or 0xFF; security addresses 0-3;
  protection addresses 0-31; compare addresses 1-3; data bytes often 0x00/0xFF, else random.
  Don't-care fields are random so the firmware must send them as given.
- **Card model (peers + synth).** Same `Card` class for both. Answers reset with A2 13 10 91;
  outputs 2 us after each falling CLK edge (spec max 2.5 us); in outgoing mode needs 8n+1 pulses
  (the last returns I/O to high); in processing pulls I/O low from the falling edge that ends the
  stop pulse and releases it at the falling edge of the m-th pulse, m = 255 (0x38/0x39, erase and
  write), 124 (0x3C, write only), 2 (0x33). The memory contents and the PSC lock state are not
  modelled (writes are not applied; processing always happens): the content is not judged.
  The m values are from memory of the data sheet; the reader is told to wait for I/O high rather
  than count, so exact values do not matter for a correct reader.
- **MAX_CLOCKS = 100 M.** Worst message set: 33 ATR pulses + 16 x 26 command pulses + 2049 + 129
  read pulses + 14 x 255 processing pulses = 6197 pulses; at the spec's slowest 7 kHz that is
  44.3 M clocks; x2 and rounded up. TAIL_CLOCKS = 10,000: the decoder emits each command text at
  the 24th bit, so nothing waits for the tail.

## Limits (limits())
"AC Characteristics": CLK high >= 9 us, CLK low (between pulses) >= 9 us, f_CLK <= 50 kHz
(rise-to-rise >= 20 us); I/O and RST setup >= 1 us before CLK rise and hold >= 1 us after CLK
fall; RST never changes with CLK high; start/stop I/O edges >= 1 us from both CLK edges.
"Transmission Protocol": reset with CLK pulse and 32 ATR pulses before the first start
condition; no RST (break) during processing; the trace may not end inside a command entry or
processing. These are run by replaying the card model on the recorded wires.

Unsure / decided:
- The 1 us setup/hold values and applying them to start/stop and RST edges: from memory of the
  AC table; I applied the data setup/hold figures there for lack of a separate figure I trust.
- The 7 kHz minimum clock is not checked: CLK legitimately rests low between operations (the card
  is static), and I could not recall whether the minimum applies inside an operation.
- 8n+1 outgoing pulses and 32 (not 33) ATR pulses: from memory; the decoder agrees that bit 0 is
  valid at the first rising edge after the stop condition / reset.
- A read that is left unfinished at the very end of the trace is accepted (the card just waits);
  a read left unfinished mid-trace fails anyway because the card holds I/O and ignores starts.

## Broken waveforms
- `msb_first`: command bytes sent MSB first: wrong command texts.
- `clock_100khz`: CLK 5 us high / 5 us low: violates t_high, t_low, f_CLK.
- `processing_break`: reader gives one pulse in processing then breaks with RST instead of waiting
  for I/O high (texts still match; limits catch it).
- `no_reset_atr`: no reset / answer to reset before the first command (limits catch it).
- `setup_0u4`: I/O changed 0.4 us before CLK rises (setup and start/stop timing).
