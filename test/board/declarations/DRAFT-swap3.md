# DRAFT declaration: three protocols at once, one engine swapped live (swap3)

**DRAFT, not a pre-registration.** For review by the owner. Once reviewed, it gets a date, the tool's commit and the image hashes, and is committed before the run.

## Claim under test

Engine 0 sends UART and engine 1 sends SPI, both from DMA rings, with the host idle. Engine 2 is swapped from WS2812 to I2C and back 20 times while they run. Engines 0 and 1 do not move by one clock (20 ns).

## Row

- **Chip:** Chronium on the Basys 3, lock bitstream (SHA-256 given with `--bit`), 50 MHz.
- **Programs**, shipped and unchanged:
  - engine 0: `uart_tx.pasm`, CLKDIV 53 (115,741 Bd);
  - engine 1: `spi_master.pasm`, CLKDIV 12 (961.5 kHz SCK, 16-bit words, autopush off, CS held low);
  - engine 2: `ws2812.pasm` at CLKDIV 5, swapped live to `i2c_master.pasm` at CLKDIV 14 (about 330 kHz).
- **RAM:** written once before the start (`swap3.ram_image`).
  - Channels 0 and 1 run short-form rings over words 0-127, forever. Word k's low byte is k, so the UART sends a 0..127 counter.
  - Channel 2 sends WS2812 data from word 128 over the whole RAM, forever. In I2C phases it sends the 13 I2C words at word 1000.
- **Swap** (`swap3.swap_writes`). It writes only engine 2's registers:
  1. channel 2 stopped (BANK 1, DMA COUNT 0, BANK 0);
  2. the host waits for engine 2's TX FIFO to empty with the engine stalled, so the WS2812 line is low after a whole byte;
  3. CTRL2 = 0; FLUSH2; PIN_CLR of pin 13;
  4. IMEM_SEL = 4, then the program;
  5. BANK 1, configuration 0x40-0x4A, channel 2, BANK 0;
  6. RESTART2, then CTRL2 = 1.

  It never writes CTRL, PIN_OUT, PIN_OE or RAM_DATA (`sw/tests/test_swap3.py` checks this).
- **I2C phase:** a 4-byte write at register 0x10, then a read-back with a repeated START. The host reads the 13 result words through BANK 1 (reads only). It swaps back once all 13 are in and the bus is free.
- **Run:** 20 swaps. Each WS2812 phase lasts 5 s, so the run is about 60 s. It starts and ends on WS2812: 11 WS2812 phases and 10 I2C phases.
- **Checker:** XIAO RP2040 running `pico/swap3_checker` (`swap3_checker.uf2`, SHA-256 given with `--uf2`) at 200 MHz.
  - PIO edge stamps have a 10 ns sampling step and are good to 5 ns.
  - The I2C target is the RP2040's hardware I2C1 at address 0x50.
  - The host arms the checker after setup and before the start. The arm fails unless every line is at its idle level.
- **Second judge (optional):** a CP2102 on the UART line, read by the Mac at 115,200 Bd (0.47 % from 115,741, inside 8N1 tolerance).
- **Wiring:** `pico/swap3_checker/WIRING.md`. It uses 8 jumpers and two 4.7 kΩ pull-ups to 3.3 V on SDA and SCL.

## Commands

The real run:
```
cd sw
python3 -m pemu.swap3 --port /dev/cu.usbserial-<Basys 3 B> --checker /dev/cu.usbmodem<XIAO> \
    [--tee /dev/cu.usbserial-<CP2102>] --bit <lock .bit> --uf2 <swap3_checker.uf2> \
    --out ../test/board/<date>-swap3
```

Then the off-record controls, each of which must be NO-GO:
```
python3 -m pemu.swap3 ...same... --control imem7   --out ../test/board/<date>-swap3-control-imem7
python3 -m pemu.swap3 ...same... --control freeze1 --out ../test/board/<date>-swap3-control-freeze1
```
- `imem7` loads each swapped program with IMEM_SEL = 7, so engines 0 and 1 get it too.
- `freeze1` adds one write per swap: engine 0's own first instruction word, unchanged, written back into its memory. That stops engine 0 for exactly one clock (isa.md 2.1). This control shows the checker sees a single 20 ns move.

