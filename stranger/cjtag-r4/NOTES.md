# cjtag on PEMU: notes

**Grade claimed: pass.**

Judge's last output line: `cjtag: PASS  (38722 clocks, decoder cjtag)`

I also ran 40 other rng seeds through the same decoder stand-in with a scratch script
(`.tmp/seeds.py`). All 40 passed, with no warning or error annotations.
The second judge (`python3 -m pemu.sigrok_cli compare`) could not run here
because `sigrok-cli` is not installed in this sandbox. The export step
(`judge.py --export`) works, and its stand-in verdict was PASS. I have not
checked it against real sigrok-cli.

## Programs

| Program | Words | Notes |
|---|---|---|
| `cjtag_oscan1.pasm` | 55 (one page) | 28 words of start-up, run once (escape, OAC, the first packet); a 27-word scan loop (`.wrap` 28..54) |

The program runs on one engine (engine 0) with CLKDIV = 1. TCKC is side-set pin 8. TMSC is pin 0,
a GPIO with a pull-up. TMSC is driven in the nTDI and TMS slots and released in
every TDO slot (`set pindirs`).

The firmware produces all of the signalling:
- A TCKC rising edge with TMSC = 0.
- The **escape**: 6 TMSC edges while TCKC is high.
- The **online activation**: OAC `1100` (OScan1), EC `1000` and CP `0000`, each
  sent LSB first. The firmware builds the pattern in X (0x3100) and shifts it with `mov x, x + x`.
- **OScan1 packets** (nTDI, TMS, TDO). The firmware walks the TAP state machine itself:
  - Test-Logic-Reset to Run-Test/Idle once.
  - For each scan:
    - TMS 1, (1), 0, 0 to Shift-xR.
    - n data packets, with TMS 1 on the last one.
    - TMS 1 to Update-xR.

## What the host does

The host sets up the engine. It then pushes one header word per scan
(`[0]` IR/DR, `[15:1]` bit count n), followed by ceil(n/16) data words, LSB
first. That is only feeding data; the host does not compute any protocol
fields. The TAP path, the TDI inversion (nTDI) and the activation sequence
all come from the firmware.

The checked annotation class is `bitstring-tdi`. Its text is
`"<IR|DR> TDI: <n bits, last-shifted bit first> (0x<hex>), <n> bits"`.

No target device is modelled. In each TDO slot TMSC is released, so the
pull-up reads 1 and the decoder shows TDO as all 1s. The TDO annotation class is
not the one judged.

## Decisions I was unsure of

- **CP value.** The decoder ignores the check packet. I send `0000` and did not
  verify that this is the value IEEE 1149.7 requires for OAC=1100/EC=1000.
- **The decoder's activation edge.** The decoder treats the 13th rising edge after the escape as
  the activation point and ignores its TMSC value. That makes it the nTDI slot of the
  first packet, so the firmware simply starts packets after the 12 OAC
  bits. The 13th edge then drives the first packet's nTDI (1).
- **No spurious escape edges.** TMSC never changes in the same tick as a TCKC edge.
  Every TMSC change happens one tick after TCKC falls. This keeps the decoder's
  per-high-phase escape counter at 0 during OScan1.
- **Ending each scan in Update-xR.** Each scan ends in Update-xR, and the next scan starts from there
  with TMS 1 (to Select-DR). The decoder emits the bitstring on entering
  Update, so the last scan is complete without returning to Run-Test/Idle.
- **Host starvation.** If the host is slow, the engine stalls at `pull` or at an autopull with
  TCKC low. JTAG is static, so that only stretches the clock.

## Manual: what was hard or unclear

- **isa.md 2.5 / 3, SET destinations.** `skip` conditions do not include "Y == 0".
  I had to emulate it with `set x, 0` followed by `skip x==y` / `x>=y`. Not a problem, but a
  table of the idioms ("test Y for zero") would help.
- **isa.md 3, "Pin writes".** Whether a pin-value write with OE off
  changes the wire is not stated for GPIOs. I worked it out from the "Open-drain" tip and the
  bench's `resolve()`: the wire stays at the pull-up. Every packet relies on this.
  The firmware writes the nTDI value while TMSC is released, then enables it.
- **No call/return.** There is no subroutine call. I avoided it by giving each packet
  kind one loop, with TMS computed from counters by `skip`.
- **programming.md "Tips", building constants.** Only 5-bit immediates exist. A wider constant
  (0x3100) has to be built with `mov x, x + x` / `x + y`, and no section says so directly.
