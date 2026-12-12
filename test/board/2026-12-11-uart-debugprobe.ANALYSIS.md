# Analysis of this FAIL (written after the run, 11 Dec 2026)

The verdict stays FAIL. This page changes no file in the witness folder `2026-12-11-uart-debugprobe/`. It sits beside that folder, because `tools/check_witness.py` allows no unlisted file inside it. It reads `run.json`, `logs/log.txt` and the debugprobe source at tag `debugprobe-v2.3.1` (commit 39e3c8d1).

## What failed at 231,481 Bd

The stream stopped. No received byte was wrong.

| fact | value | how we know |
|---|---|---|
| bytes received | 884,544 | `run.json` |
| received data | exactly the first 884,544 bytes sent | SHA-256 of `Random(102).randbytes(1 MiB)[:884544]` equals the received hash `d954deb9…` |
| short block 1 | block 863: 832 of 1,024 bytes, then nothing | the hash matches only with block 863 cut at 832 |
| short block 2 | block 864: 0 of 1,024 bytes | log line "block 864: nothing arrived" |
| "1,216 byte errors" | 192 + 1,024 missing bytes | the tool counts a missing byte as an error |
| framing, overflow, stray bytes | 0 | `run.json` |

Blocks 0 to 862 arrived complete and byte-exact. The stop came about 81 s into the rate. The Mac then took about 190 s to close the probe's port (19:37:39 to 19:40:48 in the log).

At 1,562,500 Bd nothing arrived in block 0. That rate reopened the port straight after the slow close.

## What debugprobe v2.3.1 does with these rates

- `tud_cdc_line_coding_cb` in `src/cdc_uart.c` passes any rate to `uart_init`. There is no clamp and no refusal. Only 9,728 Bd is special: it starts AutoBaud.
- The UART thread wakes every `160e6 / baud` µs, rounded down to a 50 µs tick. It moves at most 16 bytes per wake.
- That ceiling is about 24.6 kB/s at 231,481 Bd, against a 23.1 kB/s line. At 1,562,500 Bd it is 160 kB/s against 156 kB/s. Both margins are thin.
- The CDC receive buffer is 64 bytes (`CFG_TUD_CDC_RX_BUFSIZE`).
- "XIAO says uart N" and `xiao_bytes_sent` come from the Mac side. They are the requested rate and the bytes the Mac wrote. The probe reports neither.

## What this says

- The same bitstream (`350824c4…`) on the same wire took 1 MiB byte-exact at 231,481 and 1,562,500 Bd from our own XIAO sender. Three cold runs gave 9 of 9 rates GO (`test/board/2026-12-09-xiao-uart-hw-reverse`).
- This run shows a clean prefix, then silence, with no framing error, overflow or stray byte. That pattern fits a sender or USB path that stopped.
- Speculation: the probe's CDC path stalled. The slow port close fits this. If so, the 1,562,500 Bd result says nothing about the receiver.
- Not ruled out: a receiver fault that stops input without raising a flag. Nothing in this run watched the wire itself.

## Next test

A new pre-declared run in a new folder. This FAIL is not rerun.
