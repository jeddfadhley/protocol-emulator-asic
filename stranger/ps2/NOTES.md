# PS/2 on PEMU: notes

**Claimed grade: pass.** The firmware computes the odd parity on-chip, so the
host gives no help.

Judge's last output line: `ps2: PASS  (597281 clocks, decoder ps2)`

The real sigrok-cli could not be run here because `sigrok-cli` is not
installed, so `pemu.sigrok_cli compare` stopped with FileNotFoundError. The
export step (`judge.py --export`) worked and printed PASS. The second judge
has not been run.

## Firmware

`ps2_dev_tx.pasm` is 13 instructions on engine 0, and engine 1 is not used.

- **Role.** The chip is the PS/2 device (keyboard or mouse) sending to the
  host. sigrok's decoder only reads this direction: it samples DATA on CLK
  falling edges and says "assume the device is the transmitter".
- **Pins.** DATA is uio[0] and CLK is uio[1]. Both are open drain:
  `PIN_OUT` stays 0 and the program drives `PIN_OE`. CLK uses side-set with
  `pindirs`, and DATA uses `set pindirs` and `out pindirs`. A released line
  reads high through the bench pull-up. Because of this the bus is idle high
  from reset and the host never writes `PIN_OUT`/`PIN_SET`.
- **Frame.** Each frame is a start bit (0), 8 data bits LSB first, odd
  parity and a stop bit (1). DATA changes in the middle of CLK high, 35 µs
  before the falling edge.
- **Timing.** CLKDIV 249 gives 5 µs per tick. CLK is low for 40 µs and high
  for 40 µs, so the clock runs at 12.5 kHz, inside the PS/2 range of
  10–16.7 kHz. Before each start bit CLK stays high for 60 µs.
- **Inverted data.** Open drain means a 1 in pindirs drives a 0 on the line,
  so the firmware inverts the byte itself with `mov osr, ~osr`.
- **Parity.** The CRC unit computes it. With `CRCPOLY = 0x8000` and
  `CRC_OUT` set, CRC[15] is the running XOR of the bits shifted out. Over the
  8 inverted bits that XOR equals the XOR of the data bits, which is the
  inverted odd-parity bit. That is exactly the pindir value to send, so the
  program uses `mov osr, ::crc` followed by `out pindirs, 1`. The firmware
  clears the CRC with `mov crc, null` at the start of each frame.

## Host

- Loads the program and sets the configuration: `out_right`, `crc_out` and
  `crc_poly=0x8000`, with set, out and side bases as above.
- Enables engine 0.
- Pushes one byte per TX FIFO word.

The host computes nothing else.

## Test

- `scenario` sends 8–16 random bytes from rng.
- It expects the `word` annotation texts `Data: xx`, where xx is lower-case
  hex as the decoder formats it.
- On 20 extra seeds every frame decoded correctly, and every parity
  annotation was `parity-ok`.
- I chose `word` as the ANNOTATION because it carries the message. The other
  field annotations, `Start bit`, `Parity OK` and `Stop bit`, are also
  present for every frame.

## Manual: hard, missing or unclear

- **isa.md §2.3 (CRC unit)** says "every completed `OUT dst, 1` feeds its
  bit" but does not say outright that `OUT PINDIRS` counts. I assumed it does
  for any destination, and the model confirmed it.
- **Parity.** Neither document mentions parity. The CRC unit used as a 1-bit
  LFSR (poly 0x8000) for parity is an idiom I worked out myself. A sentence
  in §2.3 would help.
- **ANNOTATION.** The judge's docstring calls ANNOTATION "the annotation
  class". It is matched against the annotation *id* (`word`), not the row
  name (`fields`). I only found this by reading `sigrok.texts`.
- **Delay field.** programming.md says that with `.side_set n` the delay
  field shrinks to `5 - n` bits. This means a maximum delay of 15 with one
  side-set bit, which set the tick length (CLKDIV 249).
- **Open-drain reads.** That a released uio pin reads high (pull-up) is in
  isa.md §1 for loopback only. For the bench I took it from
  `sw/pemu/periph.py resolve()`.
