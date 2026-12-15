# Declaration: SPI, Chronium as controller (written before the run, 12 Dec 2026)

Row: SPI controller → a real RP2040 PL022 in peripheral mode. Tool: `pemu.spi_rp2040 controller` (`sw/pemu/spi_rp2040.py`, branch `main` @ `656ae5fc`; file last changed in `8f5bda4f`). Chronium program `spi_master.pasm` (mode 0), unchanged.

- **Peer:** Raspberry Pi Pico (RP2040), USB to the Mac (its printout is read on that port).
- **Peer firmware, pinned:** `raspberrypi/pico-examples` `spi/spi_master_slave/spi_slave`, tag `sdk-2.3.1` = `0d62f75bafc2c8120d3276c3343d1a9195e909e9`, unmodified, built with pico-sdk tag `2.3.1` = `079c6f39`, Arm GNU Toolchain 16.2.Rel1. BSD-3-Clause (Raspberry Pi Ltd).
- **Build configuration (no code change):** `PICO_BOARD=pico` (SPI0: GP16 RX, GP17 CSn, GP18 SCK, GP19 TX; 1 MHz init, slave mode) and **`PICO_STDIO_USB=1`**, the SDK's documented global option (`pico_stdio/CMakeLists.txt:3-4`). The example's own CMakeLists leaves stdio on UART0 only; the tool reads the printout on the Pico's USB port, so USB stdio is switched on at build time. This option is not in docs/board-txrx.md's configuration column; it is declared here.
- **Image:** `pico-examples-spi_slave.uf2`, SHA-256 `7e4d2c7dcddf6b2ff33a063355741e13f31c41ab0f82aed2b632a069ecb4d643` (ELF `d834b746…f5ff8`).
- **Wiring:** JA1 SCK → GP18, JA2 MOSI → GP16, JA3 MISO ← GP19, JA4 CS → GP17, GND ↔ GND.

## Command

```
cd sw
python3 -m pemu.spi_rp2040 controller --rates 250,1000,3125 --pages 3 --bit <lock .bit> \
    --peer-port /dev/cu.usbmodem<Pico> --peer-fw-image <path>/pico-examples-spi_slave.uf2 --note "HEAD <sha>"
```

(250, 1000, 3125 kHz and 3 pages are also the tool's defaults, `:45`, `:201`.) Give `--peer-port` explicitly: with a debugprobe also plugged in, the default "first /dev/cu.usbmodem*" may pick the wrong device.

## GO rule (as the code implements it)

`spi_rp2040.py:171-172`: `go = len(res) == pages × len(rates)` (9 pages) **and** every page has `mosi_errors == 0` and `miso_errors == 0`.

- MOSI: the 256 bytes the Pico printed after "read page N from the MOSI line" equal the 256 seeded bytes Chronium sent, one per CS pulse (`:86-92`, page parser `:52-69`).
- MISO: the bytes Chronium read equal the Pico's fixed reply `~i` = FF, FE, …, 00 (`SLAVE_REPLY`, `:47`; the example's `out_buf[i] = ~i`, spi_slave.c:73-76).
- No printout within 15 s (`--page-timeout`, `:57-59`) raises `RuntimeError`, caught at `:166-170` as NO-GO: a FAIL, unless the message is a `LinkError` (record rules).
- SCK is set by the program's divider, not measured (`:181-182`; PL022 slave limit clk_peri/12).

## Table cell

GO together with the SPI device row → `docs/writeup.md` nine-protocols table, row **SPI**, Evidence `Simulation` → `Real device`, Speed = the rates run (250 kHz–3.125 MHz, set not measured), What happened: "An RP2040's hardware SPI (Raspberry Pi pico-examples, unmodified) exchanged N bytes with Chronium, 0 errors". GO here and NO-GO on the device row → `Real device` for the controller role only; the Roles cell says so. May not say: "an off-the-shelf SPI chip", any rate not run.

## Record rules (the same for every 14 Dec row)

- **Result of record:** the first *complete* run of the command above. Complete = the tool printed its final `GO` or `NO-GO` line and wrote its witness folder. Every complete run is published, whatever it says.
- **Harness fault** (not a FAIL; the witness is still kept and labelled `harness fault`): the run stopped on the Mac ↔ Basys 3 USB link, i.e. a `pemu.fpga.LinkError` (`sw/pemu/fpga.py:101`; messages such as "timeout: expected N bytes from the FPGA", "unexpected reply … to 'I'", "no USB serial port found"); or a Python traceback before the verdict line; or the tool refused to start (argument error, peer serial port missing, bitstream load failed). Where a tool catches `RuntimeError` (spi_rp2040, can_peer), a `LinkError` shows as "NO-GO: <message>"; the message decides, not the word NO-GO.
- **FAIL:** every other NO-GO, including `devbus.BusError` ("no answer from the engine"), SWD/JTAG protocol errors, a peer printout that never came, and a wiring mistake found afterwards.
- **Reruns:** allowed after a harness fault, or after a FAIL whose cause is found and fixed. Each rerun carries `--note "rerun N: <reason>"` and gets its own witness folder; the earlier folder stays published next to it. If the result of record is a FAIL and a rerun is GO, the write-up says both ("FAIL, then GO on rerun N after <cause>").
- **Changes:** a different command, GO rule, bitstream or peer image after the first run is a new row with a new declaration, not a rerun.
- **Bitstream:** the lock bitstream, SHA-256 `350824c426b26107e8bfeba8608a2a78b23e7fb39195bd9e5123b09ba91dff4f` (as in the 11 Dec runs), given with `--bit` so `run.json` records it; except where a row says otherwise.
- The tool's own code is the rule. Nothing in the tool is changed between this declaration and the run (branch and commit named above); `git rev-parse HEAD` goes into `--note`.
