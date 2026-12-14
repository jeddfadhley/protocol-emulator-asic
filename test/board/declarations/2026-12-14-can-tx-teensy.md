# Declaration: CAN transmit, Teensy 4.0 FlexCAN peer (written before the run, 14 Dec 2026)

Why this row exists: no Blue Pill was available at the lab on 14 Dec, so the declared row [CAN TX → STM32 bxCAN](2026-12-14-can-tx.md) is **not run** (no peer), not a FAIL. This is a **new row** with a different peer, declared before it runs. The tool is unchanged.

Row: Chronium CAN transmit → the NXP i.MX RT1062's FlexCAN controller on a Teensy 4.0. Tool: `pemu.can_peer tx` (`sw/pemu/can_peer.py`, branch `main` @ `6efed817`; file last changed in `8f5bda4f`). Chronium program `can_tx.pasm`, unchanged; CRC and bit stuffing computed by the host (`pemu.can.tx_words`).

- **Peer:** Teensy 4.0 (owner's), FlexCAN on CAN2 (TX pin 1, RX pin 0), 500 kbit/s, normal mode: the controller itself checks stuffing, CRC and form and drives the ACK slot only for a frame it accepts. The audio shield may stay on (it uses neither pin).
- **Peer firmware: written for this row** (`private/peer-fw/teensy-can-peer/can2_peer/can2_peer.ino`, SHA-256 `b5a685ec…78bf`, published with the witness), on PJRC FlexCAN_T4 as bundled with Teensyduino; built with arduino-cli for `teensy:avr:teensy40`. Image `can2_peer.ino.hex`, SHA-256 `e13bdb6eefc70b192e7b1051dbb365ee21f4272eed5d089b0a53d8ae915709d0`. It never transmits; it prints each accepted standard frame on USB Serial in the STM32_CAN Read example's line format ("Channel:0 Standard ID:1A5 DLC: 2 buf: 0x3 0x41") so the tool's existing parser reads it. Unlike the Blue Pill row, the printing code is ours; the acceptance and the ACK are the NXP controller's.
- **Peer log path:** the Teensy's own USB serial port is `--peer-serial`.
- **Bus, one of two, chosen by the parts on the bench and named in `--bus`:**
  - `transceiver`: Chronium JA7 (pin 4) → transceiver A D; A R → JC3 (input pin 11); A from JA6/JA5. Teensy pin 1 → transceiver B D, B R → Teensy pin 0, B from the Teensy's 3.3 V. CANH–CANH, CANL–CANL twisted; 60 Ω measured across H–L with power off (photo).
  - `logic-level` (no transceivers): the tool's documented wired-AND bench bus, two Schottky diodes and a 4.7 kΩ pull-up (Siemens AP2921): each TX (JA7, Teensy pin 1) → diode cathode, anodes joined = bus; 4.7 kΩ from bus to 3.3 V; bus → JC3 and → Teensy pin 0. Off-spec (outside ISO 11898-2); the witness says so (`BUS_LABEL`).
- GND common.

## Command

```
cd sw
python3 -m pemu.can_peer tx --frames 20 --rate 500000 --bus <transceiver|logic-level> --bit <lock .bit> \
    --peer-serial /dev/cu.usbmodem<Teensy> --peer-fw-sha e13bdb6eefc70b192e7b1051dbb365ee21f4272eed5d089b0a53d8ae915709d0 \
    --note "peer Teensy 4.0 FlexCAN CAN2, can2_peer (written for this row); <60 ohm measured | diodes: part number>; HEAD <sha>"
```

## GO rule (as the code implements it)

The same as the Blue Pill row (`can_peer.py:298-303`): `go = not_acked == 0 and peer_missing == 0 and peer_extra == 0 and peer_order_ok` over 20 seeded random standard data frames: Chronium saw the ACK slot dominant for every frame; every frame is in the Teensy's log (`parse_stm32can`, `:86-99`, byte count equal to DLC); no extra logged frame with one of our IDs; the logged sequence equals the sent one exactly. Log collected until 1 s of silence after the last frame (`:223`).

Chronium is the only transmitter on the bus and the Teensy the only other node, so a dominant ACK slot means the FlexCAN controller accepted the frame.

## Table cell

GO with `--bus transceiver` → nine-protocols table, row **CAN**: Evidence `Waveform on the board` → `Real device` for transmit; What happened: "Frames ACKed and logged by a real CAN controller (NXP FlexCAN on a Teensy 4.0) through transceivers", 500 kbit/s. GO with `--bus logic-level` → the same, with "on a logic-level bench bus without transceivers (off-spec)". The note "the host computes CRC and stuffing for transmit" stays. May not say: "error frames, CAN FD, extended IDs" for transmit; may not say the peer firmware is stock. NO-GO → the cell stays.

## Record rules (the same for every 14 Dec row)

- **Result of record:** the first *complete* run of the command above. Complete = the tool printed its final `GO` or `NO-GO` line and wrote its witness folder. Every complete run is published, whatever it says.
- **Harness fault** (not a FAIL; the witness is still kept and labelled `harness fault`): the run stopped on the Mac ↔ Basys 3 USB link, i.e. a `pemu.fpga.LinkError` (`sw/pemu/fpga.py:101`; messages such as "timeout: expected N bytes from the FPGA", "unexpected reply … to 'I'", "no USB serial port found"); or a Python traceback before the verdict line; or the tool refused to start (argument error, peer serial port missing, bitstream load failed). Where a tool catches `RuntimeError` (spi_rp2040, can_peer), a `LinkError` shows as "NO-GO: <message>"; the message decides, not the word NO-GO.
- **FAIL:** every other NO-GO, including `devbus.BusError` ("no answer from the engine"), SWD/JTAG protocol errors, a peer printout that never came, and a wiring mistake found afterwards.
- **Reruns:** allowed after a harness fault, or after a FAIL whose cause is found and fixed. Each rerun carries `--note "rerun N: <reason>"` and gets its own witness folder; the earlier folder stays published next to it. If the result of record is a FAIL and a rerun is GO, the write-up says both ("FAIL, then GO on rerun N after <cause>").
- **Changes:** a different command, GO rule, bitstream or peer image after the first run is a new row with a new declaration, not a rerun.
- **Bitstream:** the lock bitstream, SHA-256 `350824c426b26107e8bfeba8608a2a78b23e7fb39195bd9e5123b09ba91dff4f` (as in the 11 Dec runs), given with `--bit` so `run.json` records it; except where a row says otherwise.
- The tool's own code is the rule. Nothing in the tool is changed between this declaration and the run (branch and commit named above); `git rev-parse HEAD` goes into `--note`.
