# XY2-100 receiver

**Claimed grade — pass.** Engine 0 runs `receiver.pasm`, 7 instructions
(assembled wrap window 0–6). It only reads the three dedicated inputs.
No other engine is needed.

## Framing and timing

CLOCK, SYNC and DATA are absolute engine pins 8, 9 and 10. The first
`wait` requires SYNC high, ignoring the initial falling edge in idle.
SYNC first goes high during the first control bit's high clock phase.
The program waits for CLOCK low, tests SYNC with `jmp pin`, and shifts
one DATA bit if SYNC is high. Waiting for CLOCK high before looking for
low again prevents double counting. SYNC low at a falling edge causes
one push and a return to the initial wait. The final idle rising edge
cannot start another frame.

With autopush off and the default left shift, the ISR keeps the last 16
of the 19 bits shifted in. The control bits fall out, leaving D15 at bit
15 and D0 at bit 0. The parity bit never enters the ISR. I relied on the
task's guarantee of valid position frames and did no parity or control
validation.

At CLKDIV 0 each tick takes one chip clock. All three inputs have the
same two-clock synchronizer latency (ISA §1). Measured at the engine,
even the latest SYNC assertion leaves 9 − 2 = 7 clocks until the first
fall. The program reaches the low wait two clocks after seeing SYNC.
For a fall at tick F, the wait completes at F, SYNC is tested at F+1
and DATA is shifted or the ISR is pushed at F+2. Both signals stay
stable until at least F+9. At F+3 the next high wait is active, on
CLOCK for a data bit or SYNC after parity. Each edge therefore sets
the timing anew, even for the shortest allowed phases.

## Host

RX DMA starts at packet RAM word 0 with room for 32 words. It drains
each push on the following clock, with no competing RAM accesses.
Frames are at least 440 clocks apart. Even the minimum final idle of
100 clocks covers the last transfer. After playback the host reads the
DMA address once and returns that many RAM words unchanged. It uses
13–17 reads and one write, with no polling or per-frame service deadline.

## Checks

Run `python3 -B stranger/xy2-100/check.py` from the repository root.
It creates temporary signal and message files here and invokes
`stranger/kit/run_receive.py` at normal speed and with `--slow 220`.

All 19 signals passed at both speeds with exact ordered lists and
no host rule violations. This is model coverage only. I did not run RTL.
The tests used 12–16 frames, random positions, repeated values, both
unsigned endpoints, 0x8000 and alternating bits. The sender used both
idle endpoints, a grid of 23.8, 25 and 26.3 clocks per bit at 45%, 50%
and 55% high, six interior settings and both frequency endpoints at
45% and 55%. I tested the quoted period limits separately from the
exact frequency limits because the conversions are rounded.

I quantized fractional edge times with up to ±10 ns jitter, including
cases drawn from the two jitter endpoints. If a phase would have rounded
to 16 clocks, I used the nominal falling edge to respect the sampled
bounds. DATA and SYNC skew ranged from 0 to 30 ns. The generated cases
covered every integer high and low duration from 9 through 15 clocks,
every period from 22 through 28, and delays of 0, 1 and 2 clocks on
each signal.

## Manual feedback and decisions

- The tricky part was choosing a wait for CLOCK with IN_BASE on DATA.
  The instruction table in *Programming Chronium* and “WAIT sources”
  in ISA §3 give different index widths for edge and level waits. The
  offset from 10 to 8 modulo 16 is 14, outside the edge range 0–7.
  I used absolute GPIO level waits. A short example with CLOCK below
  DATA in pin order would help.
- The shift-register summary in *Programming Chronium*, “The model
  in one paragraph”, left me unsure whether shifting stopped at 16.
  ISA §2.4 explicitly says the count saturates and the ISR keeps the
  newest bits. That made the 19-shift solution possible.
- “Host side” in *Programming Chronium* shows register writes but
  doesn't cover the async bench helpers. I used `sw/pemu/hostapi.py`
  for those and ISA §3a for DMA semantics. TASK.md calls
  `info["clocks"]` the signal length. I followed the supplied
  `rxcommon.run`, which includes the 2,000-clock lead in that value.