## GO rule (as the code implements it: `swap3.go_rule`)

All of these must hold:
1. The checker kept up: no DMA ring overrun.
2. UART: at least one frame; the first byte is 0; 0 sequence gaps (each byte is the previous + 1 mod 128); 0 framing errors.
3. UART: every start-to-start interval is within 2 cycles (10 ns, one PIO sample) of the run's mean interval.
   - The mean removes the two crystals' ppm difference.
   - A one-clock move is 20 ns.
4. SCK: every rise-to-rise period is within 10 ns of the run's mean, as in check 3.
5. SPI: every 16-bit word, sampled at SCK rises, equals ring word n mod 128.
6. WS2812:
   - 11 phases (a phase ends at a low over 50 µs);
   - every high is in a WS2812B V5 window (T0H 220-380 ns, T1H 580-1000 ns);
   - every low inside a phase is in 580-1000 ns;
   - every byte equals the RAM's high byte from word 128 on;
   - every phase ends on a whole byte.
7. I2C, target side: 40 written bytes correct (4 per phase) and none wrong.
8. I2C, chip side: 10 phases, each with 13 result words exactly as `swap3.i2c_expect` (every ACK, the read-back data, and the master's final NAK).
9. At the end, the sticky bits (TIMED_OUT, RX_OVERFLOW, TX_OVERFLOW) are clear on all three engines, and FLAGS bit 1 (I2C bus error) is clear.
10. If the tee was wired: the CP2102 got as many bytes as the checker, with 0 gaps. The SHA-256 of its stream is recorded and compared with the expected counter's.

## Simulation evidence (before the run)

- **Model** (`python3 -m pemu.swap3_sim --swaps 20`): 389,737 clocks. Pins 8, 9, 10 and 12 equal the no-swap run every clock, and the GO rule holds.
  - IMEM_SEL = 7 differs from clock 46,531 and fails.
  - freeze1 differs, fails, and is caught by the UART interval rule alone.
- **RTL** (`test/test_swap3_rtl.py`): the same run is replayed on the RTL core.
  - The RTL equals the model every clock (pins, OE, read data).
  - The RTL's pins 8, 9, 10 and 12 equal the no-swap run.
  - Both controls differ at the same clock as on the model.
- **Checker logic** (`sw/tests/test_swap3_checker.py`):
  - The PIO programs run in `pemu.piosim` on the model's waveforms, resampled at 200 MHz with 37 ppm error.
  - The checker's own C judging code (`checker_core.h`, built for the host) says GO on the real run and NO-GO on both controls.

## Limits (stated with the result)

- "Does not move" is measured to the checker's 10 ns step. A move under 10 ns would pass, but the chip has no move under one clock (20 ns). It is proved in general only in simulation (model and RTL, this run's exact inputs).
- WS2812 is checked on the wire only. No LEDs are driven, and the stream has no reset gap inside a phase.
- I2C runs at about 330 kHz on a bench bus: jumpers and 4.7 kΩ pull-ups.
- The checker watches MOSI and SCK, not CS. CS is held low and is checked in simulation only.
- The swap waits for engine 2 to finish its last WS2812 byte before CTRL2 = 0. That is the plan's sequence with the DMA stop moved first.

## Table cell

GO → the write-up's flexibility section may say: "Three protocols at once on one chip. One engine was reloaded 20 times while the other two ran, and their timing did not change by one clock (20 ns) on the wire." It may not say "zero jitter" or "proved on the board". NO-GO → nothing is claimed, and the result is published as a FAIL.

## Record rules

The 14 Dec rules apply ([2026-12-14-can-tx.md](2026-12-14-can-tx.md#record-rules-the-same-for-every-14-dec-row)), with one addition. A checker that refuses to arm (lines not idle) is a harness fault: wiring, before the start.
