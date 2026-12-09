# cJTAG (IEEE 1149.7 OScan1) controller on PEMU

## Grade claimed: **pass**

Judge's last output line (the given seed, "dry-run"):

    cjtag: PASS  (50680 clocks, decoder cjtag)

I also ran 40 other seeds (I swapped in `judge.beacon_for` from a script in
$TMPDIR; the judge was not changed): 40/40 PASS. A hand-picked set of edge
cases also passed: 1-bit IR and DR scans, 16, 17, 32 and 72-bit scans, and an
IR scan right after a DR scan.

**Second judge not run here.** `sigrok-cli` is not installed in this
sandbox. `judge.py --export` wrote the session and manifest, but
`python3 -m pemu.sigrok_cli compare` failed with
`FileNotFoundError: 'sigrok-cli'`. So the PASS above comes from the stand-in
decoder only.

## Firmware

`cjtag_oscan1.pasm` has **57 instructions** and runs on engine 0. It fits in
page 0, so no `page`/`ljmp` is needed.

- **Escape.** TCKC rises once (4-wire mode, TMS 0). Then TMSC toggles 6
  times while TCKC is high, and TCKC falls.
- **Online activation.** The firmware sends 12 bits, LSB first: OAC 1100,
  EC 1000, CP 0000. It builds the constant 0x08C in the ISR with `set`/`in`.
  The decoder shows CJTAG_OAC, then CJTAG_EC, then CJTAG_CP, then OSCAN1.
- **Packets.** Each OScan1 packet is nTDI, TMS, TDO. It is a subroutine:
  the return address is in Y, and the subroutine returns with `mov pc, y`.
  There are two entry points, one for TMS = 0 and one for TMS = 1. The nTDI
  bit is `mov pins, ~isr`, so the firmware does the inversion. For the TDO
  bit, the firmware releases TMSC (`set pindirs, 0`) and drives it again
  after the next falling edge.
- **Scans.** Each scan starts from Run-Test/Idle. The firmware generates the
  whole TMS path itself:
  - DR: 1,0,0, then n data bits with TMS 1 on the last, then 1,0.
  - IR: the same with one extra 1 at the start.
- **Timing.** TMSC changes only while TCKC is low, and never in the same
  clock as a TCKC edge. The escape is the only exception, as the protocol
  requires. TCKC high is 4 ticks (CLKDIV 1, so 8 clocks).

## What the host does besides feeding data

1. It configures the engine, sets `PIN_OUT` = 0 and sets `PIN_OE` for
   TCKC (uio0) and TMSC (uio1).
2. Per scan it sends one command word and the data:
   - command word: bit 15 = IR/DR, bits 14:0 = n − 1;
   - then ceil(n/16) data words, LSB first.

The host computes no protocol content: no TMS sequences, no inversion, no
activation code.

There is no target model. In TDO slots the released line reads 1 (the
pulled-up uio pad), so the TDO bitstrings are all ones. They are a different
annotation class and are not judged.

## Hard, missing or unclear in the manual

- **Assembler, SET immediates.** `set y, label` is rejected: SET accepts only
  numbers and `.define`s. programming.md ("Instructions") doesn't say this.
  - My workaround: I put the return addresses in `.define`s, and
    `attempt.py` asserts that they equal the labels' addresses.
  - SET's 5-bit immediate also means every return point must be below
    address 32. So I moved the start-up code to the end of the program,
    behind a `jmp init` at address 0.
- **Subroutines.** The manual has no call/return. isa.md §3 says `mov pc`
  takes "the low 6 bits of their value". It does not say plainly that this
  is relative to ORIGIN, as JMP targets are. I used ORIGIN 0, so it doesn't
  matter here.
- **Released uio pins.** isa.md §1 gives the loopback view
  (`PIN_OE ? PIN_OUT : 1`). It doesn't say what an outside observer sees on
  a released uio pin. From `periph.resolve`, the bench treats it as pulled
  up.

## Decisions I was unsure about

- **Packet alignment.** The decoder treats the 13th rising edge after the
  escape as the last activation edge. The next edge is its first TMS slot.
  So I treated that 13th edge as the nTDI slot of the first packet, which
  takes Test-Logic-Reset to Run-Test/Idle. The decoder ignores the nTDI of
  that packet.
- **The first trace samples.** Before the host sets `PIN_OE`, both uio lines
  read 1. They fall together when `PIN_OE` is written. The decoder ignores
  this either way:
  - If it starts from sample 0's levels, it sees no rising edge.
  - If it counts a rising edge at sample 0, that is a 4-wire edge, and one
    stray TMSC edge is ignored. OScan1 activation then resets the TAP state
    to Test-Logic-Reset anyway.
