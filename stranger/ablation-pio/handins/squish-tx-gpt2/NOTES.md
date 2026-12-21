# SQUISH transmitter

**Claimed grade — pass** for all 1–16 byte messages.

| Program | Engine | Instruction words |
| --- | --- | ---: |
| `squish.pasm` | 0 | 27 |
| Unused | 1 | 0 |
| Unused | 2 | 0 |
| Total | | 27 |

The program fits in one shared 32-word memory. It loads once at origin 0.

## Host and firmware

I treated the list length as message metadata. The FIFO receives the byte
count followed by the unmodified bytes in pairs, first byte in the high
half of the word. An unused final low half is zero. This takes
`1 + ceil(bytes / 2)` writes. The firmware multiplies the count by eight,
shifts out individual bits MSB first, and ignores padding. The next
unconditional pull replaces any padding. The count never appears on DATA.
The firmware does all signalling and framing. SQUISH has no checksum.
`finish` only waits for an empty FIFO and a stall at the count pull.

The first instruction enables the pin 0 driver at the reset level of zero.
Loopback lets `mov pins, ~pins` toggle just that pin. The closing level is
held through idle, since either polarity is legal. The first payload word
is pulled before the opening flip. The gap loop alone costs 256 clocks,
even when the next message is queued.

X holds the symbol length minus eight. The unavailable ADD would have
helped on a one bit. Instead, inverting, decrementing, and inverting X
again gives X + 1. A zero bit uses a decrement with two delay clocks.
Both paths take three clocks. The wall checks precede the bit-count
test, so even a final wall produces a snap before the closing flip.

With CLKDIV zero the time from a flip to `duration` is always 34 clocks
when another symbol follows.

| Path | Clocks |
| --- | --- |
| Reference | 30 + 4 |
| Lower wall to snap | 23 + 1 + 6 + 4 |
| Upper wall to snap | 23 + 3 + 4 + 4 |
| Data | 23 + 3 wall checks + 2 count instructions + 3 save/shift/test + 3 update |

Copying X into Y takes one clock. The delayed decrement loop takes
`5 * (X + 1)` more, including the final untaken branch. The next flip
therefore occurs exactly `40 + 5 * X` clocks after the previous one.

I would have used packet RAM and DMA to prevent a mid-message stall.
Instead, autopull consumes a word every 16 payload bits. Two consecutive
data symbols take at least 85 clocks together, since two eights cannot
be adjacent. Thus there are at least 680 clocks between successive
16-bit payload refills, with snaps only adding time. At about 220 clocks
per access there is room for a status read and a write even with one
extra poll. The four-word FIFO gives further margin.

## Verification

From the repository root, the retained test can be run with

```sh
d=stranger/squish-tx
python3 stranger/kit/pio_check.py stranger/kit/run_tx.py squish-tx "$d/cases.json" --trace "$d/trace.txt"
python3 "$d/check_trace.py" "$d/cases.json" "$d/trace.txt" 44 171779
```

The last two arguments are the setup return clock and total clocks printed
by the runner. Both the host rule and plain-PIO rule passed. The checker
takes bit 0 at setup as the initial level and groups later flips at gaps
of at least 250 clocks. It requires exact multiples of five, verifies the
reference, steps, snaps, final symbol, bit count and tail, then compares
the reconstructed bytes and message order with the input.

- The retained 16 messages gave 1,151 exact symbols, a minimum gap of
  290 clocks and a tail of 100,289 samples. I also computed expected
  spacings directly from the input and matched all 1,167 flips. The
  first two frames reproduce the two TASK.md examples.
- Separate runner captures covered every single-byte value, seeded
  random data at each length 1–16, and 16 full-length messages including
  runs near each wall. All decoded exactly.
- I repeated the latter two sets together on ModelBench with reads and
  writes padded to 204, 220 and 256 clocks per access. Each run decoded
  3,494 exact symbols with no TX overflow. This checks sensitivity to host
  speed. I had no RTL run or judge decoders here.

## Manual and decisions

- The `docs/programming.md` “Test bench” table lists `start(mask)` without
  the loopback argument. I used `start(1, loopback=True)` after checking
  `sw/pemu/hostapi.py` and the readback semantics in ISA §1.
- The same section gives 204 clocks per RTL access. TASK.md says about
  220. I used the slower estimate for FIFO planning and tested both,
  plus a larger margin.
- The tricky part was distinguishing the ISR's shift count from its
  contents. ISA §§2.4 and 3 specify that `out isr, 16` fills the register
  and that subsequent INs keep the newest 16 bits even at count saturation.
  With autopush disabled, `in null, 3` therefore shifts the byte count
  left three places without sending anything to the host.
