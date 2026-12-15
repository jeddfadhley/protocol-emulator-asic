# Second overnight board soak, 11 December 2026

A second overnight soak on the board ran 357,000 lockstep ticks with 0 mismatches. It sent 1,004,191,077 loopback bits with 0 errors. It lost 0 USB replies, and the first soak lost 11.

One Basys 3 ran Chronium from 00:12:15 to 07:31:21 GMT, 7.32 hours. The Mac ran the same loop as the [first soak](board-soak.md): `check`, a lockstep run, then a bit-error test. The bitstream and the host tool (`board-counterparty` 38eb562b) were the same. The USB driver was different: pyftdi over libusb in place of the macOS serial port.

## Result

| What | 9-10 Dec, macOS serial port (8.08 h) | 11 Dec, pyftdi (7.32 h) |
|---|---|---|
| Lockstep runs, 3 engines, 10 programs of 150 ticks | 196 | 238 |
| Lockstep ticks | 294,000 | 357,000 |
| Lockstep mismatches | 0 | 0 |
| Bit-error runs that gave a count | 185 | 234 of 238 |
| Bits through the on-chip loopback | 1,204,253,046 | 1,004,191,077 |
| Bit errors | 0 | 0 |
| Programs rerun after a lost USB reply | 11 | 0 |
| Harness timeouts | 11 | 0 |

## Limits

- The two board soaks used different USB drivers on a laptop that ran other jobs, so the drop from 11 lost replies to 0 cannot be put down to the driver alone. The second soak's link answered in about 12 ms, against about 16 ms in the first. In it, 4 of 238 bit-error runs stopped on an assertion in the host tool and gave no count.
- The link's FTDI latency timer was about 12 ms during `check`, lockstep and the bit-error test. pyftdi resets the timer whenever the host tool changes its read timeout. The first soak's serial port answered in about 16 ms, measured on another day.
- The 4 bit-error runs that gave no count stopped on `AssertionError: reports out of order` in the host tool's poller. The link kept answering, and the next round's check and lockstep passed. Those runs add nothing to the bit total. The first soak had no such stop.
- This is an FPGA, not the chip. One board, one night.
- Lockstep single-steps the engines, so it does not test them at full speed. The bit-error test uses one pin through the on-chip loopback, with nothing wired.

## Records

The counts are in [summary.json](media/overnight-2026-12-11/summary.json), copied from the harness's final line. The raw logs hold local paths and are kept private. Their SHA-256 sums:

```
d8744cfbc15e925b48fffe2d3b8204acf9b0c600f627a043714b392f2c4956e5  status.md
9fd5354a5638c58976b6b02c37cc12e5dbbf618567829a635306adeb8b326d62  soak.log
b7253c28bafe0cc8a5275c7732ed455b68c2d727c3a72456ce5f82d883df1dad  raw.tar.gz  (952 command logs)
4bed4d036191586a7d53342b324fd8634fc0e585d2735b15ca9772856e50071a  soak_pyftdi.py
1b1197a61f2f83421777821af4267cd23047567073851e0abedc773d2e00fa7a  pyftdi_cli.py
350824c426b26107e8bfeba8608a2a78b23e7fb39195bd9e5123b09ba91dff4f  pemu_basys3.bit
```
