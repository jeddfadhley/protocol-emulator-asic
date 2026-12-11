# Overnight board soak, 9-10 December 2026

A second soak ran on 11 December with a different USB driver: [board-soak-2026-12-11.md](board-soak-2026-12-11.md).

One Basys 3 FPGA board ran Chronium for 8 hours while a laptop
compared it with the Python model and ran a bit-error-rate test (BERT) through
it. Every register compared was equal to the model, and no bit errors were
found. Eleven lockstep programs had to be rerun because a reply over the USB
link did not arrive. Each rerun passed.

This is an FPGA, not the chip. There was one board and one run.

## Result

| What | Count | Source |
|---|---|---|
| Lockstep runs (3 engines, 10 programs of 150 ticks each) | 196 runs, 294,000 ticks, 0 mismatches | [status.md](media/board-soak-2026-12-10/status.md) line 50 |
| BERT runs (PRBS-7, on-chip loopback, CLKDIV 31) | 185 runs, 1,204,253,046 bits, 0 errors | [status.md](media/board-soak-2026-12-10/status.md) line 50 |
| Programs rerun after a lost USB reply | 11, each passed when rerun | [soak.log](media/board-soak-2026-12-10/soak.log) lines 1-11 |
| Lockstep runs that failed | 0 (all 196 raw logs end in PASSED) | [status.md](media/board-soak-2026-12-10/status.md) line 50 |

The soak started at 23:56:59 on 9 Dec and ended at 08:01:52 on 10 Dec (GMT)
([chain.log](media/board-soak-2026-12-10/chain.log),
[status.md](media/board-soak-2026-12-10/status.md) lines 1 and 50).

## What ran

`soak.py` ([copy](media/board-soak-2026-12-10/soak.py)) repeats three
commands of `python3 -m pemu.fpga` until the time is up:

1. `check`: reads the chip ID through the FPGA's UART-to-SPI bridge. All 196
   checks read chip ID 0x5045, version 5, with the chip clocked at 50.000 MHz.
2. `lockstep --seed N --programs 10`: the board and the model get the same
   register writes (random programs and configurations, words in the TX
   FIFOs). All three engines are single-stepped one tick at a time. After
   every tick, each engine's registers, the pins and the flags are read from
   both and compared (`sw/pemu/hwcheck.py`). The seed went up by one on each
   run, from 101 to 296, so every run used different programs.
3. `bert --bits 1000000`: PRBS-7 at 142,045 bit/s, sent and received on
   Chronium pin 8 through the on-chip loopback (nothing wired). In a round
   where a reply was lost, the BERT step was skipped. That is why there are
   185 BERT runs and 196 lockstep runs.

The host tool was branch `board-counterparty`, commit 38eb562b. That commit
added three-engine lockstep and is not on main. The bitstream file loaded
into the FPGA was not recorded for this run. The chip ID and the version the
board reported are the ones the v5 RTL returns.

## The 11 reruns

In each case, one program of a lockstep run stopped with
`link error (timeout: expected 15 bytes from the FPGA, got 0)`. The tool
reset the chip and ran that program again from the start, and the rerun
passed. A register difference is never retried (`sw/pemu/hwcheck.py`,
`run`). The harness then counted a timeout, waited 30 s and skipped that
round's BERT.

| Time (GMT) | Run (seed) | Program | Raw log in `raw.tar.gz` |
|---|---|---|---|
| 00:23:46 | 111 | 3 | `raw/002154_lock111.log` |
| 00:58:33 | 125 | 9 | `raw/005642_lock125.log` |
| 01:23:20 | 135 | 10 | `raw/012136_lock135.log` |
| 01:55:35 | 148 | 9 | `raw/015345_lock148.log` |
| 02:05:23 | 152 | 1 | `raw/020334_lock152.log` |
| 02:12:39 | 155 | 5 | `raw/021052_lock155.log` |
| 02:17:29 | 157 | 9 | `raw/021538_lock157.log` |
| 02:32:16 | 163 | 1 | `raw/023029_lock163.log` |
| 02:44:38 | 168 | 9 | `raw/024251_lock168.log` |
| 03:09:21 | 178 | 9 | `raw/030735_lock178.log` |
| 06:36:54 | 262 | 9 | `raw/063506_lock262.log` |

Cause: no bytes came back over the USB-UART link between the laptop and the
board within the host's timeout. We did not find out where the reply was
lost (the laptop's USB stack, the board's USB-UART chip, or the FPGA bridge).
The laptop was also running other jobs that night. Ten of the eleven
happened before 03:10, and one at 06:36. No timeout came twice in a row
(the harness stops after two), and no `check` command failed.

## Limits

- This is an FPGA, not the chip: its pads and clock are not the chip's.
- There was one board and one 8-hour run.
- Lockstep compares registers, pins and flags after each single-stepped tick.
  It does not test the engines at full speed. The BERT runs at full speed,
  but only on one pin and only through the on-chip loopback.
- The bitstream used was not recorded (see above).

## Files

[docs/media/board-soak-2026-12-10/](media/board-soak-2026-12-10/):
`status.md` (the harness's table, every 10 minutes), `soak.log` (timeouts and
the final counts), `chain.log`, `soak.py`, and `raw.tar.gz` (all 577 command
logs). Each file's SHA-256 is in `SHA256SUMS`. Before publishing, one local path in `soak.py` was replaced by `<checkout>` and the archive was repacked with a neutral owner name; the log contents are unchanged.
