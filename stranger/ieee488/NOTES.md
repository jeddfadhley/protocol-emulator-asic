# ieee488 on PEMU — notes

## Grade claimed: **pass**

Judge's last output line (dry-run seed):

    ieee488: PASS  (39736 clocks, decoder ieee488)

I also ran it with 40 other seeds (beacon replaced by `seed0`..`seed39` in a
scratch script outside this directory): 40/40 PASS. The second judge
(`python3 -m pemu.sigrok_cli compare` on the `--export` output) could not be
run here because `sigrok-cli` is not installed in the sandbox
(`FileNotFoundError: 'sigrok-cli'`), so that check is **not verified**.
The trace contains nothing that should behave differently there: every
line idles high (inactive) from sample 0, and each event is many samples
away from the others.

## What runs where

- `gpib_talker.pasm`: **11 instructions**, engine 0, CLKDIV 24 (tick 0.5 us).
  Parallel GPIB (IEEE-488.1) source handshake. It inverts the host's word
  (all bus lines are active low) and builds the pin image in the ISR. It
  drives DIO1-8, EOI and ATN, then waits 2 us for T1 settling. It waits for
  NRFD false, asserts DAV and waits for NDAC false, then releases DAV and
  finally EOI. All of the bus signalling and the handshake come from the
  firmware.
- Host (`attempt.py`): loads and configures the engine, sets the idle levels
  (`PIN_SET` then `PIN_OE` for uio 0-3, so they never glitch low), and
  writes one TX word per bus byte: `[7:0]` byte, `[8]` EOI, `[9]` ATN. It
  only packs data and flags. It computes nothing the protocol needs (GPIB
  has no checksum).
- Other side: `attempt.py` models a GPIB acceptor on `ui_in[0]` (NRFD) and
  `ui_in[1]` (NDAC), with random 0.1-1.2 us reaction times. It records every
  byte it accepts, and the scenario asserts that they equal what was sent,
  ATN and EOI included.

Pins: DIO1-7 = pins 8-14 (uo_out[0:6]), DIO8 = pin 0, EOI = 1, ATN = 2,
DAV = 3 (uio 0-3), NRFD/NDAC = trace bits 16/17.

Messages (all from rng): 4-7 transactions, each one
`UNL, MTA, LAD, [SAD], [GTL|SDC|GET]` under ATN, then 1-16 random data bytes
(0-255) with EOI on the last, then `UNT` (and sometimes `UNL`). ANNOTATION is
`raw`, which covers every byte on the bus: `/xx` for ATN bytes and `xx` for
data. ATN bytes come only from the decoder's known commands and address
ranges, so it raises no "Unknown GPIB command" warning.

## Decisions I was unsure about

- **Parallel rather than serial (IEC).** The decoder does both. "IEEE-488"
  means the parallel bus, so I chose that.
- **Pin layout.** Pins 8-14 reset to 0 (the strap is 0 on `ModelBench`), and
  sample 0 is recorded before any host write. A low DAV, ATN or EOI at
  sample 0 makes the decoder record a bogus `/00` command and warn. So the
  three control lines (and DIO8) go on uio pins, which float high until
  driven, and DIO1-7 go on the dedicated outputs, where a low level before
  the first byte is harmless. The contiguous `mov pins` window from base 8
  crosses pin 15, which has no output, so the firmware puts a dummy bit there
  and rearranges the word itself with `in osr/null` under `IN_RIGHT`. The host
  can therefore feed plain bytes.
- **EOI release.** EOI is released one tick after DAV, never together with
  the next word's ATN. ATN and EOI true at the same time is a parallel poll
  to this decoder.
- **Annotation class `raw`** rather than `data`/`text`, because it checks the
  command/address bytes too.

## Hard, missing or unclear in the manual

- isa.md §1 (Pins) and the bench: the manual describes the reset strap. It
  does not say that `ModelBench()` resets with strap 0, or how to tie
  `ui_in[7]` high on the bench before reset. I avoided the question with the
  pin layout above.
- isa.md §1: "pin 15: not connected" is in the output column, but it was not
  obvious that an `OUT_COUNT` window from base 8 includes it as a dead slot
  before wrapping to pin 0 (it follows from "pin (b + k) mod 16" in "Pin
  writes", §3).
- isa.md §2.4 doesn't say plainly what `in osr, n` reads: the OSR's current
  value (its low bits, without consuming them). I took it from "IN uses the
  low n bits" in the Sources list and it worked.
- The numbering in isa.md runs 2.1, 2.2, 2.3, 2.6, 2.4, 2.5 (§2.6 sits before
  §2.4), which is confusing to navigate.
