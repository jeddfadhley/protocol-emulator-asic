# Chronium and real devices (Basys 3)

Three bench tests with real parts. Each runs as one command from `sw/` on the Mac, over the Basys 3's USB serial link, with the normal Chronium bitstream. The XIAO UART test has run on the board (witness folders `test/board/2026-12-09-xiao-uart-hw-*`); the BME280 and W25Q tests have not. On 10 Dec three other real devices answered Chronium on the board, with host tools from unmerged branches: an SGTL5000 audio codec over I²C and I²S, a XIAO RP2040 I²C target with clock holding, and lwIP on the XIAO over 10 Mb/s Ethernet frames ([test/board/2026-12-10-lab](../test/board/2026-12-10-lab/README.md)). Each command has run end to end on the Python model with a model of the device on the pins (`sw/tests/test_real_devices.py`, models in `sw/pemu/devmodels.py`).

| Device | Command (from `sw/`) | Firmware | Takes |
|---|---|---|---|
| BME280 (I2C) | `python3 -m pemu.bme280` | `i2c_master.pasm` | 70 s (60 readings, 1 a second) |
| W25Q flash (SPI) | `python3 -m pemu.w25q` | `spi_master.pasm` | under 1 min plus one VCC pull (it asks) |
| XIAO RP2040 as UART receiver | `python3 -m pemu.xiao_uart` | `uart_tx.pasm`; XIAO: `sw/xiao/uart_rx.py` | about 3-5 min (3 x 1 MiB) |
| XIAO RP2040 hardware UARTs, both ways | `python3 -m pemu.xiao_uart --hw` | `uart_tx.pasm`, `uart_rx.pasm`; XIAO: `sw/xiao/uart_hw.py` | not yet timed (6 x 1 MiB) |

Every command takes `--port` (the Basys 3; default auto-detect), `--bit FILE` (the loaded bitstream, hashed into the record), `--out DIR` and `--help`. Exit status 0 means GO, 1 means NO-GO.

## Wiring

Pmod pins: 1-4 top row, 5 GND, 6 3.3 V; 7-10 bottom row, 11 GND, 12 3.3 V. Every JA pin has 200 ohm in series on the Basys 3 and the FPGA's weak pull-up. Power all parts from 3.3 V only. Connect parts with the board powered off, or at least with the command not running.

| Pmod pin | Chronium pin | BME280 breakout | W25Q module | XIAO RP2040 |
|---|---|---|---|---|
| JA1 | 0 (SCK) | | CLK | |
| JA2 | 1 (MOSI) | | DI (IO0) | |
| JA3 | 2 (MISO) | | DO (IO1) | |
| JA4 | 3 (CS, host-driven) | | /CS | |
| JA5 | GND | | GND | |
| JA6 | 3.3 V | | VCC, and /WP, /HOLD if brought out | |
| JA7 | 4 (SDA, open drain) | SDA (SDI) | | |
| JA8 | 5 (SCL, open drain) | SCL (SCK) | | |
| JA10 | 7 (UART TX) | | | D10 (GP3), already wired for the captures |
| JA11 | GND | GND | | GND (any Pmod GND) |
| JA12 | 3.3 V | VIN / VCC | | never connect the XIAO's 3V3 or 5V |

BME280: SDO to GND gives address 0x76 (to VCC 0x77); CSB must stay high (most breakouts pull it up), or the part goes into SPI mode. Use a breakout with its own pull-ups (usually 10 kohm); for `--khz 400` add 2.2 kohm from SDA and SCL to 3.3 V. All three parts can stay wired at the same time.

## What each command does, and GO

**`pemu.bme280`**: scans 0x08-0x77 and prints the addresses that ACK; reads the chip ID at 0xD0 (0x60 = BME280, 0x58 = BMP280: counterfeit "BME280" boards are often BMP280, and the script names it); soft reset; reads the calibration (0x88-0xA1, 0xE1-0xE7); writes 0xF2 = 0x01 then 0xF4 = 0x27 (x1 oversampling, normal mode); reads 0xF7-0xFE once a second and compensates with the BME280 datasheet's integer code (section 4.2.3). Breathe on the sensor during the run. GO = ID read and every reading in 15-30 C, 950-1050 hPa, 20-80 %RH. The record also says whether humidity rose by 3 %RH or more (`breath_seen`). The compensation code reproduces the BMP280 datasheet's worked example (section 3.12: 25.08 C, 100,653 Pa; `test_bme280_compensation_matches_the_datasheet_example`).

