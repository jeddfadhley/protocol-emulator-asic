# usb_power_delivery on PEMU

## Grade claimed

**Pass with host help.** The host computes the CRC-32 of each message.

Judge's last output line:

    usb_power_delivery: PASS  (533898 clocks, decoder usb_power_delivery)

Annotation class checked: `header` (`H:xxxx`, one per message). I also
checked 40 other seeds with my own script. In every one, the decoder's `data`
(`[i]xxxxxxxx`), `crc`, `sop` (`SOP`) and `eop` (`EOP`) annotations all
matched the messages sent, and there was no warning. The decoder recomputes
the CRC-32 and warns `Bad CRC` on any mismatch, so one wrong bit anywhere in
a packet would fail the judge.

The second judge (real sigrok-cli) could not run here: `sigrok-cli` is not
installed on this Mac. `--export` works, and the `.sr` file and manifest are
written.

## Programs

| file | engine | words | what it does |
|------|--------|-------|--------------|
| `pd_bmc.pasm` | 0 | 21 | 64-bit preamble, Biphase Mark Coding of every bit onto CC1 (pin 8), closing transition, 82 µs inter-frame gap |
| `pd_sym.pasm` | 1 | 64 (25 code + 7 `nop` padding + 32 table) | framing: SOP K-codes (Sync-1 ×3, Sync-2), 4b5b encoding of every nibble (a jump table), EOP |

The two engines are linked by loopback (`CTRL.LOOPBACK`). Engine 1 puts a
5-bit symbol on pins 9..13 with `set pins` and raises flag 0. Engine 0 latches
it with `mov osr, pins`, and `wait 1 flag 0` clears the flag. Flag 1 means
"start a packet" (send the preamble). Flag 2 means "EOP was latched; close
the packet". Pins 9..13 (uo_out[1..5]) therefore also carry the symbols
outside the chip. The protocol itself uses only one pin (CC1 = pin 8).

Timing: CLKDIV 3 (80 ns tick). One bit is 40 ticks = 160 clocks = 3.2 µs
(312.5 kbit/s, inside PD's 270–330 kbit/s). A 1 has its mid-bit transition
at 20 ticks. At each symbol boundary, the last bit is 5 ticks longer (it
measures 180 clocks, or 80+100 clocks for a 1). That is still under PD's
longest UI (3.7 µs) and well inside the decoder's limits: half-bit ≤ 125
clocks, full bit 125–250. Intervals measured in the trace: 80, 92, 100 /
160, 172, 180 clocks.

## What the host does besides feeding data

- **CRC-32** (the help): `zlib.crc32` of the header and data objects. It is
  sent as the last two words, low half first. PEMU's CRC unit is a 16-bit
  LFSR (isa.md 2.3), and a 32-bit LFSR cannot be built from it. A software
  CRC-32 would need XOR on 32-bit values, which the ISA does not have, and
  there are no free words left in engine 1 anyway.
- **Length word**: the host sends one word before each message, the number
  of 16-bit words that follow minus 1. This is framing only. (The firmware
  could instead read the length from the header's object count, but it has
  no room left for that.)
- Setup: it loads both programs, sets the config registers, and enables
  loopback.

Everything on the wire is produced by the firmware: preamble, SOP
K-codes, 4b5b symbols, EOP, the BMC transitions and all their timing.

## Hard, missing or unclear in the manual

- **No subroutines, and execution always starts at PC 0** (isa.md 2.1, 4
  "Restart"). A 4b5b table needs two words per entry (`set pins, code` +
  `jmp back`). So `mov pc, x` has to land on even addresses, and those
  addresses cannot include 0. I solved this with `out x,4` / `mov x,~x` /
  `mov x,x+x` / `mov pc,x`: the low 6 bits are 62−2n, so the table fills
  addresses 32..63 in reverse order. The assembler has no `.org`, so I padded
  with `nop`s up to address 32.
- **The CRC unit is 16 bits only** (isa.md 2.3). That rules out the CRC-32
  that PD needs. That is the reason for the host help.
- **`mov x, x + x`** (adding a register to itself): section 2.5 says "add a
  source" without listing which sources are allowed. I assumed X is allowed,
  and the model agrees.
- **Loopback and the host SPI pins** (isa.md 1): "replaces the input of
  every pin". I assumed this means only the engines' `PIN_IN`, and that the
  SPI slave still reads `ui_in` directly. The model treats it that way. If
  it also took over ui_in[4..6] on silicon, the host could not talk to the
  chip while loopback is on.
- programming.md's instruction table writes `set flag, <n>`. I first wrote
  `set flag 1` without the comma, and the assembler reported "list index out
  of range", which does not point at the comma.

## Decisions I was unsure about

- Annotation class: I chose `header`, because it gives exactly one text per
  message, control and data messages alike. `text` (full text) includes a
  timestamp, so I could only predict it by measuring the trace. That felt
  like reading the answer back, so I did not use it.
- Message mix: random revision (r1–r3), roles, message ID, and 0–7 data
  objects with random 32-bit contents. Control-message types are chosen
  from the ones the decoder knows. An unknown control type makes the
  decoder raise a KeyError, which is a decoder limitation, not part of the
  protocol. Data types are taken from the decoder's table. Header bit 15
  (extended) is 0.
- CC2 is left unmapped. It is an optional channel, and the protocol needs
  only one CC wire.
- The inter-frame gap (82 µs) is enforced by engine 0. It does not depend
  on how fast the host feeds data.
