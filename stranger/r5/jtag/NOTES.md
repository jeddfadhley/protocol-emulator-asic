# Examiner notes: jtag (round 5)

## Sources
- IEEE Std 1149.1-2013 (same content as 1149.1-2001 for what is used here):
  clause 4 (4.2 TCK, 4.3 TMS, 4.4 TDI, 4.5 TDO), clause 6 (6.1 TAP state
  diagram, Test-Logic-Reset reachable by five TMS=1 edges; Update-xR acts on
  the falling TCK edge), 7.1.1 (IR has >= 2 cells, LSB nearest TDO).
  Section numbers are from memory (no network); I am confident of the clause
  level, less of sub-clause numbers. The standards.ieee.org URL in TASK.md is
  also from memory.
- SVF (Serial Vector Format) spec rev. E, SIR/SDR: hex data, LSB shifted first.
- TI SSYA002 (the primer the decoder's docstring also cites), ch. 3.

## Role, pins, clock
The chip is the test bus controller: drives TCK (8), TMS (9), TDI (10). TDO is
the target's output, so it sits on uio pin 0 (pulled up). The decoder needs a
TDO channel. 50 MHz clock: a 256-bit scan is ~260 TCK cycles, far below
40,000,000 clocks.

## No peer model
The target's only reply is TDO, which the judged annotation does not carry
(the TDO bitstring is a different class). JTAG has no handshake and the
controller never needs TDO to produce a correct waveform, so no peers();
synth() leaves TDO at its pulled-up 1. Decision: TDO is not judged.

## Annotation class
`bitstring-tdi`: one text per scan with register (IR/DR), bits, hex value and
length: all of the message. Per-bit and state classes carry less.

## Decoder behaviour that shaped the task
- The decoder assumes the TAP starts in Run-Test/Idle; requiring a 5x TMS=1
  reset first (a real spec requirement for a controller that does not know
  the target's state) makes the decoder's state and the real TAP's agree.
- It collects TDI on every edge leaving Shift or Exit1 and drops the last one
  (the Exit1->Update edge). A scan via Pause-xR would gain a spurious bit
  (Exit1->Pause edge), so the task fixes "no Pause states". This is a
  setting, not a spec restriction; stated in TASK.md.
- Text is "XR TDI: <bits MSB..LSB> (0x<hex>), n bits"; the right-most bit is
  the first shifted, which matches the SVF LSB-first convention.

## Messages
One message = one scan {"reg", "bits", "tdi"}. Always included: IR of 2 bits
(spec minimum) and 64 bits (chain of several TAPs); DR of 1 bit (bypass) and
256 bits (boundary chain); all-ones, all-zeros, only-LSB and only-MSB values;
a 32-bit DR (IDCODE size); plus 0-6 random scans; shuffled, and at least one
same-register pair back to back. 10-16 messages.
Payload bits = n + 10 (n data bits; 1 bit IR/DR; 9 bits for a length of 1..256).

## Limits (limits())
1149.1 sets no numbers; it leaves f_TCK, setup and hold to the device
datasheet. I fixed one target device class with common, mid-range values
(many CPUs/CPLDs: f_TCK max 10 MHz; t_CKH, t_CKL >= 40 ns; TMS/TDI setup and
hold >= 10 ns) and stated them in TASK.md as the target's limits.
- TCK period >= 100 ns; high >= 40 ns; low >= 40 ns (4.2 / datasheet).
- TMS, TDI setup/hold 10 ns around every TCK rise (4.3, 4.4: sampled on the
  rising edge). At 20 ns resolution: the clock before the rise and the clock
  of the rise must have the same TMS/TDI.
- First five rising TCK edges with TMS=1 (clause 6 reset).
- TCK low at the end of the trace (4.2: only stopping at 0 is guaranteed;
  Update latches on the falling edge, so parking high after the last
  Update-entry edge would leave the last scan un-applied).
- Not checked: TCK idle level between messages (high stops are allowed by
  many devices; only the end is checked), any minimum f_TCK (none in spec).
MAX_CLOCKS 4,000,000: worst message set is ~4,200 TCK cycles, 210,000 clocks
even at 1 MHz TCK, plus host time; > 10x margin. TAIL_CLOCKS 10,000 (the
decoder closes a scan on the edge into Update, so any tail works).

## Broken waveforms
- msb_first: bits shifted MSB first (wrong bit order) -> texts differ.
- extra_exit_bit: all n bits with TMS=0 then the exit edge shifts one more
  (classic off-by-one) -> n+1 bits.
- tck_25mhz: TCK 40 ns period, 20/20 ns -> period and pulse width limits.
- tdi_tms_change_on_rise: TMS/TDI change on the same clock as TCK rises
  (zero setup) -> setup/hold limit (decoder alone would accept it).
- no_tap_reset: starts scanning without the five TMS=1 edges -> reset limit.
- tck_parked_high: TCK left high at the end -> park limit.

## Unsure
- Exact IEEE sub-clause numbers and URL (from memory).
- The numeric limits are a declared device class, not 1149.1 numbers.
