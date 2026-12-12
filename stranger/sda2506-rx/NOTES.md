# SDA 2506-5 receive (bus monitor) — notes

## Claimed grade: pass

The firmware finds the CLK/CE# edges, takes each bit (DATA at the rising CLK
edge during shift-in; the memory's DATA just before each falling edge during a
read), takes the write/erase selector (DATA after CE# falls) and assembles the
fields into two 16-bit words per command. RX DMA channel 0 writes those
words into the packet RAM as a 1024-word ring. The host only reads the DMA
address and the RAM words, then splits them into fields with shifts and masks.
It maps the C bit and the selector bit to the `op` name, which is just naming
a field. The host never reads PIN_IN, writes nothing while receive() runs,
and never needs to empty a FIFO quickly.

## Programs

- `sda2506_rx.pasm`: 28 instructions (28 words), engine 0, CLKDIV 0, one page.

Configuration: IN_BASE = 9, so in a PINS snapshot bit 0 = DATA, bit 1 = CE# and
bit 15 = CLK. JMP_PIN = 10 (CE#), IN_RIGHT, no autopush, PULL_THRESH = 8. The
OSR count is the read-bit counter. No pin is ever driven: PIN_OE stays 0 and
the program has no OUT/SET to pins or side-set.

Word layout:
- word 1: bit 15 = C, bits 8-14 = A0..A6, bits 0-7 = D0..D7 (write only).
- word 2: read: bits 8-15 = D0..D7 from the memory. Program: the PINS
  snapshot about 1.3 us after CE# fell, where bit 0 = DATA (0 write, 1 erase).

## How I checked it

`gen.py` (here) is my own sender, written from TASK.md. Signals were played
with `stranger/kit/run_receive.py`, mostly with `--slow 220`:
- corners `fast` (every time at its minimum: 5 us CLK high/low, 5 us CE#
  setup/hold, 5 ms programming, 5 us gaps, DATA 1 us after the falling edge,
  memory output delay 0.5 us, memory releasing DATA 1 clock after the falling
  CLK edge), `slow` (every time at its maximum: 20 us, 10 ms, 100 us gaps,
  DATA 1 us before rising, 2 us output delay), `mix` (each time at min or max
  at random) and `rand` (uniform over the ranges). In `rand`, the
  write/erase DATA level sometimes changes on the same clock as CE# falls.
- 4 corners x 6 msgs, 6 seeds x 8 msgs (slow host), 1-message runs at fast
  and slow, 20 random msgs, and 600 read-only msgs at the fast corner with
  --slow 220. The last one tests the RAM ring wrapping past 1024 words:
  1226 reads against a limit of 14464.
- Every run returned every message right and in order, with the rules OK.
  Host reads were about 2 per message plus about 1 poll per 200k clocks, far
  under 4W+64. Host writes were 0.

## Decisions / unsure

- Read data: TASK.md says to sample at the falling edge, and that the memory
  holds the bit "until after" it. I did not want to depend on how long that
  hold is, so the firmware loops while CLK is high, keeping the previous PINS
  snapshot. It uses the last snapshot taken with CLK high, 2 to 4 clocks
  (≤ 80 ns) before the fall is seen. That is ≥ 3 us after the memory's
  latest output time. This works even if DATA is released 1 clock after the
  falling edge.
- Write/erase: I sample DATA about 64 clocks after CE# is seen low, not on
  the edge itself, because TASK.md says DATA keeps that level through the
  programming time.
- I do not count bits. The op comes from C (the last bit before CE# falls)
  and from the selector. A write's 16 bits land as a whole word, and the 8
  bits of a read or erase land in the top byte of a cleared ISR.
- Out of spec, not handled: a read cut short by CE# before 8 pulses would
  leave the firmware waiting for CLK, and the words would get out of step.
- My host waits for 2 x messages words, or until signal length + 50k
  clocks.

## Manual

- isa.md 2.5/3: `skip !xneg` together with IN_BASE rotation (CLK at bit 15)
  was the neat trick. The manual does not say outright that `mov x, pins`
  gives all 16 rotated pins, but "Sources: 0 PINS (inputs rotated right by
  IN_BASE)" implies it, and the model agreed.
- isa.md 3a: it is not stated whether the DMAn_ADDR read value is "next word
  to write". I assumed it is, and the tests confirmed it.
- isa.md 2.4 / 3: the manual does not spell out whether `in pins, 16` with
  IN_RIGHT leaves the ISR equal to the snapshot. I only use its bit 0, which
  is safe either way.
