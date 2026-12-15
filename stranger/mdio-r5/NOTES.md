# MDIO STA (Clause 22) on Chronium: notes

## Claimed grade: **pass**

Every bit of every frame comes from the firmware: the 32-bit preamble, ST = 01,
OP (10 read / 01 write), PHYAD, REGAD, TA (written as 10; for a read MDIO is
released for both TA bits), DATA (driven for a write, released for a read), the
release to IDLE, and all MDC timing. The host pushes only the message's fields,
one TX-FIFO word each, values unchanged: OP as 0 (write) or 1 (read), PHYAD,
REGAD, and DATA for a write. A write uses 4 host words (the limit is 8). A read
uses 3 (the limit is 6). finish() uses 0. Read data is not returned to the host,
because TASK.md does not ask for it.

## Programs

- `mdio.pasm`: 40 instructions on engine 0, one page, origin 0, `.side_set 1`, CLKDIV 1.
- `handin.py`: loads the program, sets PIN_OUT = 0 and PIN_OE = 0 (MDC low, MDIO
  released), configures the engine and starts it.
- Test helpers, not part of the firmware: `check.py` (trace decoder and timing
  checker) and `phytest.py` (a run with PHY models).

## How it works

- **Clock.** At CLKDIV 1, one tick is 40 ns. Every MDC bit is 5 ticks low and 5
  ticks high: 200 ns + 200 ns = 400 ns (2.5 MHz). MDC is pin 8, driven by side-set.
- **Inside a frame**, every MDC period is exactly 20 clocks. Between frames, MDC
  stays low for longer while the engine waits for the next OP word.
- **MDIO** is pin 0, used open drain. PIN_OUT[0] stays 0, and the firmware writes
  only PINDIRS: OE = 0 gives a released line, which reads 1 through the pull-up,
  and OE = 1 drives 0. Each field is inverted with `mov osr, ~osr` so that
  `out pindirs, 1` sends the field MSB first. The OP bits come from `mov pindirs, ~y`
  and `mov pindirs, y`, with Y = 1 for a read.
- **MDIO timing.** MDIO changes only on the tick on which MDC falls. That gives
  200 ns setup before each rising edge and 200 ns hold after it, and MDIO never
  changes on a clock on which MDC rises.
- **Reads.** The STA releases MDIO at the falling edge after the last REGAD bit and
  then runs 18 more MDC cycles with MDIO released (TA and 16 data bits).
- **Slow host.** If the host is slow, a `pull` stalls the engine. That only makes an
  MDC phase longer, which the minimum-time limits allow.
- **Speed.** One message takes about 1,300 clocks, so the 1,000,000-clock limit
  allows about 750 messages.

## How I checked the waveform

1. **The judge's runner.** I ran `stranger/kit/run_handin.py mdio` with 64 messages:
   fixed edge cases plus random ones (`.tmp/m.json`). The host-word rule reported OK.
   I then decoded the trace with `check.py`, which I wrote from TASK.md. It:
   - checks MDC high ≥ 160 ns, low ≥ 160 ns and period ≥ 400 ns for every pulse;
   - checks that MDIO never changes on a clock on which MDC rises;
   - samples MDIO at each rising MDC edge, finds frames after ≥ 32 ones and
     checks ST, OP, PHYAD, REGAD, TA and DATA against each message.

   Result: 64 frames, all correct, no timing violations. Every in-frame period is
   20 clocks; the only other periods (36 and 38 clocks) are between frames.
2. **With PHY models.** `phytest.py` attaches 32 PHY models to MDIO, written from
   TASK.md: they sample on the rising MDC edge, need 32 preamble ones, drive TA
   bit 2 and the data 200 ns after the rising edge, and release 200 ns after the
   last data bit. I ran 200 random messages. Results:
   - every write landed in the right register;
   - every read frame carried the expected register value on the wire;
   - the first TA bit of every read was released;
   - the STA never enabled its MDIO driver while a PHY could drive the line.

I did not run the RTL; the manual says the model matches it clock for clock.

## Hard, missing or unclear in the manual, and what I decided

- **Open drain.** isa.md §1 ("Open-drain behaviour") and the programming.md tip say to
  keep PIN_OUT at 0 and toggle PIN_OE. Neither says that a data 1 then has to be
  sent as OE = 0, so every field must be inverted. I invert in firmware
  (`mov osr, ~osr`). I decided not to have the host invert the fields, because that
  would be line coding on the host.
- **Effect of `mov osr, ~osr` on the OSR count.** "MOV destinations" says the count
  becomes 0 (OSR full). It is easy to miss, and the firmware depends on it.
- **Host-word packing.** I decided to send each field as its own word rather than
  pack PHYAD and REGAD together. That stays clearly within "the message's fields as
  given" and fits the word budget. The only translation on the host is
  "read" → 1, "write" → 0.
- **How finish() knows the last frame is out.** The manual has no "engine idle"
  status. finish() polls STATUS and PC0 until the TX level is 0, STALLED is set and
  PC = 0 (the `pull` at the top). The firmware releases MDIO before it gets there,
  so the frame is then complete.
- **MDC idle level.** The spec does not fix it. I keep MDC low between frames, and
  MDIO is released (IDLE).
- **Read data.** I do not sample the PHY's data, because TASK.md says it need not
  be returned.
