# Caliper (24-bit Chinese scale, fast mode) on Chronium — notes

## Claimed grade: pass

The firmware makes every CLK and DATA edge, builds the 24-bit word (16 count
bits, 4 zero bits, sign, 2 zero bits, unit), and spaces the packets 20 ms apart.
For each message the host pushes the three fields as given, one word each:
`counts`, `negative`, `inch`. That is 3 words against a limit of 7. The host
computes nothing. It only reads STATUS (free) to wait for FIFO room, and in
`finish()` it reads STATUS and PC0 to know when the last packet is out.

## Programs

- `caliper.pasm` (engine 0): **26 instructions**, CLKDIV 24 (1 tick = 25 clocks = 0.5 us),
  1 side-set bit = CLK (pin 8), OUT/SET pin 9 = DATA, OUT_RIGHT (LSB first),
  PULL_THRESH 16.
  - Bit: `out pins,1 side 0 [12]` (CLK low 13 ticks, DATA set as CLK falls),
    then `skip !osre` / `mov osr, isr` / `jmp x--` with side 1 (CLK high 13 ticks).
    The bit period is 26 ticks = 650 clocks = 13.0 us. The `skip !osre` loads the top
    8 bits (built in ISR) after the 16th bit, in constant time.
  - Gap: a 2-tick loop with X = 19676, which makes start-to-start exactly
    40000 ticks = 20.000 ms when the host keeps up (and longer, never shorter, if it doesn't).
- `handin.py`: setup clears pins 8/9 (PIN_CLR), loads, configures and starts
  the engine. `send()` waits for at least 3 free FIFO places, then pushes 3 words.

## How I checked the waveform

I wrote `check.py`, a decoder built only from the rules in TASK.md. It
splits packets on CLK pauses of 1 ms or more, requires 24 pulses per packet,
and reads DATA at each rising edge, LSB first. It checks the period
(10–16 us), the high phase (3–13 us), the low phase (≥3 us), DATA stability
from 2 us before each rise to the fall, CLK low at the start, start-to-start
≥18 ms, and a total under 30M clocks. It then compares the decoded words with
`counts | negative<<20 | inch<<23`.

I ran `run_handin.py` with 12 messages: 0/+mm, 65535/neg/inch, 12345/neg/mm,
1/inch, and 8 random ones. Result: host rule OK, 3 writes per send, 12 packets,
every start-to-start 20000.0 us, bit period 13.0 us, high 6.5 us, ALL OK.
The whole run takes 11.0M clocks. I also read the raw trace: 325-clock halves,
and DATA changes only on the clock where CLK falls.

## Manual: hard, missing or unclear, and what I decided

- The manual (isa.md §2.4 / §3 PUSH/PULL) doesn't say outright that `in osr, n`
  leaves the OSR and its count unchanged. I assumed it does, and the decoded
  words confirm it.
- isa.md §2.5 `osre` is "OSR count >= PULL_THRESH". I set PULL_THRESH = 16
  explicitly (field 0 = 16) so that `skip !osre` fires exactly after 16 `out`s
  following `mov osr, y` (MOV to OSR sets count 0, §3).
- isa.md §2.1 doesn't give the PC0 register's (0x76) meaning in relation to ORIGIN for a
  stalled/delayed instruction. `finish()` only uses PC ≥ (index of the
  instruction after the bit loop), with ORIGIN 0, and adds 1000 clocks.
- TASK.md doesn't specify DATA's idle level. I decided it idles low: the
  firmware drives it to 0 as CLK falls after the 24th pulse.
- If the hidden decoder assumes the opposite inversion, then I relied on TASK.md:
  1 = high, as the reader sees it.
- The model is slow (about 10 minutes for the 11M-clock run), so I ran one full
  12-message set rather than many.
