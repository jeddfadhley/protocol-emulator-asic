# f14b SEESAW, transmit

**Claimed grade: pass.** The host sends n and the n data bytes, nothing else
(two bytes per word: 1 + ceil(n/2) writes, limit n + 4). Symbols, A/B
alternation, all timing, the check byte and the end gap come from firmware.

## Programs

| File | Engine | Instructions |
|---|---|---|
| framer.pasm | 0 | 112 |
| pulser.pasm | 1 | 28 |

- **framer** splits bytes into 2-bit symbols, computes the check byte while the
  bits go out, appends it, and signals the end. Each symbol is a token on event
  flags: 0/1 = the symbol, 4 = end, 2 = valid, 3 = read.
- **pulser** makes every edge: pulse 40, gap 60 + 75 x symbol, end gap at
  least 2560. The next token is ready long before the gap ends, so its wait
  never stalls inside a message.
- framer.pasm has its 8 data-bit blocks unrolled; gen_framer.py wrote it
  (convenience only, not used by the hand-in).

## Unavailable features I would have used

- **CRC register / unit.** The check is rotate-and-XOR and the ISA has no XOR.
  With CRCPOLY = 0 the CRC register would at least have been a spare register.
  Instead: ISR holds the check byte rotated into its top half; for each data bit
  `mov x, isr` / `skip !xneg` / `mov y, ~y` does a one-bit XOR, and
  `in y, 1` shifts the new check bit in.
- **Spare register.** X, Y, ISR and OSR are all taken in the byte loop, so the
  byte counter is in the multiply unit's accumulator (`mac.mul`, `mac.macc`
  with -1, `mget mac.acc0`), which ABLATION.md allows.
- **Packet RAM + DMA** would have buffered a whole message against a slow host.
  Instead two bytes go in each FIFO word: a word lasts at least 800 clocks on
  the wire, and a STATUS read plus a push takes about 440 over SPI.
- Wait timeouts, the line decoder and late pin writes: not needed.

## How I checked the waveform

`python3 stranger/f14b/check.py` (from the repository root):

- my own strict decoder of TASK.md (every rule under "Errors") on the pins from
  the clock setup() returns; the decoded messages must equal those sent;
- stricter than the spec: every pulse is exactly 40, every gap exactly
  60/135/210/285, every end gap at least 2500 (shortest seen: 2590);
- the worked example's 13 rising edges are exactly those of TASK.md;
- lengths 1-16, all byte values, corner messages, 6 random sets; each with 0,
  217 and 350 extra clocks per host access to imitate SPI, with random pauses
  between messages in the random sets.

`ablation_check.py` with `run_tx.py` on msgs.json: host rule OK, ABLATION
RULE OK.

Not checked: the RTL and real SPI (not available here), and no second,
independently written decoder: the check is my own reading of the spec.

## Manual: hard, missing or unclear

- isa.md 3 / 2.5: no XOR or AND. The skip + invert idiom for a conditional
  one-bit XOR deserves a mention in programming.md, "Tips".
- isa.md 2.5: there are conditions on X bits 0 and 15 but none on Y, so
  values had to be moved to X before testing.
- isa.md 2.4: whether `pull` with autopull on simply replaces a half-used OSR
  had to be put together from two sentences. It does.
- programming.md, "Assembler": no repeat/macro directive, so unrolled code
  needs an outside script.
- isa.md 8: using the multiply unit as a spare register or counter is not
  mentioned, though it works well.

## Decisions I was unsure about

- No `finish()`: at most 4 words can wait in the FIFO when the last send()
  returns, about 36,000 clocks of signal with the message in progress, well
  inside the 100,000-clock tail.
- End gap: 2560 plus overhead rather than exactly 2500, because the spec says
  "at least".
- An odd n leaves an unused zero byte in the last word; the firmware drops it.
