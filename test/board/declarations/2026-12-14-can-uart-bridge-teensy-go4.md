# Declaration: CAN → UART bridge, Teensy sender: wait 100 ms after "go", 4 loops, then stop (written before the run, 14 Dec 2026)

Why this row exists: the [row 13 run A](2026-12-14-can-uart-bridge-teensy-go.md) was a **FAIL** (result of record, published). A diagnostic capture (XIAO RP2040 with sigrok-pico at 5 MS/s on BUS, JA7 and the Teensy's TX; `diag/bridge-order.sr`, published as a diagnostic, decides nothing) found two causes, neither in Chronium's bridge:
1. Chronium only began ACKing **26.6 ms** after the Mac wrote `g` (the tool prints `bridge running` while its last setup writes are still in transit). The Teensy's first frames were NACKed and retried (0x1A5 ×7, 0xA63 ×81), and once ACKed, the queued frames came out in FlexCAN mailbox order (0xA63, 0x23, 0x55, 0x1A5, 0x1AC32CF5). From then on every frame was ACKed, 1.000 ms apart, in order.
2. The tool reads the receiver's pointer **before** stopping the engines. A frame arriving in between is written past the pointer and is read back as the oldest record. Because `g` lines the loops up with the 0.3 s window, loop 7 always landed there.

The tool is **not** changed. Both causes are removed at the peer. The rows 12 and 13 FAILs stand.

Row: as row 13. Tool `pemu.can_uart_bridge` on branch **`can-uart-bridge` @ `d403b1cf`**, unchanged; lock bitstream unchanged; same command and GO rule.

- **Peer firmware: written for this row** (`private/peer-fw/teensy-can-write-go4/can2_write_go4/can2_write_go4.ino`, SHA-256 `1c9cce5e8a33319a1e4d31c38df5aae3c4ee4f30f311b309814c97126800443d`, published with the witness). Image `can2_write_go4.ino.hex`, SHA-256 `a1691255f3eb0c3a6c95da58d98c3e9951d6c2d55bd83bf1a4bd03b107f48da7`. The same frames as row 13, with two changes: after `g` it waits **100 ms**, then sends **exactly 4 loops** (counters 0–3, 20 frames, at about 100, 150, 200 and 250 ms) and then sends nothing more.
- **Procedure:** as row 13. Load the lock bitstream, restart the Teensy (`waiting for g`), start the command, and write `g` when the tool prints `bridge running` (`bridge_go.py`, kept with the witness). The tool reads back about 350 ms after `g` (measured in the row 13 diagnostics), about 100 ms after the last frame.
- **Expected if the bridge works:** 20 good records, counters 0–3, in order, none missing, none bad.
- **Wiring:** as the Teensy CAN TX row (diode bus, 1N5819, 4.7 kΩ). The XIAO capture leads may stay on and do not take part.

## Command (run A only)
```
cd sw    # worktree at d403b1cf
python3 -m pemu.can_uart_bridge --seconds 0.3 --bit <lock .bit> \
    --peer-fw-sha a1691255f3eb0c3a6c95da58d98c3e9951d6c2d55bd83bf1a4bd03b107f48da7 --note "run A readback; peer Teensy 4.0 FlexCAN can2_write_go4 (written for this row; 'g' sent at 'bridge running'); bus <transceiver|diode>; HEAD <sha>"
```

## GO rule
As [row 12](2026-12-14-can-uart-bridge-teensy.md#go-rule-as-the-code-implements-it), run A, unchanged.

## Table cell
GO → nine-protocols table, row **CAN**, receive role, as row 12's GO text ("on a logic-level bench bus (off-spec)"). The write-up names rows 12 and 13 as FAILs, with their causes. NO-GO → the cell stays.

## Record rules
The same as every 14 Dec row (see [row 12](2026-12-14-can-uart-bridge-teensy.md#record-rules-the-same-for-every-14-dec-row)).
