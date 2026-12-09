# graycode on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py graycode`):

    graycode: PASS  (13615 clocks, decoder graycode)

I also ran it with 20 other seeds (a scratch script in `.tmp/` that swaps the
beacon). All 20 passed. I could not run the second judge here: `--export`
works, but `pemu.sigrok_cli compare` stops with `FileNotFoundError:
'sigrok-cli'` because sigrok-cli is not installed in this sandbox. The
decoder runs unmodified, so I expect sigrok-cli to give the same result, but
I have not checked it.

## What it does

- `gray_tx.pasm` (engine 0) is a 4-bit absolute Gray-code encoder. Each TX
  FIFO word is a binary position from 0 to 15. The firmware turns it into
  Gray code with a jump table: `ISR = 2*pos`, then `mov pc, isr`, and the
  table entry is `set pins, gray(pos) [HOLD]` followed by `jmp main`. All 4
  code bits change in one SET, so they change on the same clock.
- Pins: 8 to 11 (uo_out[3:0]) are D0 to D3. CLKDIV is 9, and each position
  is held for 20 ticks (200 clocks, 4 µs), or longer if the FIFO runs dry.
- Message: 64 random steps from rng. Each step is d = ±(1..7). A step of
  |d| = 8 is half a turn, which the decoder shows as "±π" and does not
  count, so I left it out. The host adds d to the shaft position modulo 16
  and sends the binary position. That is the shaft's motion, not part of the
  protocol's encoding.
- ANNOTATION = `count`. The decoder writes a count annotation only when the
  next change replaces that count. So the expected texts are the count
  before each step: "0", c1, ..., c63. The count after the last step stays
  open and is never written.

## Instruction count

- `gray_tx.pasm`: 37 words (32 for the table, 5 for the main loop).

## Host work besides feeding data

None for the protocol. The host sends binary positions. The firmware does
the Gray encoding and all of the timing. The host does not set any idle
levels: the pins reset to 0, which is position 0.

## Hard, missing or unclear in the manual

- isa.md §3 (MOV ops) has no XOR, so b ^ (b >> 1) cannot be computed
  directly. I used a jump table instead. The manual has no worked example
  of a computed jump through `mov pc`. I built the address from §2.4 (the
  IN shift direction), the "Sources" table (`in osr, n` uses the low n
  bits) and the MOV destinations table (`mov isr` sets count = 0).
- isa.md "Sources": it does not say whether `in osr` uses up OSR bits. The
  model shows that it does not. My program does not depend on this.
- The start PC after restart (0) comes from the model's `restart()`. I did
  not find it stated in the manual. I put table entry 0 at word 0, so
  starting there is harmless: it drives code 0 and then enters the loop.
- What I chose, and why: I used 4 channels and multi-step moves rather than
  2-channel ±1 quadrature, because they test the decoder's whole phase-delta
  range. I picked `count` over `phase` because the accumulated count is the
  meaning of an encoder's output.
