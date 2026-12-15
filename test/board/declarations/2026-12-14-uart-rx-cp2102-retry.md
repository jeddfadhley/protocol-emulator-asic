# Declaration: UART receive, CP2102, tool with the link-retry fix (written before the run, 14 Dec 2026)

Why this row exists: [row 18](2026-12-14-uart-rx-cp2102.md) (CP2102) and [row 16](2026-12-14-uart-rx-teensy.md) (Teensy) stopped on a host-link timeout, `timeout: expected 129 bytes from the FPGA, got 0`. Both are harness faults, published. Row 18 had 0 wrong bytes in the 458,752 received; row 16 had 6,095 wrong bytes before it stopped, and that stays in its record. Found off the record on the same board: plain packet-RAM reads with no engine running fail the same way after a few hundred 16- or 64-word reads, while 3,000 single-register reads never failed. So the Mac → bridge direction occasionally loses a byte of a long read request. The fix is in the host tool only: `pemu_board.Pemu.ram_read` redoes a timed-out 64-word chunk from its own address after the link resyncs, at most 3 times, and counts each retry (`link_retries`, recorded in the result). On the board: 300 reads of 1,024 known words gave 0 mismatches, with 1 retry. Model tests: `test_ram_read_retry.py` 3 passed; `test_board_txrx.py` and `test_board_driver.py` 48 passed. Changing the tool makes this a new row.

Everything is as row 18 (sender, wiring, rates 115,200 and 230,400 Bd, 1 MiB each, seed 101, GO rule) except:
- **Tool:** `pemu.uart_debugprobe` on branch **`link-retry` @ `7f240574`** (main @ 6efed817 plus the commit above).
- **Retries are reported, not judged:** the GO rule is unchanged. A retry only re-reads RAM that the receiver already wrote, and the byte comparison is still over every byte.

## Command
```
cd sw    # worktree at link-retry 7f240574
python3 -m pemu.uart_debugprobe --uart <CP2102 port> --rates 115200,230400 --bit <lock .bit> \
    --peer-board "SB Components USB to TTL (CP2102)" --peer-fw "none (CP2102 fixed-function)" \
    --note "sender: CP2102 USB-UART (SB Components), TXD -> JC1; tool link-retry 7f240574; HEAD <sha>"
```

## Record rules
The same as every 14 Dec row (see the [Teensy bridge row](2026-12-14-can-uart-bridge-teensy.md#record-rules-the-same-for-every-14-dec-row)).
