# Examiner notes: signature (round 5)

## Sources (no network; from memory)
- HP Journal, March 1977, Gordon & Nadig, "Hexadecimal Signatures Identify Troublespots in
  Microprocessor Systems": 16-bit register, feedback x^16+x^12+x^9+x^7+1, character set
  0123456789ACFHPU, START/STOP gate.
- HP Application Note 222, "A Designer's Guide to Signature Analysis": START, STOP and CLOCK
  with selectable edges; START/STOP qualified by the clock.
- HP 5004A Operating & Service Manual, Section I, Table 1-1: 10 MHz max clock, 50 ns min
  clock pulse width, 20 ns setup, 0 ns hold.

## Choices
- **Role.** The chip plays the circuit under test feeding an analyser. One message = one
  measurement window = a stream of N DATA bits. Payload bits = N (each DATA bit is one bit of
  information; START/STOP/CLOCK are framing). Host budget ceil(N/8)+4 is enough for the data
  bytes plus a length word.
- **Settings.** START, STOP and CLOCK all rising. The 5004A has an edge button for each; there
  is no "standard" choice, rising-for-all is a common configuration (synchronous logic
  clocked on rising edges, START/STOP from counter/decoder outputs going active-high). Separate
  START and STOP pins rather than one gate line tied to both, so both inputs are exercised.
- **Option value "r" for clk_edge.** The decoder passes its clk_edge option directly into
  wait(). Real libsigrokdecode reads only the first letter of a condition ('r'/'f'), so
  "rising" works there, but the stand-in (sw/pemu/sigrok.py, read-only) accepts only the single
  letters and raised on "rising" (and on the default "falling"). "r" means rising in both, and
  libsigrokdecode does not check option values against the declared list (only the type), so
  the sigrok-cli replay should accept it. **Unsure**: if a future libsigrokdecode validated
  option values, the replay would reject "r". start_edge/stop_edge stay "rising" (compared
  as strings in the decoder). annbits fixed "no".
- **Annotation class.** `signature`: the only class that summarises the whole message (the
  bit classes are off and carry only single bits).
- **Window semantics** in TASK.md (first bit on the opening edge, closing edge's data not
  taken, START/STOP sampled at clock edges) follow the 5004A's clock-qualified gate as I
  remember it. The decoder behaves the same way; I described the protocol, not the code.
  A STOP rise seen on the same edge that opens the window is ignored by the analyser; TASK.md
  just requires STOP low at the opening edge.
- **Clock.** 50 MHz: the longest message (4096 bits) needs ~50k chip clocks at 5 MHz.
- **Messages.** 12 per seed, shuffled: lengths 1, 2, 8, 16 (one register length), 17 (one
  past), 3..15, 18..63, 64..255, 256..1023, 1024..4095, 4096, 100..600; patterns random,
  all-ones, all-zeros (signature 0000), alternating, and a single 1 as the last bit (tests
  that the last bit is inside the window). Max 4096 bits (a 12-bit address space, a common
  window for ROM signature tests).
- **MAX_CLOCKS 20M.** At most ~11,000 window bits per run. A transmitter at 100 kHz (500
  clocks a bit) needs ~5.5M plus host time; 20M is > 3x. TASK.md states the bound. TAIL_CLOCKS
  2000: the signature is shown at the closing edge, nothing pending after it.

## Limits (hidden.py limits())
- CLOCK every high and low pulse >= 50 ns (>= 3 samples); rising-to-rising >= 100 ns (10 MHz).
  Checked on all clock pulses (the analyser sees every edge).
- Setup 20 ns: START and STOP at every rising CLOCK edge; DATA at rising edges inside the
  window (outside, DATA is ignored by the analyser). At 20 ns per sample this is "the level at
  the edge sample equals the level one sample earlier". Hold 0 ns: nothing to check.
- **Unsure:** the exact 5004A figures. I recall 10 MHz / 50 ns / 20 ns / 0 ns; some sources may
  give 15 ns setup. At one sample per 20 ns both give the same check (>= 1 sample), so the
  result does not depend on which is right. If the minimum pulse width were 25 ns rather than
  50 ns, the check is tighter than the spec (a 40 ns pulse would be legal); a sane transmitter
  at <= 10 MHz with 50/50 duty already meets 50 ns, so I kept the figure I remember.

## Broken waveforms
- `bit_order_lsb_first`: each data byte sent LSB first: wrong signatures.
- `clock_too_fast`: CLOCK 40 ns high / 40 ns low (12.5 MHz): decoder still right, limits fail.
- `data_changes_on_edge`: DATA changes on the same chip clock as CLOCK rises (zero setup):
  decoder reads the right values, setup limit fails.
- `stop_one_clock_late`: STOP one clock late, one extra bit per window (off-by-one): wrong
  signatures.

## Synth
CLOCK 100 ns low / 100 ns high (5 MHz); START, STOP and DATA change at the falling edge (start
of the low half), so 100 ns setup. Two idle clocks with START low, START high with bit 1 ...
bit N, then STOP high for one clock (closing edge), then two idle clocks with all low.
