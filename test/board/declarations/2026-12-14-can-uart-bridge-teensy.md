# Declaration: CAN → UART bridge, Teensy 4.0 FlexCAN sender (written before the run, 14 Dec 2026)

Why this row exists: no Blue Pill at the lab on 14 Dec, so the declared [bridge row with the STM32 bxCAN sender](2026-12-14-can-uart-bridge.md) is **not run** (no peer), not a FAIL. New row, different peer, declared before it runs; tool unchanged.

Row: the NXP i.MX RT1062's FlexCAN (Teensy 4.0) sends; Chronium (`can_bridge_rx` on engine 0) receives and ACKs each frame and `uart_tx_bridge` (engine 1) forwards it on its UART pin with the host idle. Tool: `pemu.can_uart_bridge` on branch **`can-uart-bridge` @ `d403b1cf`**, unchanged; the lock bitstream is unchanged.

- **Peer:** Teensy 4.0, FlexCAN on CAN2 (TX pin 1, RX pin 0), 500 kbit/s, normal mode; on the same bus as the [Teensy CAN TX row](2026-12-14-can-tx-teensy.md) (transceivers, or the diode bus; the `--note` names which). Chronium and the Teensy are the only nodes.
- **Peer firmware: written for this row** (`private/peer-fw/teensy-can-write/can2_write/can2_write.ino`, SHA-256 `3e020676…7eed`, published with the witness), PJRC FlexCAN_T4 as bundled with Teensyduino. Image `can2_write.ino.hex`, SHA-256 `f3b0a6357b1578777132cadb7cdcc278aca2c510afc46802ce05894ee71333bc`. Every 50 ms it sends the five frames that `can_uart_bridge.write_example(counter)` lists (0x1A5, 0x1AC32CF5 ext, 0xA63 ext, 0x23, 0x55, DLC 8, the same data and counter positions as the STM32_CAN Write example), one per millisecond so that FlexCAN cannot reorder them, then steps the counter.
- **One difference from the Blue Pill row, stated before the run:** FlexCAN retransmits a frame nobody ACKs (the STM32_CAN example turns retransmission off). A frame Chronium fails to ACK therefore shows as a late or repeated frame rather than a counter gap; a frame recorded twice still fails the GO rule below (`check_write_example` then counts the skipped loop positions as `missing`), but a frame ACKed only on its second try is not visible in readback. Run B's capture shows every attempt on the bus.
- **Wiring:** as the Teensy CAN TX row. UART out on JB8 (pin 13), 1.5625 Mbaud 8N1.

## Commands (two runs, in this order)

Run A — readback, the result of record for the bridge function:

```
cd sw    # worktree at d403b1cf
python3 -m pemu.can_uart_bridge --seconds 0.3 --bit <lock .bit> \
    --peer-fw-sha f3b0a6357b1578777132cadb7cdcc278aca2c510afc46802ce05894ee71333bc --note "run A readback; peer Teensy 4.0 FlexCAN can2_write (written for this row); bus <transceiver|diode>; HEAD <sha>"
```

Run B — with a capture, the result of record for the latency claim; only if the XIAO with sigrok-pico records ≥ 24 MS/s on three channels: sigrok D2 (XIAO D6) → JC3 (RXD), D3 (XIAO D7) → JA7 (TXD), D4 (XIAO D8) → JB8 (UART), GND. Start the capture, then:

```
python3 -m pemu.can_uart_bridge --seconds 0.3 --capture can-uart.sr --ch-rxd D2 --ch-txd D3 --ch-uart D4 --bit <lock .bit> \
    --peer-fw-sha f3b0a635…33bc --note "run B capture XIAO sigrok-pico <rate>; HEAD <sha>"
```

If no capture works, run B is "not run", not a FAIL.

## GO rule (as the code implements it)

`can_uart_bridge.py:183` and `:191-196` (defaults `--expect write-example`, `--min-frames 5`, `:249-250`):

1. at least 5 good records in the packet RAM (`records_good >= min_frames`); good = parses, CRC good, status 0xFF (`:164`);
2. no bad record after the first good one (`records_bad == 0`); records before the first good one are a frame caught mid-way at start-up and do not decide GO (`:165-173`);
3. the UART engine's DMA pointer has reached the receiver's (`tx_behind_words == 0`, every record sent on the UART, `:174`);
4. the good frames are the Write example's five (as the Teensy sends them) in order with no counter step missing and none foreign (`check_write_example`, `:90-118`; `missing == 0 and wrong == 0`, `:196`).

Run B adds (`:228-229`): sigrok's `can` decoder saw at least one ACKed frame, every ACKed frame has its UART record (`mismatches == 0`), no extra records, at least one latency measured with the UART idle, and every such latency from Chronium's ACK edge on TXD to the record's first start bit inside the predicted window. Window: `latency_window(500000, 3)` = 149–152 clocks = 2.98–3.04 µs at 50 MHz (`can_bridge.py:69-77`), widened each side by one sample period + 5 ns (`--skew-ns`, `can_uart_bridge.py:212-213`).

## Table cell

Run A GO → nine-protocols table, row **CAN**, receive role: Evidence → `Real device` ("Chronium ACKed N frames from a real CAN controller (NXP FlexCAN on a Teensy 4.0), standard and extended, and forwarded each on its UART with the host idle", 500 kbit/s; "on a logic-level bench bus (off-spec)" if the diode bus). May not say the sender's firmware is stock. Run B GO adds the measured latency range to the bridge's own page. NO-GO → the cell stays.

## Record rules (the same for every 14 Dec row)

- **Result of record:** the first *complete* run of the command above. Complete = the tool printed its final `GO` or `NO-GO` line and wrote its witness folder. Every complete run is published, whatever it says.
- **Harness fault** (not a FAIL; the witness is still kept and labelled `harness fault`): the run stopped on the Mac ↔ Basys 3 USB link, i.e. a `pemu.fpga.LinkError` (`sw/pemu/fpga.py:101`; messages such as "timeout: expected N bytes from the FPGA", "unexpected reply … to 'I'", "no USB serial port found"); or a Python traceback before the verdict line; or the tool refused to start (argument error, peer serial port missing, bitstream load failed). Where a tool catches `RuntimeError` (spi_rp2040, can_peer), a `LinkError` shows as "NO-GO: <message>"; the message decides, not the word NO-GO.
- **FAIL:** every other NO-GO, including `devbus.BusError` ("no answer from the engine"), SWD/JTAG protocol errors, a peer printout that never came, and a wiring mistake found afterwards.
- **Reruns:** allowed after a harness fault, or after a FAIL whose cause is found and fixed. Each rerun carries `--note "rerun N: <reason>"` and gets its own witness folder; the earlier folder stays published next to it. If the result of record is a FAIL and a rerun is GO, the write-up says both ("FAIL, then GO on rerun N after <cause>").
- **Changes:** a different command, GO rule, bitstream or peer image after the first run is a new row with a new declaration, not a rerun.
- **Bitstream:** the lock bitstream, SHA-256 `350824c426b26107e8bfeba8608a2a78b23e7fb39195bd9e5123b09ba91dff4f` (as in the 11 Dec runs), given with `--bit` so `run.json` records it; except where a row says otherwise.
- The tool's own code is the rule. Nothing in the tool is changed between this declaration and the run (branch and commit named above); `git rev-parse HEAD` goes into `--note`.
