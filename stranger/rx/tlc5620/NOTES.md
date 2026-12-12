# Examiner notes: tlc5620 (receive round)

## Sources
- TI TLC5620C/TLC5620I quadruple 8-bit DAC data sheet, SLAS081
  (https://www.ti.com/lit/ds/symlink/tlc5620.pdf), from memory (no network):
  - principles of operation, "data interface": with LOAD high, data clocked in on each
    falling CLK edge, MSB first; LOAD pulsed low afterwards transfers the word; with LDAC
    low the output updates on LOAD, with LDAC high only when LDAC goes low;
  - serial input decode table: A1 A0 = 00/01/10/11 selects DAC A/B/C/D;
  - range bit: RNG = 0 output range 1 x REF, RNG = 1 2 x REF;
  - figures "LOAD-controlled update (LDAC = low)" (11 clocks) and "LOAD-controlled update
    using 8-bit serial word (LDAC = low)" (two bytes, 5 don't-care bits first);
  - timing requirements: tsu(DATA-CLK) >= 50 ns, tv(DATA-CLK) (hold) >= 50 ns,
    tsu(CLK-LOAD) >= 50 ns, tsu(LOAD-CLK) >= 50 ns, tw(LOAD) >= 250 ns, tw(LDAC) >= 250 ns,
    CLK high/low >= 50 ns; recommended operating conditions: f(CLK) <= 1 MHz,
    REF <= VDD - 1.5 V.
- Unsure: exact revision letter of SLAS081 and whether the CLK pulse-width minimum is listed
  as 50 ns (I used 50 ns, rounded up to 60 ns = 3 clocks, which is safe either way for a
  sender). Treated tsu(LOAD-CLK) as LOAD rising to next CLK edge >= 50 ns; my signal always
  gives far more (the first CLK fall of a word is >= 1 us after the previous word's last).

## Settings
- Channels: clk ui_in[0] (16), data ui_in[1] (17), load ui_in[2] (18), ldac ui_in[3] (19).
- LDAC: tied low, the data sheet's basic LOAD-controlled mode, common on boards. It is
  included as a constant-low pin because the decoder needs it to know the update mode
  (without it the decoder files every word as a register write). The receiver can ignore it.
  I did not use LDAC-controlled (double-buffered) updates: that would split the texts over two
  annotation classes and adds nothing to the message.
- Decoder options: vref_a..d = 3.0 V (a realistic REF at VDD = 5 V, REF <= 3.5 V). Only
  affects the decoder's voltage text; with 3.0 V the 0.01 V text resolution (3.0/256 =
  11.7 mV per step) keeps every value of a given range distinct.
- Annotation class: `voltage-update`. It carries the DAC letter and value x gain; the other
  candidates carry one field each (`dac-select`, `gain`, `value`). Known limitation: value v at
  RNG=1 and 2v at RNG=0 give the same text, so the proof is not injective on (rng, value);
  the swapped/idle checks still fail correctly, and the hand-in is judged on the exact dicts.
- Clock: 50 MHz. Signals are ~9k clocks (fast corners) to ~120k clocks (slow corner).

## Messages
12 words, `{"dac","rng","value"}`; each of the 4 DACs and both RNG values always appear;
values always include 0, 255, 0x55, 0xAA, 0x01, 0x80; the other 6 values, 8 DACs and 10 RNGs
are random; each field list is shuffled independently. Payload 11 bits (W = 6 per message).

## Timing (all in 20 ns clocks; spec minimums 50 ns rounded up to 3 clocks)
| parameter | range | source |
|---|---|---|
| CLK nominal period per word | 50..500 (1 MHz..100 kHz) | f(CLK) <= 1 MHz; slow end = real bit-banged senders (spec has no minimum rate) |
| per-cycle stretch | 0..+20 % of nominal | bit-banging/interrupt jitter, my choice |
| CLK duty per word | 5..95 %, clamped so high, low >= 3 | CLK pulse width >= 50 ns |
| rise-to-rise and fall-to-fall | >= 50, also across words | f(CLK) <= 1 MHz |
| DATA change point per bit | uniform in [prev fall + 3, fall - 3] | setup/hold 50 ns |
| framing per word | 11 or 16 clocks (50/50), 5 random don't-care bits | 8-bit serial word figure |
| pause between bytes (16-clock) | 0..500 extra | my choice (SPI byte gap) |
| last CLK fall -> LOAD fall | 3..500 | tsu(CLK-LOAD) 50 ns; max my choice |
| LOAD low | 13..100 | tw(LOAD) 250 ns; max my choice |
| LOAD rise -> next first CLK rise | 3..1000 | tsu(LOAD-CLK); max my choice |
| leading idle | 1000..2000 | selftest needs >= 1000 |
| DATA back to low after last LOAD | 3..50, then 100 idle | ends idle |

Maximums: the spec only gives minimums (static CMOS shift register), so maxima are what real
senders do, kept short so the signal is not padded; stated in TASK.md.

## Corners
- `fast`: 1 MHz, 50 % duty, no stretch, all gaps/pulses at their minimum, DATA changes at the
  hold minimum (3 clocks after a fall), no byte pause.
- `slow`: 100 kHz nominal + 20 % stretch (600-clock cycles), 50 % duty, all gaps/pulses at
  their maximum, DATA changes at the setup minimum (3 clocks before the fall).
- `narrow_high`: 1 MHz, CLK high only 3 clocks, DATA changes at the setup minimum.
- `narrow_low`: 1 MHz, CLK low only 3 clocks, DATA changes at the hold minimum.
In corners the framing alternates 11/16 by message index; don't-care bits stay random.

## Other decisions
- CLK idles low (data sheet figures); the receiver must not rely on that beyond what TASK.md says.
- DATA never changes between the last CLK fall of a word and LOAD rising.
- `chk_timing.py` here is my scratch check that the generated signal meets every minimum.
