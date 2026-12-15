# Declaration: JTAG, original ESP32, tool with 8-cycle scan commands (written before the run, 14 Dec 2026)

Why this row exists: in [row 17](2026-12-14-jtag-esp32.md) the ESP32's two IDCODEs (0x120034E5 ×2) and IR captures read correctly, but in both exact-ID runs the BYPASS pattern came back wrong. The bits were wrong exactly where a 64-cycle engine command outran the 4-word FIFOs, so the engine waited for host data in the middle of the command. Row 17's results stand as published, FAILs included. The fix is in the host tool only: `JtagHost` gains `max_cycles`, and `jtag_target` uses `SCAN_CHUNK = 8`. Each engine command is then one count word, one data word and one TDO word, so any wait falls between commands. The chip and `jtag.pasm` are unchanged. Model tests, all passed: `test_jtag_chunk.py` 2 (command sizes are 8 or fewer; the split changes no bit clocked or read at 5, 40, 64 or 288 bits); `test_board_txrx.py -k "jtag or tap"` 5; `test_asm_timing.py` and `test_spec_audit.py` 98. The model never showed the fault, so only this run can show whether the fix works. Changing the tool makes this a new row.

Everything is as row 17 (board, wiring including the 4.7 kΩ TDO pull-up to JC6 and GND to JB5, bitstream, GO rule), except:
- **Tool:** `pemu.jtag_target` on branch **`link-retry` @ `8985b1a2`**.
- **One run, exact ID:** `--expect 0x120034E5`. There is no separate unexpected-ID run, and this single run is the result of record.

## Command
```
cd sw    # worktree at link-retry 8985b1a2
python3 -m pemu.jtag_target --bit <lock .bit> --expect 0x120034E5 --note "peer ESP32-WROOM-32 dev board (tech hub); 4.7 kOhm TDO pull-up; tool link-retry 8985b1a2 (8-cycle commands); HEAD <sha>"
```

## Record rules
The same as every 14 Dec row (see the [Teensy bridge row](2026-12-14-can-uart-bridge-teensy.md#record-rules-the-same-for-every-14-dec-row)).
