# jitter on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py jitter`):

    jitter: PASS  (129144 clocks, decoder jitter)

Also passed 30 extra seeds (`.seeds.py`, a scratch harness that swaps the
beacon word; it reads nothing from decoder/ or build/).
The second judge (real sigrok-cli) could not be run here: `sigrok-cli` is not
installed in this sandbox (`python3 -m pemu.sigrok_cli compare` gave
FileNotFoundError). The export step (`--export`) worked. The decoder is pure
Python and the trace is the same, so I expect the same verdict. I have not
checked that.

## What the protocol is
sigrok's `jitter` decoder measures the time from a rising edge on `clk` to
the next rising edge on `sig`. It prints that time as `%.1f` plus a unit
(ns / μs / ms). A "message" is one delay.

## Firmware
`jitter_tx.pasm`, engine 0, 6 instructions, CLKDIV = 0, SET_BASE = 8
(CLK = pin 8 / uo_out[0], SIG = pin 9 / uo_out[1]), SET_COUNT = 2:

    pull / out x,16 / set pins,1 (CLK up) / jmp x--,self / set pins,3 (SIG up) / set pins,0 [3]

The SIG rising edge comes exactly D + 2 clocks after the CLK rising edge. Both
pins are written by the same kind of instruction, so they have the same
output latency. All edges and timing come from the firmware.

## Host
The host loads and starts the engine and pushes one 16-bit delay word D per
message. D comes from rng, spread over three ranges (<64, <1024, <65536
clocks) so that ns, μs and ms texts all show up. The expected text is the
delay (D+2)/50 MHz, formatted by the decoder's published unit rules (I
re-implemented them in `fmt`). The host computes nothing that goes on the
wire.

## Hard, unclear, or decided without certainty
- No problems with the manual for this protocol. I needed only §2.1 (ticks:
  every instruction takes 1+delay ticks, so `jmp x--` loops X+1 ticks), the
  SET destinations (§3) and §1 (pins 8–14 are always driven).
- §1 says that pins 8–14 reset to the level of `ui_in[7]` (the reset strap).
  I assumed that the bench leaves it low, so CLK and SIG idle low. This is
  the level the rising-edge decoder needs. The passing runs confirm it.
- Decision: a delay of 0 samples would give the text "0.0s". The firmware
  cannot produce it (the minimum is 2 clocks = "40.0ns"), so it is not an
  issue.
- Decision: I wait for the last pulses by running for the sum of the last 6
  delays plus some margin. Up to 4 words can sit in the TX FIFO after
  `send` returns.
