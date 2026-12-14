# Declaration: CAN → UART bridge, Teensy sender that waits for "go" (written before the run, 14 Dec 2026)

Why this row exists: the [Teensy bridge row](2026-12-14-can-uart-bridge-teensy.md), run A, was a **FAIL** (result of record, published). All 51 records parsed with good CRCs and were forwarded on the UART, but `check_write_example` found frames out of order at the start of the ring (and one bad record). Cause found: `can2_write` starts sending at boot, about 20 s before Chronium's bridge was listening; with nobody ACKing, frames queued up in FlexCAN's TX queue and mailboxes and came out in mailbox priority order, not written order, once Chronium began ACKing. The last 7 loops (35 frames) are in order. Fixing it changes the peer image, so under the record rules this is a **new row**, not a rerun. The old row's FAIL stands.

Row: as the Teensy bridge row. NXP FlexCAN (Teensy 4.0) sends; Chronium (`can_bridge_rx` on engine 0) receives and ACKs each frame and `uart_tx_bridge` (engine 1) forwards it on its UART with the host idle. Tool: `pemu.can_uart_bridge` on branch **`can-uart-bridge` @ `d403b1cf`**, unchanged; lock bitstream unchanged; same command and GO rule as that row's run A.

- **Peer firmware: written for this row** (`private/peer-fw/teensy-can-write-go/can2_write_go/can2_write_go.ino`, SHA-256 `001b8e806eaa3af0925cf10b825319b6fc3234f44e4e9d8ccefa933fbfc10faa`, published with the witness). Image `can2_write_go.ino.hex`, SHA-256 `8d9470d2f9f8cb1058a8a371482d98f1d4a4cccd3ac1ba25389e15e0f0a9f4c2`. Identical frames and timing to `can2_write` (the five frames `can_uart_bridge.write_example(counter)` lists, 1 ms apart, every 50 ms, counter from 0) with one change: it sends nothing until the Mac writes the character `g` on its USB serial port.
- **Procedure:** load the lock bitstream; flash/restart the Teensy (it prints `waiting for g`); start the command below; when the tool prints `bridge running`, the Mac writes `g` to the Teensy's serial port (a small script watching the tool's output does this; its log goes in the witness notes). The 0.3 s window then holds about 6 loops (~30 frames), all sent while Chronium was ACKing.
- **Wiring:** as the Teensy CAN TX row (diode bus, 1N5819, 4.7 kΩ). UART out on JB8, nothing connected.

## Command (run A only)
```
cd sw    # worktree at d403b1cf
python3 -m pemu.can_uart_bridge --seconds 0.3 --bit <lock .bit> \
    --peer-fw-sha 8d9470d2f9f8cb1058a8a371482d98f1d4a4cccd3ac1ba25389e15e0f0a9f4c2 --note "run A readback; peer Teensy 4.0 FlexCAN can2_write_go (written for this row; 'g' sent at 'bridge running'); bus <transceiver|diode>; HEAD <sha>"
```
Run B (capture) is **not run** for this row.

## GO rule
Exactly as the [Teensy bridge row](2026-12-14-can-uart-bridge-teensy.md#go-rule-as-the-code-implements-it), run A: ≥ 5 good records, no bad record after the first good one, the UART DMA caught up, and the Write example's five frames in order with no counter step missing and none foreign (`missing == 0 and wrong == 0`).

## Table cell
GO → nine-protocols table, row **CAN**, receive role, as the Teensy bridge row's GO text ("on a logic-level bench bus (off-spec)"), and the write-up says the first row's FAIL and its cause. NO-GO → the cell stays.

## Record rules
The same as every 14 Dec row (see the [Teensy bridge row](2026-12-14-can-uart-bridge-teensy.md#record-rules-the-same-for-every-14-dec-row)).
