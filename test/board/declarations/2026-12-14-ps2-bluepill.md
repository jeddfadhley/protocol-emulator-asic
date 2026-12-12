# Declaration: PS/2 host with a Blue Pill keyboard emulator (written before the run, 12 Dec 2026)

Row: Chronium as PS/2 host ↔ an STM32F103 emulating a PS/2 keyboard. Tool: `pemu.ps2_peer` (`sw/pemu/ps2_peer.py`, branch `main` @ `656ae5fc`; file last changed in `8f5bda4f`). Chronium program `ps2_host.pasm` (1 µs ticks, CLKDIV 49), unchanged.

- **Peer:** STM32F103C8 "Blue Pill", BOOT0 = 0, own USB power.
- **Peer firmware, pinned:** `Harvie/ps2dev` tag `v0.0.4` = `15cb56c78ddccfeeeccf4e26e04d2385c380a1f4`, `examples/ps2_keyboard/ps2_keyboard.pde`, unmodified (`PS2dev keyboard(3, 2)`: Arduino pin 3 = PB6 = CLK, pin 2 = PB7 = DATA on the STM32duino `PILL_F103Cx` variant, `variant_PILL_F103Cx.h:23-24`). Types `1` (make 0x16, break F0 16) about once a second; answers ED, FF, F2 (`src/ps2dev.cpp:245-282`). MIT. STM32duino core 3.1.0; FQBN as the CAN rows. The library is marked `architectures=avr`; it builds with that warning only.
- **Image:** `ps2dev-ps2_keyboard.bin`, SHA-256 `5ba6f3698d41c01bd0a673712014631c5f632d9fcaa804f2c69784d72c175f60` (flashed as `ps2dev-ps2_keyboard.elf`, SHA-256 `910d19fc…9638`).
- **Wiring:** JA3 (pin 2) ↔ PB7 (DATA), JA4 (pin 3) ↔ PB6 (CLK), 4.7 kΩ from each line to JA6 (3.3 V), GND common.

## Command

```
cd sw
python3 -m pemu.ps2_peer --seconds 6 --ask-leds --bit <lock .bit> \
    --peer-fw-sha 5ba6f3698d41c01bd0a673712014631c5f632d9fcaa804f2c69784d72c175f60 --note "HEAD <sha>"
```

## GO rule (as the code implements it)

`ps2_peer.py:196`: `go = typing ok and frame_errors == 0 and commands_failed == 0`:

1. listen 6 s: every received frame has start 0, odd parity, stop 1 (`decode`, `:54-60`; `frame_errors`, `:166`);
2. every make code is 0x16, no break without its make (`check_typing`, `:137`), and at least `int(seconds) − 1` = 5 makes (`:170`);
3. commands, each with a line ACK first (`:116`), codes 16/F0 typed meanwhile left out (`:111-114`): 0xED → FA; LED byte 0x02 → FA; 0xFF → FA, AA; 0xF2 → FA, AB, 83 (`:176-177`).

The `--ask-leds` answer is recorded only, not judged (`:189-190`). Expect the Blue Pill's PC13 LED to go **off** after LED byte 0x02: the example does `digitalWrite(LED_BUILTIN, leds)` and that LED is active-low.

Known edge, stated before the run: if the 6 s window closes between the F0 and the 16 of a break, `check_typing` counts the lone F0 as a make (`:124`, `:132`) and the run is NO-GO. That is a FAIL under these rules (about a 2 ms window in each 1 s).

## Table cell

GO → `docs/writeup.md` nine-protocols table, row **PS/2**, Evidence `Simulation` → `Real device`. What happened: "Scan codes from a PS/2 keyboard emulated by an STM32 running the ps2dev library (unmodified); it obeyed the LED, reset and identify commands." May not say: "5 V tolerant", "a real keyboard". NO-GO → the cell stays.

## Record rules (the same for every 14 Dec row)

- **Result of record:** the first *complete* run of the command above. Complete = the tool printed its final `GO` or `NO-GO` line and wrote its witness folder. Every complete run is published, whatever it says.
- **Harness fault** (not a FAIL; the witness is still kept and labelled `harness fault`): the run stopped on the Mac ↔ Basys 3 USB link, i.e. a `pemu.fpga.LinkError` (`sw/pemu/fpga.py:101`; messages such as "timeout: expected N bytes from the FPGA", "unexpected reply … to 'I'", "no USB serial port found"); or a Python traceback before the verdict line; or the tool refused to start (argument error, peer serial port missing, bitstream load failed). Where a tool catches `RuntimeError` (spi_rp2040, can_peer), a `LinkError` shows as "NO-GO: <message>"; the message decides, not the word NO-GO.
- **FAIL:** every other NO-GO, including `devbus.BusError` ("no answer from the engine"), SWD/JTAG protocol errors, a peer printout that never came, and a wiring mistake found afterwards.
- **Reruns:** allowed after a harness fault, or after a FAIL whose cause is found and fixed. Each rerun carries `--note "rerun N: <reason>"` and gets its own witness folder; the earlier folder stays published next to it. If the result of record is a FAIL and a rerun is GO, the write-up says both ("FAIL, then GO on rerun N after <cause>").
- **Changes:** a different command, GO rule, bitstream or peer image after the first run is a new row with a new declaration, not a rerun.
- **Bitstream:** the lock bitstream, SHA-256 `350824c426b26107e8bfeba8608a2a78b23e7fb39195bd9e5123b09ba91dff4f` (as in the 11 Dec runs), given with `--bit` so `run.json` records it; except where a row says otherwise.
- The tool's own code is the rule. Nothing in the tool is changed between this declaration and the run (branch and commit named above); `git rev-parse HEAD` goes into `--note`.
