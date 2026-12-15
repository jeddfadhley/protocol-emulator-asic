# JTAG on PEMU: notes

## Result

- Claimed grade: **pass**
- Judge's last output line (`python3 stranger/judge.py jtag`):
  `jtag: PASS  (4774 clocks, decoder jtag)`
- 40 more seeds (a scratch script in `.tmp/` swapping the beacon) all PASS.
- I could not run the second judge (real sigrok-cli): `sigrok-cli` is not
  installed in this sandbox (`python3 -m pemu.sigrok_cli compare` fails with
  FileNotFoundError). The trace uses only plain levels on whole clocks (no
  `late` pin writes), and the decoder needs only TCK rising edges, so I see
  no reason for the two to disagree. That is my expectation, not a test result.

## Firmware

`jtag.pasm`: **27 instructions** (engine 0, CLKDIV 1). It is a complete JTAG
controller:
- at start it sends 5 TCK cycles with TMS=1 (Test-Logic-Reset), then TMS=0
  (Run-Test/Idle);
- for each command word (`[0]` IR/DR, `[15:1]` n-1) it moves the TAP
  RTI → Select-DR [→ Select-IR] → Capture → Shift and shifts n TDI bits LSB
  first, with TMS=1 on the last bit (`skip x!=y` + `set pins, 1`). It then
  goes Exit1 → Update → Run-Test/Idle;
- it samples TDO at each shifting rising edge and returns the bits through
  autopush, plus one final partial word.

Pins: TDI = pin 9, TMS = pin 10, TCK = pin 11 (side-set), TDO in = pin 8
(ui_in[0], trace bit 16).

## What the host does

The host only feeds data and reads results. It sends a command word and the
TDI bits packed into 16-bit words, and reads the TDO words back. It computes
nothing the protocol needs: all TMS sequencing, the last-bit TMS, and all
timing are in the firmware.

attempt.py also contains a **TAP target model** (stimulus from the other
side): a 4-bit IR with IDCODE, BYPASS and a USER register. It drives TDO on
falling edges. The scenario checks that the TDO bits the firmware read back
equal what the target sent, and raises if they differ.

Messages: 10 pairs of (IR scan, 4 bits, random value) and (DR scan, random
length 1–64, random data), all from rng. Annotation class `bitstring-tdi`,
for example `DR TDI: 0101 (0x5), 4 bits`.

## Hard, unclear, or decided

- The decoder starts in RUN-TEST/IDLE, not Test-Logic-Reset. It also
  collects a bit in EXIT1 and drops it when it reports the scan, so a Pause
  (Exit1 → Pause → Exit2) would put extra bits into its bitstring. I decided
  never to use Pause, and to always go Exit1 → Update directly.
- n = 0 scans are not supported (x = n-1). The decoder would show nothing
  useful for them anyway.
- RX deadlock: with autopush, a long scan fills the 4-word RX FIFO. The
  engine then stalls with TCK high, which is harmless for JTAG because TDO
  only changes on falling edges. But the host must then read RX while it
  sends TX. The `scan()` helper interleaves the two, so length is not
  limited by the FIFO.
- Manual (isa.md §2.5, the skip/wake condition table): there is no
  "X == 0" skip condition, unlike JMP's `!x`. I used `set y, 0` +
  `skip x!=y`. This works but costs Y. It is a small gap rather than an
  error.
- Manual (isa.md §1 and the Trace docstring): it took cross-reading to work
  out that pins 8–14 as *inputs* are ui_in, separate from the uo_out outputs
  with the same index, and that devices on ui_in appear as trace bits 16–23.
  `sigrok.Trace` says this; the ISA pin table says it only implicitly.
- The TDO sample instruction (`in pins, 1` on the rising-edge tick) reads
  inputs that are 2 clocks old (synchronizer). TDO last changed at the
  previous falling edge, at least 3 ticks (6 clocks) earlier, so the sample
  is safe at CLKDIV ≥ 1. I did not check CLKDIV 0.
