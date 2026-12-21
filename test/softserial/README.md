# Arduino SoftwareSerial: where its edges fall

Evidence for the "Compared with a software UART" paragraph in [docs/timing-table.md](../../docs/timing-table.md).
Arduino's own SoftwareSerial library, unmodified, sends all 256 bytes. The simulator records the cycle of every edge on the TX pin.

## How it was produced

GitHub Actions, Ubuntu 26.04, 20 Dec 2026. The scripts ran from `tools/softserial/` in a private build repository; they are copied here unchanged.

1. `arduino-cli core install arduino:avr` gives AVR core 1.8.8 and avr-gcc 7.3.0.
   The log checks the library source: `SoftwareSerial.cpp` sha256 `f49b152375ede361c7475ac9a83d9fa23bef7f3c9c58c46ca036b1aa85cd65b0`.
2. `arduino-cli compile` builds `sketch/` with `-DBAUD=<rate>`, for an Uno (16 MHz) or a Pro Mini (8 MHz).
3. `edges` (or `edges8`) runs the ELF in simavr 1.6 and prints `cycle level` for every change of the TX pin.
4. `report.py` cuts the trace into 256 frames, counts the different edge places and checks every byte with a mid-bit reader.
5. `margin.py` repeats that check with the reader's clock off by -10% to +10%.

## Files

| File | What it is |
|---|---|
| `sketch/sketch.ino` | Sends bytes 0 to 255 with `SoftwareSerial.write`, 3 ms apart. TX is pin 11. |
| `edges.c`, `edges8.c` | simavr harness at 16 MHz and 8 MHz. |
| `report.py` | Edge places per bit slot, all-byte count, mid-bit check. Writes the JSON files. |
| `margin.py` | Mid-bit check with a receiver clock that is fast or slow. |
| `edges-<baud>.json` | 16 MHz Uno: for each byte, its edge times in CPU cycles after the start edge. |
| `edges-<baud>-8.json` | The same on an 8 MHz Pro Mini. |
| `run-16mhz.log` | Measurement step of the Uno run: versions, hash, report output, the disassembly of `write`. |
| `run-8mhz.log` | The Uno run again with `margin.py`, then the Pro Mini at 38,400, 57,600 and 115,200 baud. |

The logs are the measurement step only. Setup steps are cut, and runner paths are shortened.

## Results

| Board, rate | Edge places, all 256 bytes | Bytes misread, exact receiver | Receiver clock error with no misread byte |
|---|---|---|---|
| Uno 16 MHz, 9,600 | 38 | 0 | -5.1% to +5.8% |
| Uno 16 MHz, 57,600 | 38 | 0 | -4.1% to +6.2% |
| Uno 16 MHz, 115,200 | 38 | 0 | -3.7% to +5.7% |
| Pro Mini 8 MHz, 38,400 | 38 | 0 | -3.0% to +7.1% |
| Pro Mini 8 MHz, 57,600 | 38 | 0 | -3.7% to +5.7% |
| Pro Mini 8 MHz, 115,200 | 38 | 0 | -0.2% to +7.9% |

Each 1 bit before an edge moves that edge 3 cycles earlier, so a 0 takes 3 cycles longer than a 1.
At 115,200 baud on the 8 MHz board, a receiver 1% fast misreads 8 bytes, all with 7 or 8 zero bits.

Chronium's numbers come from [docs/site/uart-all-bytes.json](../../docs/site/uart-all-bytes.json), made by [docs/site/all_bytes.py](../../docs/site/all_bytes.py).
On the chip's reference model, `uart_tx` puts every byte's edges on 10 ticks, 8 apart, and the reader gets all 256 right.
