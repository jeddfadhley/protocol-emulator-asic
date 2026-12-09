# I2C controller on PEMU: notes

## Grade claimed: pass

Judge's last output line:

    i2c: PASS  (77930 clocks, decoder i2c)

The real sigrok-cli is not installed here, so I could not run the second
judge. `judge.py --export` wrote the .sr file and the manifest without errors.
I also ran the attempt with 40 other seeds (`check_seeds.py`, a scratch
script): all 40 PASS on the stand-in, with no warning annotations.

## Programs

| File | Instructions |
|------|-------------:|
| `i2c_tx.pasm` | 28 (one engine, engine 0) |

- SDA = uio pin 0 and SCL = uio pin 1, both open drain. PIN_OUT stays 0 and
  the firmware pulls a line low by driving its direction. SCL uses
  `.side_set 1 pindirs` and SDA uses `out pindirs` / `set pindirs`.
- The firmware creates every protocol event: START, repeated START, 8
  data bits MSB first, the released ACK slot, and STOP. SDA changes only
  while SCL is low, one tick after SCL falls. A bit is 3 ticks low and
  3 ticks high. Each high phase waits for SCL to read high, so clock
  stretching works. With CLKDIV = 24 a tick is 0.5 µs, so a bit is 3 µs
  (about 333 kHz). The low phase (1.5 µs) and the high phase (1.5 µs) both
  meet the Fast-mode minimums.
- The firmware inverts the host's word (`mov osr, ~osr`) because pindir 1
  means low. The host sends plain data.
- The firmware pushes the ACK slot level to the RX FIFO with `push noblock`.
  The host pops these values to keep the FIFO empty but does not need them.

## What the host does besides feeding data

It does nothing else. Each TX word is `START<<15 | byte<<7 | STOP<<6`,
which packs one byte with two framing flags. The host computes no
checksums or timing, and it never touches the pins after setup (PIN_OUT
and PIN_OE are left at reset, so both lines idle high on the pull-ups).

The stimulus from the other side is the shipped `I2cTarget` model
(`sw/pemu/periph.py`) at an rng-chosen 7-bit address. It drives the ACK
bits. Transfers go to its address (ACK) or, about 30% of the time, to
another random address (NACK; the decoder still shows the data bytes as
writes). About 30% of transfers have a repeated START with a second
address. Addresses are drawn from 0x08–0x77, which avoids 0x78–0x7F (the
10-bit prefix 11110xx would change how the decoder parses the address).

ANNOTATION = `data-write`: the expected list is `Data write: XX` for each
data byte from rng, in order. The decoder also shows the matching Start /
Sr / Address write / ACK / NACK / Stop annotations (checked by hand for
seed 0).

## What was hard, missing or unclear in the manual

- **Side-set during stalls** (isa.md 2.1): "side-set pins are written on
  every tick on which the instruction is evaluated, including stalled
  ticks". This means a blocking `pull` keeps driving its side value.
  Because the idle level of SCL differs between "bus free" (released) and
  "inside a transfer" (held low), I needed two `pull` sites with different
  side values. The manual states the rule, but it does not call out this
  consequence for open-drain protocols.
- **Polarity of side-set pindirs** (programming.md, Tips → Open-drain):
  the manual says only "Side-set can drive directions too". I took
  `side 1` to mean direction = 1 = drive (low, with PIN_OUT = 0), and the
  trace confirmed it.
- **`wait 1 pin` right after releasing SCL in the same instruction's
  side-set**: the input synchronizer (isa.md section 1, clarification 1)
  means the first evaluation still sees SCL low. With CLKDIV = 24 the wait
  completes on its second tick, so the "high" phase is wait (2) + one
  more instruction. I relied on that count; it is consistent with the
  clarification.
- programming.md lists `i2c_master.pasm` as an example, but that file has
  been removed for this test (as the brief said). I wrote everything here
  from isa.md and the examples `onewire.pasm` and `mdio.pasm`.
- **A decision I was unsure of**: only write transfers are generated. The
  judge reads one annotation class, and the controller's own transmitted
  content is the data it writes. The firmware would need a read path
  (release SDA for 8 bits, then drive ACK/NACK) to produce `Data read`.
  I did not add one.
