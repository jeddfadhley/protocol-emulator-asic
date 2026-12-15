# qi on PEMU

Claimed grade: **pass**

Judge's last output line (50 MHz, the attempt as left here):

    qi: PASS  (11085702 clocks, decoder qi)

## Firmware

`qi_tx.pasm`: **46 instructions**, one engine (engine 0), one page.

It does all of the signalling and framing:
- the 2 kbit/s biphase coding: every bit starts with a transition, and a 1
  has a second one at mid-bit. A half bit is 25 ticks. At 50 MHz,
  CLKDIV = 499, so a bit is 50 ticks = 25,000 clocks = 500 µs.
- an 11-bit preamble of 1s;
- each byte as start 0, 8 data bits LSB first, odd parity (toggled in Y on
  every 1 bit), stop 1;
- **the XOR checksum, computed on chip.** The CRC unit is set to the
  polynomial x^8 + 1 (`CRCPOLY` = 0x0100) and fed by every `out x, 1`. Each
  byte rotates through the 8-bit register once, so CRC[15:8] ends up holding
  bitrev8(XOR of the bytes). `mov osr, ::crc` then puts the checksum in
  OSR[7:0], and the normal byte loop sends it. The 2-bit flag read
  (`out x, 2`) is not fed to the CRC, because only `OUT dst, 1` feeds it.
- a closing transition after the last stop bit, then an idle gap of about
  4 bit times.

Registers: ISR holds the line level (`mov isr, ~isr` / `mov pins, isr`),
Y holds parity, and X holds the bit or flag. The OSR count acts as the
8-bit counter (`pull_thresh` = 8, `jmp !osre`).

## What the host does besides feeding data

It feeds the packet's header and message bytes, one per TX FIFO word, with
bits [9:8] set to 1 for "another byte follows" or 2 for "this was the last
byte; send the checksum next". This marks where each packet ends, which the
host already knows. The host computes no checksum, parity or timing.

At setup it also drives the pin low (PIN_CLR) and configures the engine.
After that it only polls STATUS to keep the FIFO topped up and to see when
the engine is idle again.

## Checks

At the 1 MHz dry-run clock, 40 seeds of 12 packets each: every packet's text
matched, every checksum annotation read "Checksum OK", and there were no
error annotations. The edge intervals were 230-270 clocks per half bit
(nominal 250) and 490-510 per full bit, within the decoder's ±25%.

## Decisions and things I was unsure of

- **The closing edge.** The decoder recognizes a 1 only when the interval
  after its mid-bit edge ends. So the checksum byte's stop bit needs one
  more transition at the end of its bit cell, or the packet is never
  reported. I send that transition (it is the bit-cell boundary of
  biphase), then idle for more than 1.25 bits so the decoder returns to
  IDLE before the next preamble.
- **Headers I left out of the random choice:**
  - 0x06 (Power Control Hold-off) and 0x81 (Extended Identification): the
    pinned decoder raises an exception on them. `putp` gets two arguments
    for 0x06, and a `%` is applied to a list for 0x81. These are decoder
    bugs, not encoding problems.
  - Very long packets (proprietary 0xa4/0xc4/0xe2 and long "Unknown"
    sizes): left out only to keep the real-time trace short.

  The rng picks from SS, EPT, CE, RP, CS, Configuration, Identification,
  ten proprietary headers and five unknown ones, with random contents.
- **The texts I return** follow the decoder's own wording, including its
  quirks: Configuration's "Prop = %d,Count", the Power Class as
  `(b & 0xc0) >> 7`, and Control Error's sign handling.
- **The clock.** SAMPLERATE is 50e6, the reference clock. The environment
  variable `QI_CLK` (for example 1e6) scales CLKDIV for quick dry runs; the
  judge uses the default, 50e6. A 50 MHz run takes many minutes in the
  Python model, because one Qi bit is 25,000 clocks.
- **The second judge** (real sigrok-cli) could not be run here: sigrok-cli
  is not installed in this sandbox. The decoder code is the same, and I
  avoided both headers on which it raises.

## Manual

- isa.md §3 MOV: it is not said outright that `mov isr, ~isr` keeps the ISR
  usable as a plain register (count = 0, no autopush unless enabled). I
  assumed so, and it works.
- programming.md, Syntax: `.define` exists, but expressions such as
  `[H-2]` are rejected ("bad number or unknown symbol"). The manual does not
  say whether a `.define` may appear in an expression. I wrote the numbers
  out.
- isa.md §2.3: it says which `OUT`s feed the CRC ("every completed
  `OUT dst, 1`"), so a 2-bit `out` skipping the CRC is by the letter of the
  text. That was useful, but it is easy to miss.
- `hostapi.send`'s default poll limit (100,000 polls of about 3 clocks)
  is shorter than the gap between Qi packets at 50 MHz. I wrote a paced
  feeder loop instead. This is not in the manual; I found it by reading
  `sw/pemu/hostapi.py`.
