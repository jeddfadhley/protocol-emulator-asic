# FlexRay on PEMU: notes

**Claimed grade: pass**

The judge's last output line: `flexray: PASS  (20820 clocks, decoder flexray)`

The second judge, the real sigrok-cli, could not be run here because
`sigrok-cli` is not installed in this sandbox. `judge.py --export` works. The
`pemu.sigrok_cli compare` step stops with "No such file or directory:
'sigrok-cli'". The stand-in runs the same, unchanged `decoder/flexray/pd.py`.

## What is sent

FlexRay static data frames on channel A at 10 Mbit/s, on pin 0 (uio[0], idle
high). The decoder runs with `bitrate = 10000000` and `channel_type = A`. Each
frame is:
TSS (6 bits low), FSS, then each byte as BSS (1, 0) plus 8 bits MSB first:
5 header bytes, 2·L payload bytes and 3 frame-CRC bytes. After that come FES (0, 1)
and at least 15 bits of idle, so the decoder sees the channel idle delimiter.
Every field comes from rng: PPI, sync, startup (only when sync is set), ID
1-2047, cycle 0-63, payload length 0-40 words and the payload bytes. The
reserved bit is 0 and NF is 1 (data frame). There are 8 frames per run.

The judged class is `data-byte` ("Data byte i: 0xhh"). I also checked the
other fields myself over 90 seeds plus edge cases: L = 0, L = 127 (the
maximum), ID 1 and 2047, cycle 0 and 63, startup set. In every case the decoder
showed the right ID, length and cycle, "Header CRC … (OK)" and "Frame CRC … (OK)"
for every frame, one CID per frame, and no CAS. Every edge on the bus falls on
the 5-clock bit grid, so no FIFO stall happened in the middle of a frame.

## Programs (instruction counts)

| file | engine | words |
|---|---|---|
| `flexray_tx.pasm` | 0 | 80 (runs from page 0 into page 1; every jump stays within its own page) |
| `flexray_hcrc.pasm` | 1 | 14 |

- **Engine 0** sends the signal and makes the **24-bit frame CRC** in the
  CRC unit's 32-bit mode: poly {0x5D6D, 0xCB00}, left-justified, fed by every
  `out pins, 1`. FSS and BSS bits go out with `set pins`, so they are not fed.
  The init 0xFEDCBA does not fit in a `set`. I found offline that V = 0xE636,
  H = 0 followed by three zero bits through the LFSR gives exactly {0xFEDC, 0xBA00}.
  So Y holds 0xE636, a configuration constant like the example's X = 7, and the
  firmware rebuilds the init state before every frame. The 8-bit loops use
  `PULL_THRESH = 8` and `jmp !osre`. `mov osr, osr` restarts the count for the
  second byte of a word. Before sending the CRC, the firmware saves it (V to OSR,
  H to X via `mov crc, crc swap`), because sending the CRC bits feeds them back
  into the unit.
- **Engine 1** makes the **11-bit header CRC** (poly 0x385 << 5, init
  0x01A << 5) with its own CRC unit. Each engine has one polynomial, so one
  engine cannot do both CRCs. Engine 1 puts the header CRC on pins 1-11.
  Loopback mode is on, so engine 0 reads them back without the synchronizer
  delay. Engine 0 uses IN_BASE = 3: `in pins, 9` takes HCRC[10:2] and puts it
  behind the length bits in the ISR. The pins are rotated by IN_BASE, so
  `mov osr, pins` puts HCRC[1:0] at OSR bits 15 and 14. Flag 0 means "HCRC
  ready". Flag 1 means "engine 0 has finished with the pins"; the host sets it
  once at the start.

## What the host does besides feeding data

It computes nothing. It loads and configures both engines, sets pin 0 high and
then drives pins 0-7 (PIN_OE = 0xFF), sets flag 1 once, and starts both engines
in loopback. Per frame it packs the rng's fields into FIFO words without
computing anything. Engine 0 gets `len<<9`, header bits 1-16, `cycle<<8` and
the payload words. Engine 1 gets header bits 1-16 and `len<<9`, so the same
header words go to both engines. The constants Y, CRCPOLY, CRCPOLY_X and engine
1's CRC preset are fixed configuration.

## Hard, missing or unclear in the manual

- **isa.md §3 "v5 pages"** explains page-local jumps well. The gap is in
  programming.md: it does not say that the assembler rejects a `jmp` to a label
  in another page ("use ljmp"). I learned that from asm.py. My 80-word program
  worked because every jump happens to stay in its own page.
- **isa.md §2.3**: I could not find a way to preload a 24-bit CRC whose init
  does not fit in one register, other than the host writing CRC/CRC_X. The manual
  does not cover per-frame re-initialisation by firmware. I worked out the
  "preload, then feed zeros" trick myself.
- **isa.md §2.5/§3, MOV source PINS**: the source table says PINS is
  "inputs rotated right by IN_BASE". I assumed this applies to `mov` as well as
  `in`, and it does in the model.
- **isa.md §2.3, "every completed `OUT dst, 1` feeds its bit"**: I took it that
  `out null, 1` feeds too (it does), and that wider OUTs (`out null, 2`,
  `out isr, 7`) do not.
- **isa.md §3a vs §4**: §3a says the packet RAM is 128 words, and v5 has 1,024.
  This is noted in place but is confusing. I did not use the packet RAM.
- **isa.md**: section 2.6 comes before 2.4 and 2.5, and "Restart" says ISR/OSR
  are reset while clarification 3 says they become 0. Neither mattered here.
- **Decisions**: I used 10 Mbit/s, the real FlexRay rate, at CLKDIV = 0 (5
  ticks per bit; the busiest slots use all 5 ticks). TSS is 6 bits. The FES is
  sent as 0 then 1, as in the FlexRay spec. pd.py's comment says "1 followed by
  0", but its code does not check this, and it needs the bit after the FES to be
  1 for a static frame. Only static frames are sent: no dynamic trailing
  sequence, no null frames.
