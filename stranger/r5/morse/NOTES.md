# Examiner notes: morse (Round 5)

## Sources
- Recommendation ITU-R M.1677-1 (10/2009), International Morse code, Part I:
  §1.1.1 letters (incl. é), §1.1.2 figures, §1.1.3 punctuation and signs,
  §2.1-§2.4 lengths and spacing (dash = 3 dots; 1 / 3 / 7 dot spaces inside a
  character / between characters / between words).
- Words per minute by the standard word "PARIS" (50 units incl. its word space).
  This is the common amateur/ITU convention, not part of M.1677-1. I name it as such in TASK.md.
- I wrote the code table in hidden.py and TASK.md from the Recommendation. It
  agrees with the decoder's table, which cites the same Recommendation.

## Settings
- **Speed 20 WPM (PARIS), unit 60 ms.** M.1677-1 sets no speed. 20 WPM is a very
  common operating and keyer speed (and the old top licence test speed). I set the
  decoder option `timeunit` = 0.06 s, its starting guess, to match. It adapts
  anyway.
- **Keying polarity:** high = key down, idle low. That is what a demodulated
  (on/off) Morse line means to the decoder, and the output pins power up low.
- **Pin:** uo_out[0] (trace bit 8). Only the chip drives it.

## Clock: 10 kHz (lowered from 50 MHz)
Each message has at least 5 characters. That is the traditional 5-character code group,
and a realistic minimum for a transmission (call signs and Q codes are 3+). The
shortest possible test message, "eeeee", is 17 units = 1.02 s, which is 51 M clocks at
50 MHz. That is more than 40 M, so the rule allows a lower clock. (The shortest message
in a 3000-seed sweep was 29 units = 1.74 s.) A whole test is about 1300-2600 units
(80-160 s). At 50 MHz that is billions of samples, which neither the stand-in decoder
nor the model can run.
I read "the lowest round clock that fits" as the lowest round clock where the hand-in can
still work. 10 kHz gives 600 clocks per unit, so timing resolution is 0.17 % of a dot. A
host word over SPI (a few hundred clocks at worst on the RTL bench) still takes far less
than the shortest character (e + letter space = 4 units = 2400 clocks). At 1 kHz a host word
could take as long as a dot plus its space, so a correct hand-in could not keep the
line fed. 10 kHz is the lowest decade clock that leaves a wide margin.

## Messages (12 per seed)
A message is a lowercase text: one or more words with single spaces between them.
It draws on all 50 characters of §1.1 (26 letters, é, 10 figures,
13 signs `. , : ? ' - / ( ) " = + @`). Kinds per seed (the order is shuffled):
- 5-7 one-letter words from e/i/t/a/n/m. These are the shortest signals, and most of
  the line time is word spaces.
- 1-3 five-character code groups (letters and figures).
- One long word of 8-12 of the longest signals (15-19 units each: 0 , : ' - ? ) @ " 9 1 ...).
- Figures-only words.
- One long message: 24-30 characters in 4-5 words.
- Seven mixed messages that together contain every one of the 50 characters, plus random extras.
Left out on purpose: the service signals of §1.1.3 / Part II (understood, error =
8 dots, wait, end of work, starting signal) and the multiplication sign. They have
no character of their own in a text message, and × is sent as x (§3.2.1).
**Payload bits** = 8 x len(msg), spaces included: one byte of text per character
(é = 0xE9 fits a byte). Budget = len(msg) + 4 host words.

## Annotation class: `word`
Word annotations carry every character and also the word boundaries (word
spacing). Letter annotations carry the characters but not the grouping.
Expected texts are the words joined from the decoder's character texts. Two
signs come out as typographic characters (’ for the apostrophe, “ ” for quotes). That is
decoder output only, and TASK.md does not mention it.

## Limits (hidden.py `limits`)
- Every mark and space from the first mark to the last must be its nominal length within
  ±5 % of that length: dot/dash 1/3 units (§2.1), element/letter/word space 1/3/7
  units (§2.2-§2.4), unit = 600 clocks.
- The space between two messages must also be a word space (§2.4). The test treats
  the messages as one continuous transmission. **Why exact and not just ">= 7":** the
  decoder loses an edge when a space is an exact multiple of its 5-unit silence timeout
  (for example 10 or 15 units). The timeout and the edge land on the same sample, and the
  edge is taken as the timeout. A firmware that pads gaps in whole units could then fail
  for the decoder's reason, not the spec's. 7 units (±5 %) is safely between 5 and 10.
  The host can easily keep the chip fed: at least 8 units (4800 clocks) pass between the
  last character starting and the next message being needed.
- The line idles low at the start of the recording.
**Tolerance: my decision.** M.1677-1 says "equal to", with no tolerance. A zero
tolerance would fail correct firmware for one stray clock. ±5 % matches a
keyer set anywhere from 19 to 21 WPM. It is 10x tighter than the decoder's own
rounding (±50 % of a unit), and it still catches a CODEX-based speed (−17 %) or
Farnsworth spacing. I checked that the decoder still reads every word when each element has a random error of up to ±4.9 %.

## Clocks
MAX_CLOCKS = 6,000,000. The longest message set in a 3000-seed sweep needs 2636 units =
1.58 M clocks, so the margin is about 3.8x and also covers setup time. TAIL_CLOCKS = 10,000 (16.7
units). The decoder closes the last word after 5 units without an edge.

## Broken waveforms
- `codex_speed`: 20 WPM computed from the 60-unit word "CODEX", so the unit is 50 ms. The
  decoder adapts and usually reads it correctly. The limits reject it (§2 lengths at the set speed).
- `short_word_space`: word space of 5 units instead of 7 (§2.4).
- `run_on_messages`: only a letter space (3 units) between messages, so words merge.
- `inverted_keying`: an active-low keying output (idles high), common on real
  rigs' key jacks and wrong here.

## Unsure about
- The clock rule's wording ("lowest round clock that fits"). See above for how I read it.
- The ±5 % tolerance (not in the spec). Also whether a 7-unit gap between separate
  messages counts as "spec": I took the messages as one transmission.
- The judge decodes 1-3 M clock traces, and the RTL rerun has to simulate that many clocks.
