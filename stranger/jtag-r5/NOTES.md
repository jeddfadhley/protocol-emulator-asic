# JTAG test bus controller on Chronium: notes

## Grade claimed: **pass**

All the signalling (TCK, TMS and TDI, the TAP reset, the state walks and every
shifted bit) comes from the firmware. The host only passes the fields: for each
message, one header word `n | (IR << 9)` and then the TDI value split into
16-bit words, least significant word first. Words per message = 1 + ceil(n/16),
under the limit ceil((n+10)/8) + 4 for every n (n=1: 2 of 6; n=256: 17 of 38).
The host polls STATUS (reads, which are free) for TX FIFO room. finish() also
only reads: it waits for the TX FIFO to be empty and engine 0 to be stalled
at `main`.

## Programs

- `jtag.pasm`: **28 instructions**, engine 0, CLKDIV 0, `.side_set 2` at pin 8
  (bit 0 = TCK on pin 8, bit 1 = TMS on pin 9). TDI on pin 10 is driven by
  `out pins, 1`, with OUT_RIGHT (LSB first) and autopull at 16.

## Timing (50 MHz, 20 ns per clock)

- Every TCK pulse is 3 clocks high (60 ns) and at least 3 clocks low. The period
  is at least 6 clocks (120 ns, 8.33 MHz, at most 10 MHz). A low phase gets longer
  only when autopull waits for the host, which is allowed.
- TMS (side-set) and TDI (`out`) change only in instructions that hold TCK low.
  TDI changes 1 clock after the falling edge and 2 or more clocks before the rise.
  TMS changes on the falling edge, 3 or more clocks before the rise. So setup is at
  least 40 ns and hold at least 60 ns.
- Reset: 6 rising edges with TMS=1, then TMS=0 to Run-Test/Idle, once, at start.
- Each scan: RTI, then 1 (Select-DR), [1 (Select-IR) for IR], 0 (Capture),
  0 (Shift). Then n-1 bits with TMS=0 and the last bit with TMS=1 (Exit1),
  1 (Update), 0 (RTI). TCK then falls and stays low until the next header arrives.
- Bits of the last data word that the scan does not use are dropped
  (`jmp !osre` / `out null, 1`) with TCK low, so the next header lines up.
- Run time: about 6 clocks per TCK, roughly 1,600 clocks for a 256-bit DR scan.
  200 random messages took 125k clocks on the model, far under 4,000,000.

## How I checked the waveform

`check.py` (in this folder) is a checker I wrote from TASK.md. It uses the
trace that `stranger/kit/run_handin.py --trace` writes and expands it to one
sample per clock. It finds every rising TCK edge and runs the full 16-state
1149.1 TAP controller on the TMS sampled there. It collects the TDI bits in
Shift-IR/Shift-DR (LSB first), rebuilds (reg, bits, tdi) for each scan and
compares them with the messages. It flags Pause, Test-Logic-Reset after the
start, and a run that does not end in RTI or Update. It checks that the first 5
rises have TMS=1 and that TCK is low at clock 0 and at the end. It checks
period >= 5 clocks, high >= 2 and low >= 2 clocks, TMS and TDI not changing
on a rising-edge clock, and the TDO pin never pulled low. `gen_msgs.py`
makes message sets: edge cases (IR 2 and 64 bits, DR 1, 16, 17, 255 and 256
bits, all ones, all zeros) plus random messages in random IR/DR order. Five
sets (up to 214 scans) all pass, and the host rule is OK. I tested the
checker on faults: a one-bit change in an expected value, TDI changed on a
rise clock, and a 1-clock-high pulse. It flagged each of them.

I did not run the RTL. The manual says the model matches it on every clock.

## Manual: what was hard, missing or unclear; decisions

- programming.md, "Syntax": with `.side_set n` I was not sure whether
  side-set bit 0 is SIDE_BASE. I assumed it is, as in PIO, and the trace
  confirmed it (pin 8 = TCK).
- isa.md 2.4: there is no direct way to empty the OSR (set its count to 16)
  apart from restart. `mov osr` sets the count to 0 (full). So I drop leftover
  bits one at a time with a `jmp !osre` loop. This was the least obvious part.
- isa.md 2.4 / 3: the manual does not say whether a stalled autopull `out pins`
  writes the pin. 2.1 says only side-set is written on a stalled tick, and I
  relied on that. The trace agrees: TDI does not change while it waits.
- Decision: the header packs n into 9 bits and the IR flag into bit 9. That is
  plain field packing, not protocol work. The firmware itself computes n-1 and
  sends the last bit with TMS=1.
- Decision: after every scan the TAP goes back to Run-Test/Idle (TMS=0) and does not
  chain Update into the next Select (both are allowed). TCK idles low in RTI.
- Decision: I used 6 reset edges (more than five is allowed).
