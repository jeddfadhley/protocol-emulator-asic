# Declaration: SPI, Chronium as device (written before the run, 12 Dec 2026)

Row: a real RP2040 PL022 SPI controller → Chronium as SPI device. Tool: `pemu.spi_rp2040 device` (`sw/pemu/spi_rp2040.py`, branch `main` @ `656ae5fc`). Chronium program `spi_device.pasm`, unchanged; received bytes into the packet RAM by DMA.

- **Peer:** Raspberry Pi Pico (RP2040), USB to the Mac.
- **Peer firmware, pinned:** `raspberrypi/pico-examples` `spi/spi_master_slave/spi_master`, tag `sdk-2.3.1` = `0d62f75bafc2c8120d3276c3343d1a9195e909e9`, unmodified (sends 0x00..0xFF at 1 MHz, CSn per byte, every 10 s, and prints what it read on MISO). BSD-3-Clause. Built exactly as the controller row: `PICO_BOARD=pico`, `PICO_STDIO_USB=1` (declared there).
- **Image:** `pico-examples-spi_master.uf2`, SHA-256 `55f95ba47a35504c024c42d656aee3706b0108a58df5acacceaafe208d67458b` (ELF `0dd26a21…a7020f`).
- **Wiring:** GP18 SCK → JC2 (pin 10), GP19 MOSI → JC1 (pin 9), GP17 CSn → JC3 (pin 11), GP16 MISO ← JA1 (pin 0), GND ↔ GND.

## Command

```
cd sw
python3 -m pemu.spi_rp2040 device --pages 3 --bit <lock .bit> \
    --peer-port /dev/cu.usbmodem<Pico> --peer-fw-image <path>/pico-examples-spi_master.uf2 --note "HEAD <sha>"
```

About 45 s: the tool first waits for one printed page (`:123`), then arms Chronium before each of the next 3.

## GO rule (as the code implements it)

`spi_rp2040.py:171-172` with `want = pages` (3): three pages recorded, each with `mosi_errors == 0` and `miso_errors == 0`:

- MOSI: the bytes Chronium's DMA stored equal 0x00..0xFF (`MASTER_SENDS`, `:48`; compared at `:137`). Fewer than 256 bytes counts as errors (`errors()`, `:72-73`).
- MISO: what the Pico printed after "read page N from the MISO line" equals `[r0, r1]` then the idle byte 254 times (`device_expected`, `:101-102`; seeded per page, `:127-129`). Only two FIFO bytes: the reason is in the module text (`:21-27`).
- 1 MHz only (the stock firmware's rate).

## Table cell

See the SPI controller declaration: both GO → row **SPI** `Real device`, roles "Controller, device". May not say: "an off-the-shelf SPI chip", any rate other than 1 MHz in this role.

## Record rules (the same for every 14 Dec row)

- **Result of record:** the first *complete* run of the command above. Complete = the tool printed its final `GO` or `NO-GO` line and wrote its witness folder. Every complete run is published, whatever it says.
- **Harness fault** (not a FAIL; the witness is still kept and labelled `harness fault`): the run stopped on the Mac ↔ Basys 3 USB link, i.e. a `pemu.fpga.LinkError` (`sw/pemu/fpga.py:101`; messages such as "timeout: expected N bytes from the FPGA", "unexpected reply … to 'I'", "no USB serial port found"); or a Python traceback before the verdict line; or the tool refused to start (argument error, peer serial port missing, bitstream load failed). Where a tool catches `RuntimeError` (spi_rp2040, can_peer), a `LinkError` shows as "NO-GO: <message>"; the message decides, not the word NO-GO.
- **FAIL:** every other NO-GO, including `devbus.BusError` ("no answer from the engine"), SWD/JTAG protocol errors, a peer printout that never came, and a wiring mistake found afterwards.
- **Reruns:** allowed after a harness fault, or after a FAIL whose cause is found and fixed. Each rerun carries `--note "rerun N: <reason>"` and gets its own witness folder; the earlier folder stays published next to it. If the result of record is a FAIL and a rerun is GO, the write-up says both ("FAIL, then GO on rerun N after <cause>").
- **Changes:** a different command, GO rule, bitstream or peer image after the first run is a new row with a new declaration, not a rerun.
- **Bitstream:** the lock bitstream, SHA-256 `350824c426b26107e8bfeba8608a2a78b23e7fb39195bd9e5123b09ba91dff4f` (as in the 11 Dec runs), given with `--bit` so `run.json` records it; except where a row says otherwise.
- The tool's own code is the rule. Nothing in the tool is changed between this declaration and the run (branch and commit named above); `git rev-parse HEAD` goes into `--note`.
