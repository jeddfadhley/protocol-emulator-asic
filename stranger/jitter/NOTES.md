# jitter on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py jitter`):

    jitter: PASS  (279066 clocks, decoder jitter)

The real sigrok-cli is not installed in this sandbox, so only the stand-in
judge was run here. `--export` worked; `pemu.sigrok_cli compare` stopped with
"sigrok-cli not found".

With the final attempt, 25 other rng seeds (`seed0` to `seed24`, set by
replacing `beacon_for` in a scratch script outside this directory) all
passed.

## What the protocol is

sigrok's `jitter` decoder has two channels, `clk` and `sig`. For each `clk`
edge of the chosen polarity, it reports the time until the next `sig` edge
(annotation class `jitter`, text such as `140.0ns`, `13.2μs` or `1.2ms`).
The "sending side" is a source of clock and response edges at known delays.
The "messages" are the delays, which come from rng.

## Firmware: jitter_tx.pasm (6 instructions, one engine)

    pull            side 0      ; delay word W
    out x, 16       side 0
    nop             side 1      ; CLK rises
    dly: jmp x--, dly side 1    ; W + 1 ticks
    set pins, 1     side 1 [3]  ; SIG rises W + 2 ticks after CLK
    set pins, 0     side 0 [3]  ; both fall

CLK is a side-set pin (12) and SIG is the set pin (13). Both idle low.
CLKDIV = 0, so one tick is one 20 ns clock at 50 MHz. The delay ranges from
2 ticks (40 ns) to 65537 ticks (1.31 ms), which covers the decoder's ns, μs
and ms formats. Both edges come from one engine, so any output latency is
the same for both pins and cancels out. Falling edges are ignored with the
default `rising`/`rising` options.

## Host

The host only sets the engine up and feeds the delay words (`b.send`). At
the end it polls STATUS until the TX FIFO is empty and then runs 70,000
clocks so that the last pulse finishes. It computes nothing for the
protocol itself. attempt.py builds the expected texts by applying the
decoder's own formatting (a copy of `putx`) to `(W + 2) / 50e6`.

Delays drawn from rng: half under 100 ticks, about 35% between 100 and 5000,
about 15% up to 65535. The fixed cases 0 (the minimum), 48 (50 ticks =
exactly 1e-6 s, the ns/μs boundary, decoded as `1000.0ns`) and 65535 (the
maximum) are added, and the whole list is shuffled by rng.

## What was hard or unclear

- My first version ran a fixed 70k clocks after `b.send` returned. But
  `send` returns as soon as the last word is *in* the FIFO, and up to 4
  words can still be queued there. With several long delays at the end, the
  trace was cut short. 2 of my first 6 extra seeds failed this way (the
  first 20 texts looked identical because the judge only prints 20). The fix
  was to poll STATUS until TX_LEVEL is 0. The host API docstring says
  "polling STATUS for TX FIFO space" but not when `send` returns. That was
  my reading of hostapi.py, not something in the manual.
- isa.md §2.5 (jump conditions): `x--` is "X != 0 (X is decremented either
  way)". So the loop runs W + 1 times, which gives W + 2 ticks from CLK to
  SIG. The judge confirmed this exactly, including at W = 0.
- isa.md §2.1: "Side-set pins are written on every tick on which the
  instruction is evaluated ... not during delay ticks". That is why the
  `side 1` on `set pins, 1 [3]` holds CLK high through the delay. The pin
  just keeps its last value.
- Nothing missing: the protocol needs only two output pins and a
  programmable delay.
