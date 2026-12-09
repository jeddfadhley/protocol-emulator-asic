# stepper_motor on PEMU

**Claimed grade: pass**

Judge's last output line:

    stepper_motor: PASS  (47958 clocks, decoder stepper_motor)

The second judge (real sigrok-cli) could not be run here: `sigrok-cli` is not
installed in this sandbox. The `--export` step itself worked.

## Firmware

`stepper.pasm` has **11 instructions** and runs on engine 0 at CLKDIV 0.

- STEP is pin 8 (`uo_out[0]`), driven with `set pins`. DIR is pin 9 (`uo_out[1]`), driven with `out pins, 1`.
- Each move is two words:
  - word A: bit 0 is the direction, bits 15:1 are steps − 1.
  - word B: the half-period H. The engine keeps it in the OSR and copies it into Y once for each half-pulse.
- Inside a move, one step takes 2H+7 ticks from rising edge to rising edge. The step pulse is high for H+3 ticks.
- Going from one move to the next adds 4 ticks (`pull`, `out`, `out`, `pull`). DIR changes only while STEP is low, at least H+4 ticks before the next rising edge.

## What the host does besides feeding data

- It clears STEP and DIR to 0 with `PIN_CLR` before the start. This sets the idle level.
- It writes every move's words into the packet RAM and starts DMA channel 0 (legacy `DMA0`, 2 words per move, at most 40 words). This is data feeding: the host computes nothing the protocol needs. The DMA keeps the TX FIFO full, so the engine never stalls and every edge lands on a clock that can be predicted.

## The messages

- `rng` gives 10 to 20 moves. Each move has a random direction, 1 to 12 steps, and H from 5 to 400. At 50 MHz that is about 61 kHz down to 3.1 kHz.
- The checked class is `position`. The decoder starts showing positions at the second rising edge, and each one is the position *before* that step. Its first (long) text is `"<n> steps"`.
- I also checked the `speed` class against `50e6 / (clocks between rising edges)` with the decoder's own `%0.0f` format. Position and speed both matched exactly on 30 extra seeds (my own check script, not the judge).

## Hard, unclear, or decided

- The manual was enough for this protocol. It is only an edge plus a level, so nothing in the ISA was missing.
- **Which annotation class to judge.** The decoder has two classes, and the judge checks only one. I chose `position` because it carries the content I send (the direction of every step). The speed values are right as well (see above).
- **Text form.** `sigrok.texts` takes the first text of each annotation, which is the long form with the unit (`"-3 steps"`). My first run expected the bare number and failed. I found this from the judge's output, not from the manual.
- **DMA instead of `bench.send`.** Host polling over `send` could leave the FIFO empty between moves. That would stretch one step period, which changes only the speed values, not the positions. To keep the timing exact I used the packet RAM and DMA (isa.md 3a). The legacy `DMA0` register limits COUNT to 254 words, which is plenty here.
- **Strap and reset.** The bench leaves `ui_in[7]` low, so pins 8 to 14 start low anyway (isa.md section 1). The `PIN_CLR` write is only there to be safe.
