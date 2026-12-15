# TLC5620 receiver on Chronium: notes

## Claimed grade: pass

The firmware does all the receiving: it follows CLK, takes DATA on every CLK
falling edge, recognises the LOAD falling edge and pushes the latched word.
The host only reads the words out of the packet RAM and splits each into its
fields with shifts and masks (`dac = w>>9 & 3`, `rng = w>>8 & 1`,
`value = w & 0xFF`; the low 11 bits of the word are A1 A0 RNG D7..D0, and the
host drops the bits above them: in 16-pulse framing those are the don't-care bits).

## Programs

- `tlc5620_rx.pasm`: **8 instructions**, engine 0, CLKDIV 0.
  IN_BASE = 9 (DATA at index 0, LOAD at 1, CLK at index 15, since pin waits wrap mod 16),
  JMP_PIN = 10 (LOAD). The loop is `wake !pin` + `wait 1 pin 15` (CLK high or
  LOAD low), then `jmp pin` tells which one happened. On a clock pulse it runs `wait 0 pin 15`, then
  `in pins, 1`. On LOAD it runs `push`, then `wait 1 pin 1`. The ISR keeps the newest 16
  bits (isa.md 2.4), so whether 11 or 16 pulses came, the last 11 bits are
  at bits 10..0 when LOAD falls. No instruction writes pins or pindirs, and
  there is no side-set, so the chip never drives a pin.
- RX DMA channel 0 (wide form, `DMA0_COUNT` = 0x7FF) copies every pushed
  word into the packet RAM as a 1,024-word ring. The FIFO is therefore
  emptied at wire speed and the slow SPI port is never on the critical path.
  The host polls `DMA0_ADDR` every 100,000 clocks (and once after the signal
  ends) and reads the new words via `RAM_ADDR`/`RAM_DATA`. Host cost: about one
  read per message plus one per poll, and one write per poll that finds new data.

## Timing argument

- DATA sampling: if CLK is first sampled low at edge k, `wait 0` completes
  at k+2 and `in pins,1` (k+3) sees the level sampled at edge k+1. DATA
  hold is >= 3 clocks after the fall, so this is still the old bit (margin
  about 2 clocks). DATA setup is >= 3 clocks before the fall, so the bit is
  already stable.
- Narrowest pulses (3-clock high or 3-clock low): after the fall the loop
  is back in `wait 1` within 3 ticks, before a 3-clock low ends. After
  `wait 1` it is in `wait 0` within 2 ticks, before a 3-clock high ends. All waits are level waits,
  so a late arrival cannot miss an edge as long as the level is still
  present.
- LOAD: CLK is low whenever LOAD is low, and the next CLK rise comes >= 3
  clocks after LOAD rises, so the two never compete.

## How I checked it

`gen.py` (here) builds sender signals from TASK.md's rules alone. It
self-checks each signal with an independent falling-edge/LOAD decoder before writing it.
Messages are random; 11- and 16-pulse framing is mixed per message, with
random don't-care bits. I ran it through `stranger/kit/run_receive.py`, with and without
`--slow 220`:

- corners `random`, `fast` (1.0 us cycles, 60-80 ns high, minimum
  LOAD gaps, 60 ns LOAD-to-CLK, 260 ns LOAD), `slow` (10 us nominal at
  +20 % = 12 us cycles, 10 us byte pause, 10 us to LOAD, 2 us LOAD, 20 us
  to the next CLK), `narrowhi` (every CLK high 60 ns), `narrowlo` (every
  CLK low 60 ns), `mixed`;
- 6 seeds x 30 messages each, x 2 host speeds = 72 runs, all exact, rules OK;
- 1,100 messages at the fast corner with `--slow 220` (wraps the 1,024-word
  ring): all 1,100 exact, 1,106 reads (limit 26,464), 6 writes;
- 1 message: exact.

The data-change instant was drawn from {earliest (fall + 60 ns), latest
(next fall - 60 ns), random} in every cycle. Together the runs cover the whole timing range that TASK.md gives.

Not checked: the RTL itself (only the reference model is available here).
The SPI cost is simulated with `--slow 220`.

## Manual: hard, missing or unclear

- isa.md section 3, "WAIT sources": `edge` waits reach only IN_BASE+0..7,
  while `pin` waits wrap mod 16. That is why CLK sits at index 15 and I use
  level waits. Neither guide says this outright for the edge form.
- isa.md 2.5 / programming.md "Conditions": `wake !pin` is a valid
  condition, but no example shows it. I relied on the table and on the assembler.
- isa.md 3a: it is not stated whether the RX DMA channel's `ADDR`, read by the host
  (0x72), counts only words already written to the RAM. I assumed yes. To be
  safe, the host also polls once more after the signal ends.
- Packet-RAM retention through reset is documented (Overview), so the host
  reads only words that DMA has written.

## Decisions taken without certainty

- I return one message per LOAD falling edge. A LOAD pulse with fewer than 11 bits
  clocked since the previous one would still produce a word (the ISR's
  leftover bits). TASK.md never sends that.
- The receive loop ends at `info["clocks"]` + 2,000 clocks and returns
  whatever was received (no padding or truncation to `info["messages"]`).
