# usb_power_delivery on PEMU

**Claimed grade: pass.** The firmware produces every part of the signal and
all of its timing. The host only loads data and starts DMA; it computes
nothing the protocol needs.

Judge's last output line:

    usb_power_delivery: PASS  (667079 clocks, decoder usb_power_delivery)

I also ran 12 other rng seeds through the same decode with my own harness.
All 12 passed, at 10 messages each. In those traces every CC edge interval
inside a packet is exactly 84 or 168 clocks, so the timing is exact.
`--export` writes the `.sr` file. sigrok-cli is not installed on this
machine, so I could not run the second judge (real sigrok-cli) here.

## Firmware: `pd_tx.pasm` (one engine, engine 0)

- 142 instruction words over pages 0-2. Of these, 129 are reachable
  instructions (each `ljmp` counts as 2 words) and 13 are `nop` padding to
  page boundaries.
  - Page 0 (62 used): entry (`pull`, `ljmp`), the 5-bit BMC emitter (27),
    and the 4b5b table (16 x `set x, code` / `jmp emit`).
  - Page 1 (53 used): the control code. Return points sit at page-relative
    addresses 0-31, so `set y, imm` can reach them.
  - Page 2 (14 used): CRC preset and the 64-bit preamble.
- What it does on chip:
  - Preamble.
  - SOP: Sync-1 x3, then Sync-2.
  - 4b5b encoding of every nibble: `mov isr, ~null`, `in osr, 4`,
    `in null, 1` gives index `1nnnn0`, then `page 0` and `mov pc, isr` jump
    into the table.
  - CRC-32 over the header and data objects. This uses the CRC unit in
    32-bit mode with polynomial 0x04C1/0x1DB7, preset by firmware, fed by
    `out null, 1`. The FCS is read out with `SHIFT.CRC_FCS` and
    `mov crc, crc swap`, and sent as 8 more 4b5b symbols.
  - EOP, the final edge, then a return to idle low.
  - BMC (biphase mark coding): `mov pins, ~pins` at every bit start, and a
    `skip !xneg`-guarded toggle at mid-bit for a 1.
- Timing: CLKDIV 3, so one UI (half a bit) is 21 ticks = 84 clocks and a
  bit is 168 clocks: 297.6 kbit/s, inside PD's 270-330 kbit/s.
  - Every path back from the emitter is padded to the same 18 ticks, so
    no bit is stretched.
- The end of a packet is detected when the TX FIFO runs dry while DMA is
  feeding it (`skip txdata`). At the end the engine raises flag 0.

## What the host does (`attempt.py`)

- Sets up the engine:
  - Pin 8 is CC1. OUT, SET and IN base are all pin 8.
  - OUT_RIGHT, CRC flags and polynomial as above.
  - The pin starts low.
  - **CTRL.LOOPBACK** is on, so the engine can read back its own CC level
    for the toggle. This keeps Y free to hold a return address.
- For each message:
  1. Writes the 16-bit words into packet RAM: header first, then each
     32-bit data object, low half first.
  2. Starts DMA0 with that word count.
  3. Polls FLAGS bit 0, then clears it.
- The host computes no CRC, no encoding and no timing.

The messages are 10 data messages. Each header is random, with its
object-count field set to the random 1-7 objects that follow. The objects
are random 32-bit values. The texts checked are the decoder's `data`
annotations, `[i]xxxxxxxx`. The header is also covered: a wrong header bit
would trigger the decoder's CRC warning, and any warning fails the judge.

## Decisions and doubts

- **Which annotation class.** The decoder puts parts of a message in
  several classes. I chose `data` because it carries the random payload
  verbatim.
  - `text` (fulltext) includes a timestamp, which I judged too fragile to
    predict.
  - `payload` depends on cross-message decoder state (`cap_mark`).
  - Control messages (0 objects) are left out: they have no `data`
    annotation, and random control types above 21 would crash the
    decoder (a KeyError in `CTRL_TYPES`).
- **The decoder's timing.** The decoder's "UI" is half a bit. A 0 is an
  interval over 125 samples (up to 250). A half-1 is an interval of at
  most 125 samples. More than 250 samples ends a packet.
- **The final edge.** After the EOP a final edge is needed so that the
  last bit is measured. After that, the firmware returns the line low 384
  clocks later. That is more than 3 UI, so it adds no bit.

## Manual gaps I hit

- **docs/programming.md "Assembler", and isa.md "v5 pages".** Neither
  says that `page n` followed by `jmp label` is rejected for a label in
  another page ("use ljmp"), or that there is no `.org`.
  - I placed code in pages by padding with `nop`s.
  - `attempt.py` asserts the label addresses.
- **isa.md 2.3 "CRC unit".** It says `OUT dst, 1` feeds the CRC, but not
  whether destination NULL counts, or that `out ..., 4` does not feed it.
  I had to rely on the model for both (`model.py`: `crc_out and n == 1`).
- **isa.md section 3, MOV ops (`mov crc, crc swap`).** It does not say
  whether CRC_FCS changes what `mov osr, crc` reads after a swap. I
  assumed it reads `bitrev16(~V)` of the new V, and the CRC check passing
  confirms this.
- **isa.md section 1, loopback.** It says inputs are replaced but does not
  explicitly say that the pads still drive. They do (checked in the trace).
- **isa.md 2.4.** `IN` of an n-bit source "uses the low n bits", and with
  OUT_RIGHT the next bits to go out are the OSR's low bits. That makes
  `in osr, 4` a non-consuming peek at the next nibble. The manual never
  says this outright; I inferred it.
