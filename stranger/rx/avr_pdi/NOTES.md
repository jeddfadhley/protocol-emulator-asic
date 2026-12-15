# Examiner notes: avr_pdi (receive round)

## Spec relied on (from memory, no network)
Atmel XMEGA AU Manual, Atmel-8331, chapter "PDI - Program and Debug Interface"
(chapter 30 in the revisions I know; section numbers vary by revision, so TASK.md
cites section titles):
- PDI Physical / Enabling: PDI_DATA held high longer than the external reset
  minimum pulse width, then PDI_DATA kept high for 16 PDI_CLK cycles; the first
  PDI_CLK cycle must come within 100 us.
- PDI Physical / Disabling: PDI_CLK slower than ~10 kHz counts as inactivity and
  disables the PDI.
- Frame Format and Characters: 1 start (0), 8 data LSB first, even parity,
  2 stop (1); IDLE = 12 high bits, BREAK = 12 low bits.
- Serial Transmission and Reception: data set on the falling PDI_CLK edge,
  sampled on the rising edge.
- Direction Change: guard time (CTRL.GUARDTIME, 128 idle bits after enable;
  codes 0..7 = 128, 64, 32, 16, 8, 4, 2, 2) before the device answers.
- PDI Controller / Instruction Set: LDS, LD, STS, ST, LDCS, REPEAT, STCS, KEY
  opcodes and size/pointer/register fields; little-endian multi-byte fields;
  REPEAT n repeats the next LD/ST n+1 times; NVM key 0x1289AB45CDD888FF.
- Register description: STATUS (NVMEN bit 1), RESET (0x59 holds reset; reads 1
  while held), CTRL (GUARDTIME[2:0]).
Uncertain: exact section numbers, and whether CTRL readback is exactly the
written GUARDTIME code (only matters for LDCS reply values, which are just
plausible data a monitor sees).

## Settings
- Decoder `avr_pdi`, channels reset -> bit 16 (ui_in[0]), data -> bit 17
  (ui_in[1]). No options exist.
- Annotation class `cmd-data`: one text per instruction with mnemonic,
  pointer/register, address and every data item (both directions). It carries
  all of the message; the per-byte classes carry less.
- Chip clock 50 MHz. Signals are 45k-120k clocks, far below 40 M.

## Messages
One message = one PDI instruction (instruction byte fields, address, data
items). Every opcode appears in every draw: base set LDS, STS, LD, ST, LDCS,
STCS, KEY, REPEAT+LD, REPEAT+ST, plus 1-3 random extra units, shuffled:
12-17 messages. Address width 1-4, data width 1-4, values biased to 0 and
all-ones (15 % each), pointer modes 0-2 (mode 3 is reserved, not sent; a
repeated access with mode 2 is changed to mode 1), registers 0-2 (3-15
reserved), REPEAT count width 1-4 with counts 0, 1, 2-15, 15 (larger counts
are legal but only make the signal long). STCS values: STATUS 0x00/0x02,
RESET any byte, CTRL 0-7. KEY always the real NVM key (the only one a real
programmer sends). REPEAT is always followed by LD or ST (as the spec intends,
and because the decoder carries the count to the next LD/ST only).

Replies: the chip only listens. LDS, LD, LDCS need the device's answer on the
same wire; the signal is what a monitor sees when the device answers normally
(guard time, then data characters), so the reply data is part of the message
(it is on the wire). LDCS replies follow the device state implied by earlier
messages. Payload bits: 8 (instruction byte) + 8 per address byte + 8 per
data byte, both directions.

## Timing (stimulus) and why
The spec fixes no PDI_CLK frequency: the programmer drives it, anywhere from
~10 kHz (Disabling) up to the device maximum. I fixed a nominal 1 MHz, a
common programmer PDI clock setting, as "the setting", and varied around it
by what real programmers do (no spec tolerance exists for a chosen rate):
- session rate 0.9-1.1 MHz (programmer clock dividers/rounding, RC clocks);
- each period +-5 % on top (bit-banged / USB programmers' jitter);
  so any period is 864-1167 ns (43.2-58.3 chip clocks);
- duty (high fraction) 40-60 % per period;
- PDI_DATA change 0-100 ns (0-5 clocks) after the falling edge (output delay;
  always well before the rising edge);
- idle bits between instructions 0-12 (up to one IDLE character), between the
  programmer's characters inside one instruction 0-2, none between device
  characters (hardware USART, back to back);
- guard time before device replies: set by the messages (128, or the last
  STCS CTRL), not by rng - it is the device's register, not sender timing;
- enable: both lines high 1000-2000 clocks (20-40 us, > reset pulse width,
  < 100 us), then 16-24 idle PDI_CLK cycles; after the last instruction
  2-12 idle bits (the decoder needs at least one falling edge after the last
  stop bit), then PDI_CLK stops high, 1000 clocks of idle.
No BREAK and no parity errors are sent (normal session; the decoder's BREAK
path also has a bug, comparing an int to '0').

## Corners
- `fast`: 1.1 MHz, every period -5 %, high 40 % (shortest high phase), data
  delay 100 ns, all idle counts at minimum.
- `fast_short_low`: as fast but high 60 % (shortest low phase).
- `slow`: 0.9 MHz, every period +5 %, high 60 %, data delay 0, all idle
  counts at maximum.