**`pemu.w25q`**: 0xAB (release from power-down), 0x9F JEDEC ID (EF 40 16/17/18 = W25Q32/64/128; another maker is reported by its ID), 0x4B unique ID, status register 1; reads the page at `--addr` (default 0) as found; **erases its 4 KB sector**; programs 256 seeded random bytes (seed printed; `--seed N` repeats a pattern), waiting on BUSY after each; reads the page back at 1 MHz and 6.25 MHz SCK; then asks the owner to pull the flash's VCC wire for 2 s, and reads again at both rates. GO = JEDEC ID read, the erase seen, and the page exact at both rates after the power cycle. A page program takes well under a millisecond, so on the board BUSY may be seen for 0 polls (each poll is a USB round trip); the sector erase should show it.

**`pemu.xiao_uart`**: the XIAO runs `sw/xiao/uart_rx.py` through `mpremote` (install with `pip install mpremote`; MicroPython 1.22 or later for `rp2.DMA`). Its receiver is the PIO program of MicroPython's `examples/rp2/pio_uart_rx.py`, unchanged except for a joined RX FIFO, with DMA into a 16 KB buffer. Chronium sends 1 MiB of seeded random bytes at 115,741, 231,481 and 1,562,500 baud (the exact dividers from 50 MHz for 115200, 230400 and 1562500), 16 KB at a time: the XIAO says it is armed, the Mac sends, the XIAO returns the bytes over USB. GO = at every rate 0 byte errors, 0 framing errors, 0 RX FIFO stalls, SHA-256 equal on the Mac and on the XIAO. The serial link carries 2 bytes per UART byte (one RAM word each), so the average is limited to about 45-50 kB/s; at 1.5625 MBd the line has idle gaps between 512-byte bursts. That is legal UART; state the throughput with the result. On the model the receiver program decodes Chronium's waveform at all three rates and with the XIAO's clock 2 % fast or slow, and reports errors when its rate is 25 % off.

## Hardware UARTs, both ways (`pemu.xiao_uart --hw`)

The XIAO's own UART peripherals (ARM PL011) instead of a PIO program. `sw/xiao/uart_hw.py` runs in MicroPython's raw REPL over the XIAO's USB port; the Mac talks to it with pyserial (not mpremote), because the reverse direction writes commands to the script's stdin.

| Direction | Chronium | Basys 3 | XIAO | RP2040 function |
|---|---|---|---|---|
| forward | pin 12 (uo_out[4]), `uart_tx.pasm` | JB7 | D3 = GP29 | UART0 RX (F2) |
| reverse | pin 9 (ui_in[1], no pull-up), `uart_rx.pasm` | JC1 | D9 = GP4 | UART1 TX (F2) |

Sources: Seeed's XIAO RP2040 pin map (D3 = GPIO29, D9 = GPIO4); RP2040 datasheet 1.4.3 GPIO function table and pico-sdk `hardware/regs/io_bank0.h` (GPIO29 FUNCSEL 2 = UART0_RX, GPIO4 FUNCSEL 2 = UART1_TX). JC1 is Chronium input pin 9 (`ui_in[1]`, docs/fpga.md pin map); the 9 Dec continuity check saw PIN_IN bit 9 follow GP4 40 times out of 40, and those runs used `--rx-pin 9`, now the default (an earlier note here said pin 8); `--rx-pin N` sets another input pin. MicroPython always routes a TX and an RX pin, so the unused one goes to a pin with nothing on it (UART0 TX on GP28 = D2, UART1 RX on GP5, not on a header) and is then handed back to SIO as an input.

