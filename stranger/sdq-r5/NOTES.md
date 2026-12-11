# SDQ host transmitter on Chronium: notes

## Claimed grade: **pass**

The firmware makes all of the signalling: the Break, the break recovery, every bit
slot's falling edge, the 1/0 low times and the recovery. It also inverts the data
on the chip and counts bits and bytes. The host does no protocol work. For each
message it pushes the byte count `len(msg)` and then each byte as given, one byte
per FIFO word: n + 1 host writes, under the n + 4 limit. It polls STATUS (reads)
for FIFO room. `finish()` only reads, until the FIFO is empty and the engine is
stalled on the next header `pull`.

## Programs

| File | Engine | Words |
|---|---|---|
| `sdq_tx.pasm` | 0, CLKDIV 0 (1 tick = 20 ns) | 24 instructions |

Pin: uio 0, open drain. `PIN_OUT[0] = 0` and `PIN_OE[0] = 0` are set in setup, so
the line idles high on the pull-up. The program drives only the direction:
`set pindirs 1` pulls the line low and `set pindirs 0` / `out pindirs` releases it.
The program inverts the OSR (`mov osr, ~osr`), so `out pindirs, 1` at t = 100
releases the line for a 1 and keeps it low for a 0. The OSR count with
PULL_THRESH = 8 counts the 8 bits of a byte (`jmp !osre`), and Y counts the bytes.

Timing (clocks at 50 MHz), as measured on the trace:
- Break low tB = 753 (15.06 us; at least 650). Break recovery tBR = 252 (5.04 us; at least 100).
- Write-1 low = 100 (2.0 us; 50 to 175 allowed). Write-0 low = 350 (7.0 us; 300 to 475 allowed).
- Bit slot tc = 508 clocks (10.16 us = 98.425 kbit/s), also across byte
  boundaries (both branches of the end-of-bit decision take the same ticks). The
  slot is 509 only where the host's next byte reached the FIFO one clock after
  the `pull`. That extra clock is idle high, which TASK.md allows.
- tREC is at least 158 clocks (after a 0) and at most 409 (after a 1).
- From the last bit to the next message's Break, the line is high for at least
  157 clocks after the last release.

## How I checked the waveform

`check.py` (in this folder) is a decoder I wrote from TASK.md's limits. It does
not use any of the hand-in's code. It splits pin 0 into low and high runs and
sorts every low run as Break (>= 650), 0 (300 to 475) or 1 (50 to 175); any other
low run is an error. It checks tBR >= 100, tc >= 450 and tREC >= 50, that the
line is high at the start and the end, and that no bit comes before a Break. It
then decodes each Break's bits LSB first into bytes and compares them with the
messages sent.

Runs through `stranger/kit/run_handin.py sdq ... --trace`, all reporting
host rule OK and checker OK:
- 36 messages (fixed edge cases, all 0x00 and all 0xFF of 24 bytes, and 30
  random messages of 1 to 24 bytes): 1.91 M clocks.
- 5 back-to-back 24-byte messages, then a 1-byte message.
- A single 1-byte message.

Clock budget: a 24-byte message takes about 99 k clocks, so 10 M clocks holds
about 100 maximum-length messages. The hidden message count is unknown to me. At
the measured average (36 messages in 1.9 M clocks) the budget holds about 180.

## Manual: what was hard, missing or unclear

- **isa.md 2.1 / programming.md "Syntax" (where execution starts).** `.wrap_target`
  does not set the start address. Restart sets the PC to 0. My first version had a
  helper block before `.wrap_target` and made a stray 100-clock low pulse at
  power-up; my checker caught it. The manual says restart resets the PC (isa.md,
  "Restart") but does not say clearly that this means the first word, whatever
  `.wrap_target` says. I moved the block after `.wrap`.
- **isa.md 2.4 / 3 "PUSH / PULL" (OSR count after `mov osr`).** Section 3 says
  `MOV` to OSR sets the count to 0, and `jmp !osre` compares that count with
  PULL_THRESH. Using it as a bit counter (as `autobaud` does) works, but the
  manual has no example of `mov osr, ~osr` followed by counted `out`s. I
  confirmed it on the trace.
- **Open drain (isa.md 1, "When enabling a GPIO").** The glitch-free-enable advice
  is about the Tiny Tapeout mux. I write PIN_OUT = 0 long before any OE change,
  so it does not apply here.

## Decisions I was unsure about

- The Break and tBR lengths (15 us / 5 us): TASK.md gives only the minimums
  (13 us / 2 us). I chose a margin over both and kept tBR well short of anything
  a device would see as idle.
- The host sends the byte count as a header word. It is a field of the message
  (its length), not protocol work. Sending one byte per word, rather than
  packing two, keeps the host trivial and stays under the word budget.
- When the host is slow (for example over SPI on the RTL), the line stays high
  longer between bytes. TASK.md allows idle high between bytes, and every slot
  still starts with a host falling edge.
