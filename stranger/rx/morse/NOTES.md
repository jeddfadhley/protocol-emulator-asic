# Examiner notes: morse (receive round)

## Sources
- Recommendation ITU-R M.1677-1 (10/2009), "International Morse code", Part I:
  1.1.1 letters (incl. accented e), 1.1.2 figures, 1.1.3 punctuation and
  miscellaneous signs (starting signal `-.-.-` "to precede every
  transmission", end of work `...-.-`), section 2 spacing (dash = 3 dots;
  1 unit within a letter, 3 between letters, 7 between words).
- The PARIS standard word (50 units) for "words per minute": unit = 1.2 s / WPM.
  This is common amateur and ITU practice and is not in M.1677-1 itself.
- I had no network; all of this is from memory of the public documents.

## Settings
- One line, `data` on ui_in[0] (bit 16), active high (key down = 1), idle 0.
  This is the demodulated keyed line the decoder reads (its first wait is for
  a rising edge).
- Speed: nominal 20 WPM (unit 60 ms). That is the most common speed reference
  (the old 20 WPM amateur Extra exam, a typical keyer setting). Decoder
  option `timeunit` = 0.06 s, the nominal unit (it is the decoder's starting
  guess, which it then adapts).
- Annotation class `word`: each word text holds every character of a message;
  `letter` would split them, `symbol`/`unit`/`time` hold only timing.
  expected() = `START`, the ten messages (lowercase, with the decoder's own
  spellings of `'`, `"` and É), `EOW`.

## Clock: 500 kHz
A transmission of this test lasts 44-54 s (21.9-26.9 million clocks at
500 kHz). At 50 MHz, 40,000,000 clocks is 0.8 s, about 13 units: not even one
4-message transmission of single letters (~80 units with the start and end
signals) fits. 1 MHz would need up to 54 million clocks, so 500 kHz is the
highest round (1-2-5) clock that fits. Decision on the wording "lowest round
clock that fits": read literally every lower clock fits too, so I read it as
"lower the clock by the least round step that makes it fit", i.e. the highest
round clock that fits. One unit is still ~30,000 clocks.

## Messages
- One message = one word (str), because the protocol's only grouping above the
  letter is the word space; there is no message delimiter in M.1677-1 other
  than that. The start and end-of-work signals frame the transmission (both
  are procedure signals in 1.1.3) and are not messages.
- Each test: 10 words using all 52 characters of 1.1.1-1.1.3 exactly once
  (prosigns excluded: understood, error, wait, start, end of work; the decoder
  would also flag "ERROR" as an error text). Word sizes: one of 1, one of 12,
  eight of 1-8 characters (sum 52), shuffled. So every code, the longest codes
  (19 units: 0 , ' etc.), the shortest (E, T), single-letter words and a long
  word always appear. Total content is fixed, so the signal length depends
  only on timing (that keeps the clock choice safe for every seed).
- Payload bits: 6 per character (52 symbols, ceil(log2 52) = 6).
- É is written U+00C9; apostrophe and quotation mark are ASCII ' and ".

## Timing (all drawn from rng; M.1677-1 gives ratios but no tolerance)
The spec has no tolerance; these are the variations of real senders I used:
| parameter | range | why / corner |
|---|---|---|
| speed | 19-21 WPM (±5 %), once per transmission | a keyer's speed setting around 20 WPM; real speed is set by the operator. fast = 21, slow = 19 |
| weighting | marks +w, spaces -w, \|w\| <= 0.1 unit | keyer "weight" / hand-key heaviness, the Morse form of duty. heavy = +0.1, light = -0.1 |
| element jitter | each element x(1+j), \|j\| <= 5 % | hand/keyer element timing. fast = -5 % on all, slow = +5 % on all |
| lead idle | 1,000 clocks + 0..7 units | arbitrary idle before a transmission. fast = 0, slow = 7 units |
| gap between messages | the word space (7 units), with the above | the spec's only gap |
| trailing idle | one word space (7 units) after end of work | ends the last word; TAIL_CLOCKS 10,000 more |

Corners: `fast-heavy`, `fast-light`, `slow-heavy`, `slow-light` (speed+jitter
at one end, weighting at one end). Worst element lengths in nominal units:
dot/space 0.81-1.22, dash/letter space 2.62-3.43, word space 6.24-7.85.

## Unsure / limits
- Speed range: real hand senders drift more than ±5 % and change speed between
  messages; the sigrok decoder starts from a fixed unit guess and adapts by
  20 % per element, so a first dash at +10 % speed plus heavy weighting would
  round to 4 units and break the reference decode. I kept ±5 % per
  transmission (a keyer's dial accuracy), which is a realistic sender and is
  what the decoder can prove. Stated in TASK.md so the receiver can rely on it.
- Weight ±0.1 unit and jitter ±5 % are my judgement of normal keyer/hand
  sending, not spec values.
- The signal is a demodulated on/off line; no audio tone (the decoder reads
  the demodulated line).
- Extra check: 20 more random seeds (messages and timing) all decode
  (`.tmp/many.py`), besides the selftest's seeds and corners.