- **Rates.** 115,741, 231,481 and 1,562,500 baud, Chronium's dividers from 50 MHz. The PL011 divides clk_peri by 16 x (IBRD + FBRD/64). From 125 MHz that gives 115,740.7, 231,481.5 and exactly 1,562,500 baud (IBRD 5, FBRD 0), so both ends agree to under 0.001 %. The script reads IBRD, FBRD and clk_peri's source back and prints the rate it got.
- **Forward.** MicroPython's UART interrupt would empty the RX FIFO (32 deep) into its own buffer, so the script masks every UART interrupt and lets DMA (DREQ 21, UART0 RX) read UARTDR as 32-bit words. Each word keeps the byte's FE, PE, BE and OE bits (8-11), so framing, parity, break and overrun are counted per byte, plus the sticky overrun flag (UARTRIS bit 10). Blocks of 8 KB (32 KB of words); the Mac sends each block once the XIAO says it is armed.
- **Reverse.** For each 1,024-byte block the Mac arms an RX DMA into packet RAM words 0-1023, then hands the block to the XIAO as base64 on its stdin. The XIAO sends it back to back by DMA (DREQ 22, UART1 TX) and reports once UARTFR.BUSY clears. The Mac then reads the 1,024 words back and checks Chronium's framing flag (flag 0) and the engine's RX overflow bit (status bit 13).
- **GO** = per rate and direction: every byte equal, no framing, parity, break or overrun error on the XIAO, no framing flag, RX overflow or missing word on Chronium, and SHA-256 equal on the Mac and on the XIAO (the XIAO hashes what it received, or what it sent).
- **Model.** `sw/tests/test_real_devices.py` runs both directions on the Python model with PL011 models (`Pl011Rx`, `Pl011Tx` in `sw/pemu/devmodels.py`). A receiver 25 % off rate gives NO-GO. Run on hardware on 9 Dec 2026: [test/board/2026-12-09-xiao-uart-hw-reverse](../test/board/2026-12-09-xiao-uart-hw-reverse/README.md), verdict **FAIL** (stray bytes before one block at 1,562,500 Bd in a warm run; three cold runs clean). That folder stays published; the rerun recipe is in [board-txrx.md](board-txrx.md#uart-rx-rerun-pemuuart_debugprobe).

```
cd sw
python3 -m pemu.xiao_uart --hw                          # both directions, 3 rates x 1 MiB each
python3 -m pemu.xiao_uart --hw --direction forward          # only D3 -> JB7 wired: forward alone
```

## Evidence capture plan

Each run writes a witness folder, `test/board/<UTC date>-<device>/` (`-2`, `-3` for later runs that day; `--out DIR` to choose), in the format of the board runs (`sw/pemu/witness.py`); `python3 tools/check_witness.py DIR` re-checks it:

- `logs/log.txt`: every printed line with its UTC time.
- `witness.json`, `run.txt`, `ledger.txt`, `README.md`, `SHA256SUMS`: the commands, commit, bitstream SHA-256, board and probe, and each limit (datasheet range, bus clock limit, GO rule) next to the value measured from `run.json`.
- `run.json`: the command line, commit and whether the tree was clean, host OS and Python, the serial port's kind (not its name), Chronium's clock from the bridge, chip ID and version, the bitstream's SHA-256 (with `--bit`), the verdict, and the raw data:
  - BME280: the scan list, the calibration bytes and values, every reading (raw ADC values, data registers, compensated values, UTC time), every I2C word sent and result word read back (the device's own ACK bits);
  - W25Q: device ID, JEDEC ID, unique ID, status register, the page as found, the seed and the pattern, BUSY polls per wait, every read-back page per SCK rate, before and after the power cycle;
  - XIAO UART: per rate, the seed, bytes sent and received, byte, framing and stall counts, the SHA-256 on both sides, the time taken and average rate, and the SHA-256 of the exact script run on the XIAO.

To publish a run: commit its folder unchanged, and add per device:

| Device | Also capture | Published claim (only if GO) |
|---|---|---|
| BME280 | photo of the breakout and its marking; the local Met Office pressure for the same hour beside the reading; optional: XIAO capture of SDA/SCL (GP3 on JA7, GP1 on JA8, pulls off) decoded by sigrok `i2c`, showing the device's ACK | "Chronium read a BME280 over I2C: ID 0x60, N readings, values beside the weather station's" |
| W25Q | photo of the chip marking (it must match the JEDEC ID); optional: XIAO capture of SCK/MOSI (GP3 on JA1, GP1 on JA2) decoded by sigrok `spi` | "Chronium erased, programmed and read back a 256-byte page of a W25Q64 (JEDEC EF 40 17) at 1 and 6.25 MHz; it survived a power cycle" |
| XIAO UART | the MicroPython version (`mpremote version`, `import sys; sys.version`) | "3 x 1 MiB at 115,741 / 231,481 / 1,562,500 baud, 0 errors, received by an RP2040's PIO", with the average throughput |

A photo or capture added later goes in the same folder, followed by a new `SHA256SUMS` (`python3 -c "from pemu import witness; witness.write_sums('DIR')"` from `sw/`); the check fails on any file it does not list.

## USB bitstream variant (for the USB device test, not these three)

USB D+ is JA10 (pin 7). The FPGA's weak pull-up there fights the host's 15 kohm pull-down (docs/usb-device.md). Branch `basys3-usb-nopull` removes `PULLTYPE PULLUP` from `JA[7]` only (constraints change, `fpga/basys3/basys3.xdc`). Built by the `basys3` workflow, run [48390817435](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48390817435) at commit 8bfd642e: both jobs passed; nextpnr reports 62.83 MHz max for the 50 MHz clock; artifact `pemu_basys3`, `pemu_basys3.bit` SHA-256 `35966e26245ea1c294dfd16a0ca0a38841474067359a3fc82ed30d2c7d3240bb`. Not loaded on a board. Without the pull-up, JA10 floats when nothing drives it; that does not matter for the three tests above (the UART test drives the pin), but an unconnected JA10 is then undefined.
