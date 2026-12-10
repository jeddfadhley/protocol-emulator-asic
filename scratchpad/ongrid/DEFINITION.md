# On-grid: definition

Draft for measurement only. Not for the site or docs.

## Terms

- **Tick**: one engine step (one clock at CLKDIV 0, CLKDIV + 1 clocks otherwise).
- **Channel**: one output bit the engine writes: a PIN_OUT bit or a PIN_OE
  (direction) bit. Open-drain programs signal on OE channels.
- **Edge**: a change of a channel's value from one tick to the next.
- **Configuration** (not data): the program, CLKDIV, the pin map, the
  SHIFT settings (autopull, autopush, thresholds, CRC_IN/CRC_OUT), TIMEOUT,
  CRCPOLY, and X, Y, CRC as the host sets them before the start.
- **Data**: the values of TX FIFO words, the input-pin levels read by
  `in`, `mov`, `jmp pin` and `skip pin`, and anything computed from them
  (X, Y, CRC, ISR, OSR, TIME, MAC results).
- **Environment**: when input pins change, when the host or another engine
  sets or clears flags, and when TX words arrive and RX words are taken.

## Anchors

An anchor is an environment event that restarts the grid. Only these count:

1. restart (tick 0);
2. the completion of a `wait`, a blocking `pull` or `push`, an autopull
   `out` or an autopush `in`, **if it stalled on the tick before** (an
   instruction that completes on its first evaluation is not an anchor: the
   data could otherwise move when it is reached, and the anchor would hide it);
3. a wait's timeout trap;
4. a `jmp`/`skip` on a flag or a FIFO level whose outcome differs from its
   previous outcome (a polled environment change).

`mput`/`mget` stalls are internal and never anchor. A decision on data never
anchors.

The anchor site is (kind, pc). Offsets are counted from the anchor's tick;
the anchor instruction's own write on that tick is offset 0.

**Frame anchors** (a weaker variant, reported separately): the above, plus
the completion of every explicit `pull`, stalled or not, i.e. the start of
a new host command, byte or frame. This is meaningful only where the
protocol allows a pause or a resynchronisation at that point: clocked buses
(I2C, SPI, JTAG, SWD, MDIO, where the clock may stop) and byte-framed lines
whose receiver resynchronises on every start bit (LIN, DMX, UART). It is not
meaningful inside an asynchronous frame (USB, Ethernet, CAN, WS2812,
HDLC), and the results say which programs need it.

## Definition

Program P with configuration C is **on-grid with period B** if, for every
anchor site a and channel p, there is a set of phases
Phi(a, p) in {0, ..., B - 1}, depending only on P and C, such that in every
run (any data, any environment) every edge on p, at tick t, whose last
anchor was a at tick t_a, satisfies

    (t - t_a) mod B  is in  Phi(a, p).

Data may choose which of these slots carry edges, and may add whole periods
(a stuffed bit, a longer frame), but cannot put an edge between them.

Conditions that stop it being trivially true:

1. **B is fixed in advance from the program text**: the protocol's bit
   period (or symbol, cell or pixel period) in ticks, with the source line
   (`grids.py`). It is not searched for. With B <= 3 the property holds for
   any program that writes on its own ticks, so those programs are recorded
   as "fine grid" and not counted as evidence.
2. **Phi is the union over all data**, so it is data-independent by
   construction; the claim has content only because Phi must be small.
   Passing requires, for every (a, p): |Phi(a, p)| <= 3 and
   |Phi(a, p)| <= B / 2, so at least half of every bit period is a
   forbidden instant on every channel. Three phases covers a clock (rise,
   fall), a Manchester or bi-phase line (boundary, middle) and a
   pulse-width code (rise, short fall, long fall).
3. **Anchors are environment events only** (above). Re-anchoring at an
   input event means the grid follows the other party, with a fixed
   latency; that is what clock stretching and device-clocked buses require.
   Re-anchoring at TX FIFO starvation means the host was late and the line
   paused; for asynchronous frames that is a separate limit (the DMA keeps
   the FIFO fed), not a property of the data.

A program the timing tool qualifies (docs/timing-table.md: data cannot move
a write) satisfies the stronger property: its edge instants are a fixed set
whatever the data. That set need not be periodic (sd_cmd adds ticks at byte
boundaries), so such a program can fail the periodic test above for reasons
that have nothing to do with data; RESULTS.md lists those separately.
