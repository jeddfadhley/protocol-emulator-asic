# SQUISH transmitter

**Claimed grade is pass.** Engine 0 runs `squish.pasm` at origin 0 in
29 words. Engines 1 and 2 use zero words. The total of 29 fits in one
shared 32-word instruction memory.

## Host and firmware

I treated the byte count as a message value. The host writes that count
and the bytes in big-endian pairs to the TX FIFO. For odd lengths the
unused low half of the last word is zero. This costs 1 + ceil(N/2) writes
for N bytes. The host waits for one RX acknowledgement per message. It
does no symbol calculation, framing or timing. SQUISH has no checksum.

Engine 0 enables the DATA driver at its reset level of zero during setup.
With loopback, `mov pins, ~pins` flips just pin 0. Either idle polarity is
valid, so the firmware leaves the closing level unchanged between messages.
It blocks for the count and first payload word before starting a 256-clock
idle loop. This guarantees the gap even if the next message is ready.

The ISR holds the byte count shifted left three places and then counts
down in bits. The OSR shifts MSB first with 16-bit autopull. Each new
message explicitly pulls its count, discarding any leftover padding.
A refill during transmission is at least 16 data symbols (640 clocks)
after the previous one. At about 220 clocks per access there is room for
a status read and a write in that interval. The four-word FIFO can also
queue ahead. Waiting on the initial payload pull happens entirely in idle.

Y holds the previous length minus 8. The firmware tests both walls before
testing for zero remaining bits, so even the last bit can force a snap.
A snap resets Y to 4 without consuming data. Otherwise a zero decrements
Y and a one increments it. I would have used the unavailable add
instruction for increment. Instead the firmware complements Y, decrements
it with `jmp y--`, and complements it again. The shorter path uses a
delay to match the four ticks of the longer path.

With CLKDIV zero, count the flip as clock 0. Both wall paths reach
`snap` at clock 4, as does the opening flip after its delay. The data
paths reach the length update at clock 9. All paths enter `time_symbol`
at clock 13. The copy to X takes 22 clocks including delay. The loop
executes Y+1 times at five clocks each, including its final fall-through.
The free wrap puts the next flip at 35 + 5(Y+1) = 5(Y+8) clocks.

## Checks

From the repository root, run

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=sw python3 stranger/squish-tx/check.py
```

The script runs `pio_check.py` with `run_tx.py --trace`. It uses the level
at setup return as the baseline, extracts changes of bit 0, splits at
gaps of at least 250 clocks and checks the final idle against the reported
end clock. It requires exact multiples of five clocks, stricter than the
one-clock tolerance. It checks the reference, length range, steps, snaps,
final length and bit count, then decodes MSB first and compares every
message in order. It also compares all flip offsets for [240] to TASK.md.

- Both host and plain-PIO rules passed. The model decoded 284 messages
  with 4,802 exact symbols in 465,992 clocks. Minimum gap was 277 clocks.
  Cases included all 256 single bytes, the examples, seeded random data
  at every length and long runs targeting both walls and rapid refills.
- A second model run charged 220 clocks per host read or write. It decoded
  28 messages with 2,402 exact symbols in 293,384 clocks. Minimum gap was
  1,380 clocks. This checks FIFO supply under slower host traffic. I did
  not run RTL or the hidden decoders.

## Manual feedback and decisions

- The "Test bench" table in docs/programming.md lists `start(mask)`
  without the loopback argument. I used `start(1, loopback=True)` as
  defined in sw/pemu/hostapi.py and the readback semantics in docs/isa.md
  section 1, "Loopback mode".
- "Test bench" gives 204 clocks per RTL access. TASK.md says about 220,
  so I used the slower figure in the extra model check.
- The hardest part was fitting both the length arithmetic and the timing
  loop into the scratch registers. Section 3, "JMP conditions", specifies
  the unconditional decrement, and section 2.1 specifies free wrap. Those
  two details let X serve as a temporary bit counter, a bit and finally
  the delay counter without losing Y or introducing an extra clock.
