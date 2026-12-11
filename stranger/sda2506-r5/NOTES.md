# SDA 2506-5 erase/write controller on Chronium — notes

## Claimed grade: **pass**

All the protocol signalling comes from firmware: shifting LSB first, the control bit,
the mode select, the CE pulse and its 10 ms programming time. For each message the host
pushes only the message's fields, one TX FIFO word each, in this order:
`op` (0 = write, 1 = erase), then `data` (writes only), then `addr`. That is 3 words per
write (limit 6) and 2 per erase (limit 5). finish() uses no writes; it only polls STATUS
(reads are free). The host does no bit or timing work and writes no pin registers after
setup(). setup() sets the idle levels once: CE high, CLK and DATA low.

## Firmware

`sda2506.pasm`: **24 instructions**, one program on engine 0 (`.side_set 1`, wrap 0..23).

- CLKDIV 49, so 1 tick = 50 clocks = 1 µs at 50 MHz.
- Side-set drives CLK (pin 8). `out pins,1` drives DATA (pin 9; OUT_BASE 9, OUT_COUNT 1,
  OSR shifting right, so LSB first). `set pins` drives CE (pin 10; SET_BASE 10,
  SET_COUNT 1).
- Bit cell is 10 µs (100 kHz, under the 125 kHz device maximum): DATA changes, 3 µs setup,
  CLK high 5 µs, CLK low 5 µs. DATA hold after a rising edge is 5 µs.
- Control bit: `mov pins, ~null` (DATA = 1). Mode select: `mov pins, y`, where Y is the
  op word, so DATA = 0 for a write and 1 for an erase.
- Last CLK fall to CE fall: 11 µs. Mode-select setup before CE fall: 6 µs.
- CE low for 16 + 20 × 525 = 10,516 µs (nested X/Y loop, both counts set by `set`
  immediates). CE then goes high, and the next CLK rise comes at least 8 µs later
  (16 µs as measured).
- One message takes about 10.7 ms. The worst case, 16 writes, is about 172 ms, well under
  the 400 ms limit (a 16-message run measured 170.6 ms).

## How I checked the waveform

`check.py` (in this folder) is a decoder and limit checker written from TASK.md alone.
It reads the `--trace` output of `stranger/kit/run_handin.py` and:

- decodes each CE-low-framed command from the bits sampled on CLK rising edges, plus the
  DATA level at CE fall;
- compares the decoded commands with the messages sent;
- checks every limit in TASK.md: CLK high and low times, DATA setup and hold, CLK fall to
  CE fall, CE never falling with CLK high, mode-select setup, DATA unchanged and no CLK
  edges while CE is low, CE low ≥ 10 ms, CE rise to next CLK rise, the trace not ending
  with CE low, and total length.

Runs:

- 16 messages: edge cases (addr 0 and 127, data 0x00, 0xFF and 0xA5, erases back to back)
  plus random messages.
- 12 random mixed messages.

Both runs decoded every message exactly, with 0 limit errors, and the host rule was OK.
I also read the first command's edges by hand. As a sanity check of the checker itself, I
shifted one edge in a copy of the trace and it reported the error.

## Manual: what was hard, missing or unclear, and what I decided

- **Host fields (TASK.md "Host").** I pass `op` as the number 0/1. The firmware adds the
  control bit and decides the bit order; the host does not pre-pack D | A<<8 | 0x8000, which
  I judged would be protocol framing done on the host.
- **programming.md, "Syntax".** The rule that `.side_set n` shrinks the delay to 5 − n bits
  is easy to miss. With 1 side-set bit the maximum delay is 15, which is why the 10 ms wait
  uses a nested loop.
- **isa.md, "MOV destinations".** `mov pins, ~null` writes OUT_COUNT bits, so it can set
  the single DATA pin to 1 without touching CE. This follows from the text, but it is not
  shown in any example.
- **isa.md, STATUS register.** finish() decides the last message is out when the TX level
  is 0, STALLED is set and PC is 0 (the first `pull`). That PC sits in two fields
  (STATUS[4:0] and STATUS[15]); I test both.
- **Not stated in TASK.md.** Whether a longer programming pulse is acceptable. I chose
  10.516 ms (5 % margin) rather than exactly 10 ms.
- The model needs about 2 minutes per 16-message run. I could not test on the RTL here; the
  design relies only on documented tick timing. Host SPI writes on the RTL only stretch idle
  time between messages (the engine stalls on `pull`), and that only lengthens minimum-only
  intervals.
