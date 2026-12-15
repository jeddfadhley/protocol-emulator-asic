# RATIOSTROBE transmitter

**Claimed grade — pass** for all messages of 1 to 8 words, each 0 to 4095.
`tx.pasm` assembles to **58 instructions** on engine 0. No other engine runs.

## Host and firmware

I treated the list length as a message value. The host writes the raw length
n and the unchanged words to packet RAM and starts TX DMA. Including RAM_ADDR
and DMA0, this costs n + 3 writes. The host waits for one RX token before
reusing RAM. Firmware emits the token just after the frame ends. No host
operation schedules a wire edge.

The firmware subtracts one from n to form H. Y counts the full words still
to load, including CHECK. The OSR shifts left, skipping 13 bits for H or 4
for a full word. Each `out x, 3` then extracts the next most significant
digit. DMA has the whole message before the first pull, and has hundreds of
clocks to refill the FIFO before any payload pull.

The CRC register holds c shifted left by four bits. With polynomial
`0x0010`, one CRC step rotates c left by one and XORs the incoming bit
into its low bit. For each of H and the payload words, firmware feeds
one leading zero from the raw FIFO value, then the saved 16-bit value
MSB first. The latter has four leading zeros. The five zero steps give
rotl5, then twelve more rotations restore that orientation and XOR in the
12-bit value. The firmware rebuilds the seed on every frame.

## Timing

One tick is one sample. Internal loopback lets `mov pins, ~pins` toggle
only STB. SET addresses DAT separately. Starting 42 ticks after the STB
edge, eight iterations each take 18 + 32 + 8 + 1 + 1 = 60 ticks. The
conditional SET raises DAT only when Y = 7 - k, at tick 60(k + 1).
A cancelled SET takes the same time. DAT goes low 40 ticks later.

The loop ends at tick 522. The next STB edge is at tick 600 on all paths.

| Path | First tick of path | Ticks to next edge |
| --- | ---: | ---: |
| More digits in OSR | 539 | 32 + 29 |
| Load payload and update CHECK | 541 | 3 + 2 + 32 + 2 + 20 |
| Load CHECK | 541 | 32 + 3 + 24 |
| End frame | 540 | 32 + 28 |

There are 4n + 5 slots, so the final STB write always falls. The gap loop
alone takes 4 × (1 + 31 × 32 + 1) = 3976 ticks. Waiting for input can
extend the idle interval.

## Waveform checks

Run from the repository root.

```sh
python3 -B stranger/f02b/check.py
PYTHONPATH=sw python3 -B stranger/f02b/check.py --slow
```

The first command invokes `stranger/kit/run_tx.py` with the default tail
and checks its host-rule result. I masked the trace to bits 0 and 1 from
the reported setup clock, checked idle endpoints, consumed every edge in
order, derived each frame length from H, decoded digits with the integer
ratio test, and recomputed CHECK with shifts and XOR. I compared the
decoded messages in order and also required exact nominal slot lengths,
positions and widths. The worked example gave octal CHECK 5072.

| Model run | Frames | Slots | Total clocks |
| --- | ---: | ---: | ---: |
| Mixed lengths, extremes, zero and all-ones CHECK, seeded random data | 16 | 328 | 357742 |
| Maximum length, every digit in each payload and CHECK position | 16 | 592 | 516148 |
| Mixed batch with host accesses padded to 220 clocks | 16 | 328 | 375440 |

All slots measured 600 samples, all pulses 40, and all gaps 4052. Both
runner batches passed the write limits. The slow test also checked output
enables and sticky status bits. It approximates host latency on the model.
I did not run RTL or the two hidden decoders.

## Manual feedback and decisions

- **ISA §2.3, CRC unit.** The hard part was finding an XOR operation.
  The feedback equation suggested using polynomial 1 for a rotate with
  bit injection. The section specifies one-bit transfers but could say
  explicitly what wider transfers do. I confirmed in `sw/pemu/model.py`
  that only OUT with n = 1 clocks CRC_OUT. This makes it safe to use
  the same OSR for feeding CHECK and extracting digits.
- **Programming Chronium, Assembler / Instructions, and ISA §3, PUSH / PULL.**
  The syntax makes the blocking qualifier optional. I used explicit
  `block` so an empty FIFO always waits at frame start.
- **ISA §1, Loopback mode, and §2.5, Conditions, skip, wake and add.**
  I used the documented immediate readback and the full delay of a
  cancelled instruction. Both mattered for making a single slot loop
  work for either STB level and every digit.
