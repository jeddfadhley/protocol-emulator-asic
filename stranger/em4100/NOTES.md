# EM4100 on PEMU — notes

## Grade claimed: pass

Judge's last output line (`python3 stranger/judge.py em4100`):

    em4100: PASS  (5070073 clocks, decoder em4100)

The second judge (the real sigrok-cli) could not be run here: `sigrok-cli` is
not installed in this sandbox (`python3 -m pemu.sigrok_cli compare` fails
with FileNotFoundError). `--export` itself works. The decoder file is the same
one the stand-in runs, and the options are the decoder's own defaults, so I
expect the real decoder to agree. This has not been verified.

## Programs

| File | Instructions |
|------|--------------|
| `em4100_tx.pasm` | 53 words (wrap 0..46; one engine, one page) |

## What the firmware does / what the host does

- Firmware (engine 0, pin 8 = `uo_out[0]`) makes the whole 64-bit frame:
  9 header ones, the 10 rows with their even row parity, the 4 column
  parity bits and the stop bit. It also makes all of the Manchester timing:
  32 ticks per half bit, CLKDIV 399, so 25,600 clocks = 512 µs per bit. That is RF/64 at
  125 kHz, the decoder's defaults.
  - Row parity: `mov y, y + x` on each data bit, then output Y's bit 0.
  - Column parity: the CRC unit with `CRC_OUT` and `CRCPOLY = 0x1000`
    (left-justified CRC-4, polynomial x^4 + 1). Every `out x, 1` of a data
    bit XORs it into one of 4 rotating bits, so after 40 bits the top
    nibble is the 4 column parities. `mov osr, crc` then sends them MSB
    first, and the 5th bit (CRC bit 11, always 0) is the stop bit.
  - The row-end flag is read with `out x, 2`, so it is not fed to the CRC,
    because only `OUT n=1` feeds it.
- Host, besides feeding data: it sets the idle level high (`PIN_SET`, as in
  the example) and waits 2 bit times before sending. It feeds one FIFO word
  per row: `nibble << 12`, with bit 10 set on row 10 as the end-of-frame
  marker. The host computes nothing for the protocol: no parity and no
  framing.
- Scenario: 3 random 40-bit tag IDs from `rng`, sent back to back as
  continuous 64-bit frames. The expected texts are `Tag: %010X`, the "tag"
  annotation.

## Decisions and things that were unclear

- **Manchester polarity.** I first used 1 = low then high, which the
  decoder misread. In "active-high" mode, sigrok's em4100 decoder reads
  bit b as level b for the first half and !b for the second. It decodes on
  bit-boundary edges and on long pulses. I left the decoder options at
  their defaults and matched the firmware to it.
- **Stop bit needs a later edge.** The decoder emits a bit only at a later
  edge, so the stop bit of the last frame, and with it the Tag
  annotation, needs an edge after it. If the TX FIFO is empty after a stop
  bit (`skip txdata`), the firmware sends one extra 0 bit and rests high.
  Back-to-back frames get no extra bit. The decoder ignores 0s while it
  hunts for the header.
- **Idle level high.** The line idles high and the host waits before the
  first frame. If the line idled low, the first header's leading edge would
  read as an extra 1 before the 9 header ones, and the header would sync
  one bit early.
- **Feeding.** A `pull` that stalls mid-frame would stretch a half bit.
  The host's `send` keeps the 4-word FIFO full, and each row lasts 128,000
  clocks, so this never happens. I had to raise `send`'s `polls`, because
  the default 100k polls (300k clocks) is shorter than 4 rows.
- **Manual.** I found nothing missing. Two points took care:
  - isa.md 2.3 (CRC unit) does not say that `CRC_OUT` feeds only on
    `OUT dst, 1`. Section 2.3 says "every completed `OUT dst, 1`". I
    relied on that wording, confirmed it in model.py, and used `out x, 2`
    to skip feeding the CRC.
  - Section 3 says `jmp x--` decrements X "either way", so X ends at
    0xFFFF. That is why Y (cleared separately) holds the parity and X is the
    header counter.
- **Speed.** The model runs about 25k clocks/s here, so a judge run takes
  about 3.5 minutes. With 3 frames at the default data rate, the trace is
  5 M samples.
