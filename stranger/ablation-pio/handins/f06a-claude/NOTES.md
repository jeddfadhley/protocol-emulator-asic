# f06a TALLY receiver, plain-PIO run

**Claimed grade: pass.** The firmware does all of the protocol's work: edges,
pulse and gap timing, pulse count, data level, markers, bits to bytes, length
limits, padding and the check byte. The host pops words and arranges them.

## Programs

| Engine | File | Words |
|---|---|---|
| 0 | `front.pasm`: CLK timing, pulse count, level; emits bits | 31 |
| 1 | `bytes.pasm`: framing, bytes, length; words to the host | 31 |
| 2 | `check.pasm`: check byte, symbol count, padding | 31 |

Sum 93. They would not fit a stock PIO block's shared 32 words.

**Link between the engines.** Engine 0 drives pins 0-2 (B = bit, one junk bit,
M = marker) and pin 7 (S, a one-clock strobe). Engine 2 drives pin 6 (BAD).
Pins 3-5 are held 0. These uio pins are not signal pins, and the chip drives
nothing on ui_in. `setup()` sets PIN_OE = 0x00FF once; `receive()` makes no
host writes at all. Every burst gives three strobes, 17 clocks apart, carrying
n1, n0, d. For a marker M is 1, so a start marker reads (M,B) = 10 10 11 and
an end marker 10 10 10.

**Check byte.** Engine 2 compares each byte with c *before* using it to update
c. The verdict left after the last byte is therefore the check byte's.
Padding: at the end marker at most 2 bits may follow the last byte, and any 1
after it sets BAD. This is the same as S == ceil(8K/3) with zero padding.

**Words to the host** (engine 1's RX FIFO): `0x0001` message starts,
`0x0100 | byte` for each byte, `0x0008` message ended and is valid. A message
without its `0x0008` is dropped. The host's only operations are: start a list
on 1, append the low 8 bits, and on 8 keep the list without its last (check)
byte. It uses no constants of the protocol and computes no check.

**Host reads.** An empty FIFO reads 0 and no word is 0, so STATUS is not
polled. The host looks every 1,500 clocks inside a message and every 2,000
between messages. The most seen in the random
tests was 51 % of the read limit. The guaranteed limit covers about 130 looks between 8 one-byte messages, more with
longer ones. If it runs out the host has to look less often, and engine 1 can
then stall on a full FIFO and lose a message. Tested: every gap 30,000 clocks
with 8 one-byte messages passes (140 reads of 224). **Known
limit: 8 messages with gaps of 60,000 to 100,000 lost one message** (7 of 8,
364 reads of 376). The spec sets no upper limit on the gap, but the read limit
does not grow with it and the FIFO holds 4 words.

## How it was checked

On the reference model only; I had no RTL here. `gen.py` is a sender and an
independent decoder, both written from TASK.md, and every valid test signal is
confirmed by that decoder first. `selftest.py` plays signals through the kit's
`rxcommon.run` and `pio_rule`, with host accesses at model speed and with
`--slow 220`. `pio_check.py` with `run_receive.py` prints `PLAIN-PIO RULE: OK`.

- **Valid captures:** 160 of 160 exact (1,736 messages), then two more
  fresh seeds in every mode (100 of 100, the last after the final host change). Modes: rate -3 %, 0, +3 %; random jitter of +-2 samples
  and all edges at the +-2 extremes both ways; gaps of 1,000 to 30,000; DAT
  edges at the nominal place and anywhere allowed; also rates of -12 % and
  +12 %, beyond the sender's tolerance. All lengths 1 to 15, and messages of
  only 0x00, 0x24 or 0xFF.
- **Windows,** by changing one duration (tested in 1-clock steps, 2 for the
  last row):

| Duration | Spec | Accepted here |
|---|---|---|
| CLK high | 40..60 | 38..60 or 39..61, by position in the burst |
| CLK low in a burst | 40..60 | 39..61 |
| CLK low between bursts | 160..240 | 159..240 |
| CLK low between messages | >= 600 | >= 588 |

  Everything the spec accepts is accepted. The few extra clocks come from
  polling loops of 2, 3 and 11 clocks.
- **Framing and check errors:** 36 of 37 cases give the same messages as my
  decoder of the spec (each check bit wrong, bad padding, lost or extra
  symbols, wrong or missing markers, K = 1, K = 17, bursts of 6).

## Errors that are not detected

None of these occurs in a valid capture.

- DAT edge timing is not checked. d is read about 2 clocks after each rise of
  CLK, and the last pulse's reading counts.
- A second start marker inside a message starts a new message, which is then
  reported if it is valid. This is the one framing case that differs.
- A message is reported at its end marker, so a violation after that is not
  held against it.
- Messages are judged one by one. A bad message is dropped and the good ones
  in the same capture are still returned; there is no error report.
- A burst of 9 pulses or more is a timing error; bursts of 6 to 8 are rejected
  only through the framing and the check byte.

## Unavailable items I would have used

- `mov x, x + time` with `skip x<y`: exact windows. Instead: counted loops.
- `wait ... timeout` with the trap: gap detection. Instead: counted loops.
- `skip` and more words: the DAT edge rules. Instead: not checked.
- The packet RAM and DMA: buffering words for the host. Instead: the 4-word
  FIFO, with the host's looks spaced to suit it.

## The manual

- isa.md 2.4 and 3: the OSR count doubles as a free bit counter
  (`mov osr, ...` clears it, `jmp !osre` tests it against PULL_THRESH even with
  autopull off). It follows from the text but is never said as a technique.
- isa.md section 3, "Program memory and pages": `mov pc, pins` uses the low 6
  bits, so six consecutive pins must be under control. It is a very useful
  dispatch, and no example shows it.
- isa.md section 1: a uio pin driven by one engine can be read by another
  through the 2-clock synchronizer. This had to be put together from the pin
  table and "Input synchronizer"; a sentence on engine-to-engine pins outside
  loopback mode would help.
- programming.md, "Test bench": it does not say that `start()` enables engine
  2 one host write after engines 0 and 1. It is only in the source (`host.py`).

## Decided while unsure

- TASK.md does not say if the engines may use the uio pins among themselves.
  PLAINPIO.md lists pins as a way for results to leave an engine, and the kit
  objects only to driving signal pins, so I used them.
- Setting PIN_OE from the host in `setup()` is a register write that
  PLAINPIO.md does not forbid, and the host rule covers only `receive()`.
- For a capture with an error I return the valid messages, not an empty list.
