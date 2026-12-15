# Examiner notes: cjtag

## Sources
- IEEE Std 1149.7-2009 (cJTAG): escape sequences (TMSC edges counted while TCKC is high:
  4-5 deselection, 6-7 selection, >= 8 reset), online activation (OAC, EC, CP, 4 bits each,
  sampled on rising TCKC), the OScan1 scan format (3-bit packet nTDI, TMS, TDO; target drives
  TDO), TAP.7 signalling (DTS changes TMSC after falling TCKC, sampled on rising TCKC).
- IEEE Std 1149.1: TAP controller state diagram (TMS sampled on rising TCK), instruction
  register at least 2 bits, data shifted LSB first towards TDO.
- I had no copy of either standard in this session, so I cite clauses by title, not number.
  Section numbers in TASK.md are titles for the same reason.

## Decisions
- **Role / pins.** The chip is the DTS (probe). TCKC: pin 8 (uo_out[0]), only the DTS drives it.
  TMSC: uio pin 0, because in OScan1 the target drives TMSC in the TDO bit.
- **Message = one IR or DR scan.** Real use of a probe; carries content the decoder shows
  (register, length, all TDI bits). IR 2..32 bits (1149.1 minimum 2; 32 is a generous real
  maximum), DR 1..128 bits (BYPASS = 1 bit; 41 = RISC-V dmi; 128 = long chain). Messages
  always include IR 2 and IR 32, DR 1 (both values), DR 64 all-ones, DR 128 with both end
  bits set, zero values with leading zeros, alternating patterns, plus random scans; shuffled.
- **Payload bits** = n + 8: n TDI bits plus a byte for the IR/DR flag and the length (7 bits
  would do; a byte is the honest rounding).
- **Annotation class** `bitstring-tdi`: the only one carrying a whole scan (register kind,
  all bits, length). TDO bitstrings would only show the pull-up.
- **Activation.** The decoder only knows exactly 6 selection edges (the spec also allows 7),
  so the task fixes 6. The OAC/EC/CP values (1100b, 1000b, 0100b, LSB first; CP = OAC xor EC)
  are what I recall from the standard and from common probe software (the 12-bit short form;
  bit 8 = 1 marks it short). The decoder does not check them, so limits() does. Unsure: whether
  the standard's CP is really defined as the XOR; TASK.md states the bits explicitly so the
  programmer is not affected.
- **Reset escape first.** Probes reset the TAP.7 controller before selecting; I require it as
  the first TCKC high period (also keeps stray pre-activation TCKC pulses, which the decoder
  feeds into its 4-wire state machine, out of the trace).
- **After activation** the decoder puts the TAP in Test-Logic-Reset and treats the 13th
  rising edge as the first packet's nTDI bit; the task says: TMS = 1 packets (any number),
  then TMS = 0. Pause states are forbidden because the decoder counts the Exit1->Pause bit
  as a shifted bit (a decoder quirk; a spec-correct paused scan would be misjudged).
- **No peer.** No target model: the judge reads only TDI, and a target driving TDO through a
  wired line could not reveal a DTS that drives high anyway. Instead the task says the target
  never drives TMSC, so a released TMSC reads 1, and limits() checks TMSC = 1 at every TDO
  rising edge (catches a DTS that keeps driving TMS through the TDO bit).

## Limits (limits())
1149.7 gives no numeric TCKC timing (it is the target's data sheet), so I fixed typical
probe values: TCKC <= 10 MHz (period >= 100 ns), high and low >= 40 ns, TMSC setup >= 20 ns
(one clock) before rising TCKC. Structural rules from the spec: TMSC changes only while TCKC
is low outside escapes (a change on the falling clock is allowed, as the spec has the DTS
change TMSC after the falling edge); inside escapes each TMSC level >= 40 ns and no change
on the falling clock (the decoder would count it as an extra edge); reset escape (>= 8) then
selection escape (6); the 12 activation bits; whole 3-bit packets; TDO bit released;
TCKC low at the end.

## Clock and sizes
50 MHz (a frame is microseconds). synth uses 60 ns low + 40 ns high = 10 MHz exactly at the
limits, so limits() is shown not to be tighter than stated; also tried 1 MHz, TMSC change on
the falling clock and TCKC high at trace start (reset strap): all pass. A 10 MHz trace is
~10k clocks; MAX_CLOCKS 4,000,000 allows TCKC down to ~100 kHz plus host time. TAIL_CLOCKS
2000: the decoder emits the scan at the Update rising edge, nothing needs closing.

## Broken waveforms
- `msb_first`: scan bits MSB first (texts differ).
- `tdi_not_inverted`: TDI sent as is in the nTDI slot (texts differ).
- `tckc_too_fast`: 20 ns high / 40 ns low (limits).
- `tdo_driven`: DTS keeps driving TMS through the TDO bit (limits).
- `tmsc_on_rising_tckc`: TMSC changes on the TCKC rising clock, no setup (limits).
- `no_reset_escape`: activation with only the selection escape (limits).

## Unsure
- The spec URL is the IEEE standards page as I remember its form; not checked (no network).
