# AUD (Renesas Advanced User Debugger, branch-trace mode): sending side

**Claimed grade: pass**

Judge's last output line: `aud: PASS  (1598 clocks, decoder aud)`

I also ran the stand-in judge with 30 other rng seeds (a throwaway script
that changed the judge's `random.Random`; I did not edit the judge), and all
30 passed. `python3 stranger/judge.py --export ...` works, but
`python3 -m pemu.sigrok_cli compare` could not run here because `sigrok-cli`
is not installed on this machine. So I have not run the second judge (the
real sigrok-cli) myself.

## Firmware

`aud_bt.pasm` has **11 instructions** and runs on one engine (engine 0), with CLKDIV = 1.

| Signal   | PEMU pin | How it is driven |
|----------|----------|------------------|
| AUDATA0-3 | 8-11 (uo_out[0..3]) | `out pins, 4` / `mov pins, y` (OUT_COUNT 4) |
| nAUDSYNC | 12 (uo_out[4]) | `set pins` (SET_COUNT 1) |
| AUDCK    | 13 (uo_out[5]) | side-set |

What goes on the wire for each message: one AUDCK cycle with nAUDSYNC high
and the command nibble 8/9/A/B on AUDATA. Then 1, 2, 4 or 8 cycles with
nAUDSYNC low, sending the address nibbles least significant first. Then one
idle cycle with nAUDSYNC high and nibble 3. The decoder emits the address
on that idle cycle's rising edge.

Data and sync always change one tick before AUDCK rises, while the clock is
low. If the TX FIFO runs dry, the engine stalls with AUDCK low; the clock
pauses, which the decoder accepts.

## What the host does

The host loads and configures the engine and pushes words to the FIFO. Each
message is:

- a header word: the command nibble in bits [3:0] and the nibble count − 1
  in [7:4]
- the address nibbles, packed 4 per word

The host chooses a random command (so 1, 2, 4 or 8 nibbles) and a random
address from rng. It does not compute anything the protocol needs (there is
no checksum). The firmware produces all the signalling: the clock, the sync
framing, the nibble shifting and the idle cycle.

The expected texts follow the protocol's address compression: the nibbles
that were not sent keep their values from the previous address, starting
from 0. This is the same rule the decoder applies.

## What was hard or unclear

- **Nothing blocked me.** The manual (programming.md "Syntax" and
  "Instructions"; isa.md 2.1 side-set, 2.4 autopull, "SET destinations")
  covered everything this needed.
- **Autopull after a manual `pull`** (isa.md 2.4). The manual does not say
  directly how autopull behaves when an explicit `pull` has left the OSR
  partly used. My reading of "before an OUT, if the OSR count is at least
  PULL_THRESH" is that it refills only when the OSR is empty. So after the
  8 header bits I discard the rest with `out null, 8` to force the autopull
  for the first address word. A leftover partial word after a 1- or
  2-nibble address gets overwritten by the next header's explicit `pull`.
- **Pins 12/13 as outputs** (isa.md section 1). These are also the host SPI
  input pins (`ui_in[4]`/`ui_in[5]`). As outputs (`uo_out[4]`/`uo_out[5]`)
  they are separate signals, and the example UART also uses pin 12, so I
  used them.
- **Whether an idle cycle is needed.** I decided this from the decoder
  source, not the manual. The decoder only emits an address on the next
  sync-high rising edge, so I end every message with an idle cycle
  (nibble 3, which is the decoder's "idle" value).
