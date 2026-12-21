# What is unavailable in this run

This run tests the chip with some of its features switched off. Treat the
chip as if it had been built without them. **This file overrides the manual
(docs/isa.md, docs/programming.md) wherever the two differ.** A hand-in that
uses any item below fails, whatever else it does. The check is mechanical:
the judge records every word your host code writes into instruction memory
and every host register access, and applies the rule in
`stranger/kit/ablation_rule.py` (read it: it is short, and it is the whole
rule).

## Unavailable

1. **Wait timeouts and the trap** (isa.md 2.2). No `wait ... timeout`: a
   WAIT instruction with its T bit set must not be in any program. A wait
   waits until its condition holds (or an armed `wake` condition does).
   `bench.setup()` still writes the TIMEOUT and TRAP registers; that is
   allowed and has no effect.
2. **The CRC unit and the CRC register** (isa.md 2.3). There is no `CRC`
   register at all, not even as a spare register: no `mov crc, ...`, no
   `mov ..., crc`, no `in crc, n`, no `mov crc, crc swap`. Leave every
   `EngineConfig` field that starts with `crc` at its default (`crc_in`,
   `crc_out`, `crc32`, `crc_fcs`, `crc_poly`, `crc_poly_x`, `crc_init`,
   `crc_init_x`), and write nothing but 0 to `CRCPOLY`, `CRC`, `CRCPOLY_X`
   or `CRC_X`. `SHIFT` bits 15:12 stay 0.
3. **The receive line decoder** (isa.md 2.6). `LINECFG`, `BITINC`, `LINEPH`
   and `LINESTAT` stay 0; input pins 12-14 carry no decoded signals.
4. **Half-clock ("late") pin writes** (isa.md section 1 and "MOV
   destinations and ops"). No `mov pins, ... late`.
5. **The packet RAM and DMA** (isa.md 3a). There is no packet RAM and no
   DMA channel:
   - the host must not read or write `RAM_DATA` (`bench.ram_write`,
     `bench.ram_read`);
   - no DMA transfer may be set up (`bench.dma`, `bench.dma_wide`, the
     `DMA0`/`DMA1` registers with a COUNT, the `DMAn_COUNT` registers);
   - the multiply unit's packet-RAM commands do not exist: `mput` with
     `mac.pa`, `mac.pb`, `mac.pw`, `mac.bias`, `mac.run`, `mac.wr`,
     `mac.inc` or `mac.rd`, and `mget` with `mac.rdq`.

   So the only path between the host and an engine is that engine's two
   4-word FIFOs through its FIFO register (`bench.push`, `bench.pop`,
   `bench.send`, `bench.drain`), the event flags and the readable engine
   registers, all under the host rule in TASK.md.

## Still there

Everything else in the manual: three engines with 512-word instruction
memories and pages, X, Y, ISR, OSR, TIME, side-set, delays, the FIFOs,
autopush and autopull, every other WAIT (pin, gpio, flag, edge, any edge),
`skip`, `wake`, `mov x, x + src`, the event flags, loopback, and the
multiply unit's arithmetic (`mac.cfg`, `mac.mula`, `mac.mul`, `mac.macc`,
`mac.log`, `mac.give`; results `mac.res`, `mac.acc0`-`mac.acc2`,
`mac.lgq`).

## Checking your hand-in

`stranger/kit/ablation_check.py` runs the runner unchanged and then prints
what the rule found:

    python3 stranger/kit/ablation_check.py stranger/kit/<runner>.py <the runner's own arguments>

It prints `ABLATION RULE: OK` or each use it found. Use only the host calls
of the bench API (docs/programming.md, "Test bench"); do not reach into the
bench object's internals.

If the protocol cannot be done on the chip without these features, say so:
"does not fit", with the reason, is a valid result. In NOTES.md, also say
which unavailable feature you would have used, for what, and what you did
instead.
