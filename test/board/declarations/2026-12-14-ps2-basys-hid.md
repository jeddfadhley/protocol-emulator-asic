# Declaration: PS/2 host with a USB keyboard through the Basys 3's HID bridge (written before the run, 12 Dec 2026)

Row: Chronium as PS/2 host ↔ the Basys 3's own PIC24 USB-HID host (Digilent factory firmware), which presents a USB keyboard as a PS/2 device. Tool: `pemu.ps2_bridge` on branch **`basys-ps2-bridge` @ `c5373613`** (`sw/pemu/ps2_bridge.py`), not on `main`. Chronium program `ps2_host.pasm`, unchanged.

- **Bitstream: NOT the lock bitstream.** The PS/2 bridge variant `pemu_basys3_ps2.bit` (built from `53a18371`, `fpga/basys3/pemu_basys3_ps2.v`: Chronium pins 2/3 wired to PS2Data B17 / PS2Clk C17, open drain; chip RTL unchanged), SHA-256 `431393a4105ee15507a35f57a1baa95f9ab8856981b759f666566bde92975e46` (the tool's `VARIANT_SHA256`, `ps2_bridge.py:44`). The lock bitstream is reloaded straight after this row.
- **Peer:** the Basys 3's PIC24 with Digilent's firmware as shipped (not ours, not modified, not hashable: there is no image to hash). Keyboard: one plain USB keyboard straight into the Basys 3's USB-A port (no hub, no keyboard+mouse combo); make and model recorded with `--keyboard`.
- **Wiring:** none.

## Command

```
git -C <repo> switch --detach c5373613     # or a worktree at that commit
cd sw
python3 -m pemu.ps2_bridge --bit <path>/pemu_basys3_ps2.bit --keyboard "<make model as printed>" --note "HEAD <sha>"
```

The tool loads the bitstream with `openFPGALoader -b basys3` (SRAM), then: type `chronium` within 15 s and press Enter; answer y/n to "Is the keyboard's Caps Lock LED on now?" from what is seen.

## GO rule (as the code implements it)

`ps2_bridge.py:139-140`: `go = typing ok and frame_errors == 0 and commands_failed == 0 and led_confirmed and is_variant is not False`:

1. the make codes spell `chronium` (scan code set 2), each released, no break without its make (`check_typing` from `ps2_peer.py:119-140`, called at `:100`);
2. no parity or framing error (`:98`);
3. commands, each with a line ACK (`:123-132`): 0xED → FA; 0x04 (Caps Lock on) → FA; 0xED → FA; 0x00 → FA; 0xEE → EE; 0xFF → FA, AA (Basys 3 Reference Manual 6.2, Table 3);
4. the owner answered `y` to the Caps Lock question (`led_confirmed`, `:138`);
5. the loaded `.bit` hashes to the variant SHA above (`is_variant`, `:65-66`).

A typing mistake shows in the decoded make codes and makes the run NO-GO: a FAIL under these rules (type slowly). An `openFPGALoader` failure before the run is a harness fault (`:175-178`).

## Table cell

GO → `docs/writeup.md` nine-protocols table, row **PS/2**, Evidence `Simulation` → `Real device` (with the Blue Pill row, or alone). What happened names it: "a USB keyboard through the Basys 3's PIC24 USB-to-PS/2 bridge (Digilent firmware); Caps Lock LED, echo and reset obeyed", and that this run used a variant bitstream that only re-routes two pins. May not say: "a PS/2 keyboard", "the lock bitstream". NO-GO → the cell stays.

## Record rules (the same for every 14 Dec row)

- **Result of record:** the first *complete* run of the command above. Complete = the tool printed its final `GO` or `NO-GO` line and wrote its witness folder. Every complete run is published, whatever it says.
- **Harness fault** (not a FAIL; the witness is still kept and labelled `harness fault`): the run stopped on the Mac ↔ Basys 3 USB link, i.e. a `pemu.fpga.LinkError` (`sw/pemu/fpga.py:101`; messages such as "timeout: expected N bytes from the FPGA", "unexpected reply … to 'I'", "no USB serial port found"); or a Python traceback before the verdict line; or the tool refused to start (argument error, peer serial port missing, bitstream load failed). Where a tool catches `RuntimeError` (spi_rp2040, can_peer), a `LinkError` shows as "NO-GO: <message>"; the message decides, not the word NO-GO.
- **FAIL:** every other NO-GO, including `devbus.BusError` ("no answer from the engine"), SWD/JTAG protocol errors, a peer printout that never came, and a wiring mistake found afterwards.
- **Reruns:** allowed after a harness fault, or after a FAIL whose cause is found and fixed. Each rerun carries `--note "rerun N: <reason>"` and gets its own witness folder; the earlier folder stays published next to it. If the result of record is a FAIL and a rerun is GO, the write-up says both ("FAIL, then GO on rerun N after <cause>").
- **Changes:** a different command, GO rule, bitstream or peer image after the first run is a new row with a new declaration, not a rerun.
- **Bitstream:** the lock bitstream, SHA-256 `350824c426b26107e8bfeba8608a2a78b23e7fb39195bd9e5123b09ba91dff4f` (as in the 11 Dec runs), given with `--bit` so `run.json` records it; except where a row says otherwise.
- The tool's own code is the rule. Nothing in the tool is changed between this declaration and the run (branch and commit named above); `git rev-parse HEAD` goes into `--note`.
