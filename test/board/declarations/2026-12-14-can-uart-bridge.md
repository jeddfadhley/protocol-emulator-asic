# Declaration: CAN → UART bridge with a real CAN sender (written before the run, 12 Dec 2026)

Row: a real bxCAN controller sends; Chronium (`can_bridge_rx` on engine 0) receives and ACKs each frame and `uart_tx_bridge` (engine 1) forwards it on its UART pin with the host idle. Tool: `pemu.can_uart_bridge` on branch **`can-uart-bridge` @ `d403b1cf`** (`sw/pemu/can_uart_bridge.py`, `sw/pemu/can_bridge.py`), not on `main`. Programs `can_bridge_rx.pasm` and `uart_tx_bridge.pasm` from that commit; firmware only, the lock bitstream is unchanged.

- **Peer:** the same Blue Pill and transceivers as the CAN TX row (BOOT0 = 0). The Pico/debugprobe log wire on PA9 is not needed.
- **Peer firmware, pinned:** `pazi88/STM32_CAN` `examples/Write` @ `3fe2247a356fb2bd8b16f4e84c60783701a5c598`, unmodified, own `hal_conf_extra.h`; STM32duino core 3.1.0; same FQBN as the CAN TX row. GPL-3.0. It sends 0x1A5, 0x1AC32CF5 (ext), 0xA63 (ext), 0x23, 0x55, DLC 8, a counter stepping once per 50 ms loop; `begin()` defaults to `retransmission = false` (STM32_CAN.h:313), so a frame nobody ACKs is lost.
- **Image:** `stm32can-Write.bin`, SHA-256 `45995a40a194db826fa6be376c72dd95c98bca68f065299de8a12422d81bd817` (flashed as `stm32can-Write.elf`, SHA-256 `5109b058…7537`).
- **Wiring:** as CAN TX (JA7 → A D, A R → JC3, A from JA6/JA5; PA12 → B D, B R → PA11). UART out on JB8 (pin 13), 1.5625 Mbaud 8N1.

## Commands (two runs, in this order)

Run A — readback, the result of record for the bridge function:

```
git -C <repo> switch --detach d403b1cf     # or a worktree at that commit
cd sw
python3 -m pemu.can_uart_bridge --seconds 0.3 --bit <lock .bit> \
    --peer-fw-sha 45995a40a194db826fa6be376c72dd95c98bca68f065299de8a12422d81bd817 --note "run A readback; HEAD <sha>"
```

Run B — with a capture, the result of record for the latency claim; only if a sigrok device records ≥ 24 MS/s on three channels (XIAO with sigrok-pico): D0 → JC3 (RXD), D1 → JA7 (TXD), D2 → JB8 (UART), GND. Start the capture, then:

```
python3 -m pemu.can_uart_bridge --seconds 0.3 --capture can-uart.sr --ch-rxd D0 --ch-txd D1 --ch-uart D2 --bit <lock .bit> \
    --peer-fw-sha 45995a40…d817 --note "run B capture <device, rate>; HEAD <sha>"
```

and press Enter when the `.sr` is saved. If no capture device works, run B is "not run", not a FAIL.

## GO rule (as the code implements it)

`can_uart_bridge.py:183` and `:191-196` (defaults `--expect write-example`, `--min-frames 5`, `:249-250`):

1. at least 5 good records in the packet RAM (`records_good >= min_frames`); good = parses, CRC good, status 0xFF (`:164`);
2. no bad record after the first good one (`records_bad == 0`); records before the first good one are a frame caught mid-way at start-up and do not decide GO (`:165-173`);
3. the UART engine's DMA pointer has reached the receiver's (`tx_behind_words == 0`, every record sent on the UART, `:174`);
4. the good frames are the Write example's five in order with no counter step missing and none foreign (`check_write_example`, `:90-118`; `missing == 0 and wrong == 0`, `:196`).

Run B adds (`:228-229`): sigrok's `can` decoder saw at least one ACKed frame, every ACKed frame has its UART record (`mismatches == 0`), no extra records, at least one latency measured with the UART idle, and every such latency from Chronium's ACK edge on TXD to the record's first start bit inside the predicted window. Window: `latency_window(500000, 3)` = 149–152 clocks = 2.98–3.04 µs at 50 MHz (`can_bridge.py:69-77`), widened each side by one sample period + 5 ns (`--skew-ns`, `can_uart_bridge.py:212-213`).

## Table cell

Run A GO → `docs/writeup.md` nine-protocols table, row **CAN**, receive role: Evidence → `Real device` ("Chronium ACKed N frames from a real STM32 bxCAN, standard and extended, and forwarded each on its UART with the host idle", 500 kbit/s). Run B GO adds the measured latency range to the bridge's own page, not to this table. NO-GO → the cell stays.

## Record rules (the same for every 14 Dec row)

- **Result of record:** the first *complete* run of the command above. Complete = the tool printed its final `GO` or `NO-GO` line and wrote its witness folder. Every complete run is published, whatever it says.
- **Harness fault** (not a FAIL; the witness is still kept and labelled `harness fault`): the run stopped on the Mac ↔ Basys 3 USB link, i.e. a `pemu.fpga.LinkError` (`sw/pemu/fpga.py:101`; messages such as "timeout: expected N bytes from the FPGA", "unexpected reply … to 'I'", "no USB serial port found"); or a Python traceback before the verdict line; or the tool refused to start (argument error, peer serial port missing, bitstream load failed). Where a tool catches `RuntimeError` (spi_rp2040, can_peer), a `LinkError` shows as "NO-GO: <message>"; the message decides, not the word NO-GO.
- **FAIL:** every other NO-GO, including `devbus.BusError` ("no answer from the engine"), SWD/JTAG protocol errors, a peer printout that never came, and a wiring mistake found afterwards.
- **Reruns:** allowed after a harness fault, or after a FAIL whose cause is found and fixed. Each rerun carries `--note "rerun N: <reason>"` and gets its own witness folder; the earlier folder stays published next to it. If the result of record is a FAIL and a rerun is GO, the write-up says both ("FAIL, then GO on rerun N after <cause>").
- **Changes:** a different command, GO rule, bitstream or peer image after the first run is a new row with a new declaration, not a rerun.
- **Bitstream:** the lock bitstream, SHA-256 `350824c426b26107e8bfeba8608a2a78b23e7fb39195bd9e5123b09ba91dff4f` (as in the 11 Dec runs), given with `--bit` so `run.json` records it; except where a row says otherwise.
- The tool's own code is the rule. Nothing in the tool is changed between this declaration and the run (branch and commit named above); `git rev-parse HEAD` goes into `--note`.
