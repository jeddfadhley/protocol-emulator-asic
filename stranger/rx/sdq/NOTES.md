# Examiner notes: sdq (receive round)

## Sources
- TI bq26100 datasheet, https://www.ti.com/lit/ds/symlink/bq26100.pdf,
  "SDQ communication" and its SDQ timing table: single wire, open drain with
  pull-up (idles high), transfers start with a break, each bit is a cell
  started by a falling edge whose low width carries the bit, LSB first.
  This is the document the sigrok decoder's own description names.
- The Apple variant of SDQ (Lightning, MagSafe, batteries): about 98.4
  kbit/s (10.16 us cell), a 1 is a ~2 us low, a 0 a ~7 us low, a break a
  ~13-14 us low followed by a few us high. Apple publishes no spec; these
  are the widths reported by people who measured real cables/accessories.
- No network in this session: I could not re-read the datasheet, so I
  name its sections by title, not number, and I could not check its
  numeric table. I recall TI's own SDQ parts (bq2022/bq2023 family) using
  a much slower, 1-Wire-like timing (60-120 us cells, 480 us reset with a
  presence pulse). The decoder's model (break = low longer than 1.2 cells,
  0 = low longer than half a cell, otherwise 1, fixed nominal bit rate,
  defaulting to the Apple rate) is the Apple variant, so that is what I
  test. Decision: Apple SDQ timing, decoder bit rate at its nominal 98425.

## Settings
- DECODER sdq, CHANNELS {"sdq": 16} (ui_in[0]), OPTIONS bitrate 98425
  (the real Apple rate; written explicitly so the test does not depend on
  a decoder default).
- ANNOTATION "byte": it carries every data bit of the message; bits are
  the same content split finer, breaks carry no content.
- Clock 50 MHz: the longest signal is ~0.75 M clocks, far below 40 M.

## Messages
- One message = one break-delimited transfer = list of bytes (1..32).
  The bus has no addresses or length fields at this layer; Apple frames
  are a command byte, data and a CRC-8, but a monitor cannot know which
  bytes are which without the higher layer, so the message is the raw
  bytes and no check is verified or dropped.
- 10-14 messages per seed. Always present: a single byte, 2-4 x 0x00
  (all long lows), 2-4 x 0xFF (all short lows), a 32-byte message (the
  longest), 0x55/0xAA alternation, and [0x01, 0x80, 0x7F, 0xFE] (bit-order
  probes). The rest are random lengths among 1..32 with random bytes.
  Order shuffled. Payload bits = 8 per byte.
- 32 bytes max: longer than typical Apple commands/responses (a few to
  ~20 bytes) so the receiver's buffering is tested; I chose it, the spec
  sets no maximum at this layer.

## Timing (drawn per message; jitter per edge)
| parameter | range | why |
|---|---|---|
| bit cell | 9.2-11.2 us | nominal 10.16 us +-~10 %: the sender's own oscillator; real senders are crystal or RC clocked, 10 % covers RC parts |
| low of a 1 | 12-25 % of cell (1.10-2.80 us) | measured ~1.7-2 us |
| low of a 0 | 62-80 % of cell (5.70-8.96 us) | measured ~7 us |
| break low | 13-16 us | measured ~13-14 us; must exceed 1.2 nominal cells (12.2 us) for the decoder, so 13 us is my lower end |
| recovery high | 2.5-5 us | measured ~2.5 us after the break |
| gap (idle high to next break) | 15-60 us | no spec value; short realistic turnarounds, not padded |
| jitter | +-0.1 us per pulse, clamped into the ranges above | edge jitter of a real driver/pull-up |

No tolerance is given in any public document for the Apple timing; the
ranges are mine, around measured real senders, and are stated in TASK.md.
Leading idle: 25 us + the judge's 2,000-clock lead. Trailing idle 15 us.

## Corners (jitter 0)
- fast: shortest cell, shortest 0 and 1 lows (duty minima), shortest
  break, recovery and gaps.
- slow: longest of all of those.
- close: shortest cell, 0 low shortest (5.70 us) and 1 low longest duty
  (2.30 us): the hardest 0/1 discrimination; short break and gaps.
- far: the opposite of close.

## Reply / handshake
The chip only listens. SDQ has no per-byte acknowledge; device replies
are separate transfers, so the signal contains only the sender's
transfers (as a bus monitor would see them, with no reply interleaved).

## Unsure
- The exact numbers in the bq26100 timing table (see Sources).
- Whether real Apple breaks are ever shorter than 12.2 us; I keep breaks
  at >= 13 us so the decoder (and the task sheet) agree.
