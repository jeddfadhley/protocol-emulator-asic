# swap3 wiring card: Basys 3 → XIAO RP2040

Power everything off while wiring. Plug the XIAO into the Mac by USB. Its 3V3 pin feeds the two pull-ups.

| # | Signal | Chronium pin | Basys 3 Pmod | XIAO pad | RP2040 |
|---|---|---|---|---|---|
| 1 | SPI MOSI | 8 | JB1 | D6 | GP0 |
| 2 | SPI SCK | 9 | JB2 | D7 | GP1 |
| 3 | UART TX | 12 | JB7 | D8 | GP2 |
| 4 | WS2812 data | 13 | JB8 | D10 | GP3 |
| 5 | I2C SDA | 4 | JA7 | D4 | GP6 (I2C1 SDA) |
| 6 | I2C SCL | 5 | JA8 | D5 | GP7 (I2C1 SCL) |
| 7 | Ground | | JB5 (or JB11) | GND | |
| 8 | Reset strap (pin 15 high) | 15 | JC4 → JC6 (3.3 V) | | |

Pull-ups: one **4.7 kΩ** resistor from XIAO D4 (SDA) to XIAO 3V3, and one from XIAO D5 (SCL) to XIAO 3V3.

Do not rely on the RP2040's internal pull-ups. They are about 50-80 kΩ. With about 30-50 pF of jumpers and pins, the rise time (0.85·R·C) would be 1.3-3.4 µs. Fast mode allows 300 ns, and SCL is high for only about 1.5 µs at this rate, so SDA would be read before it had risen. With 4.7 kΩ the rise is about 120-200 ns.

Optional second judge: CP2102 RXD → JB7 (the same line as row 3), CP2102 GND → JB11. Leave CP2102 TXD unconnected.

Pmod numbering: pins 1-4 are the top row, 5 is GND and 6 is 3.3 V. Pins 7-10 are the bottom row, 11 is GND and 12 is 3.3 V.

The tool checks the wiring when it arms the checker. Before the start, every line must be at its idle level: UART 1, SCK 0, MOSI 0, WS2812 0, SDA 1, SCL 1. If not, the run does not start.

Firmware: hold BOOT, tap RESET, and copy `swap3_checker.uf2` to the RPI-RP2 drive. Build it with pico-sdk 2.x:

```
cmake -S pico/swap3_checker -B build -DPICO_SDK_PATH=<pico-sdk> -DPICO_BOARD=seeed_xiao_rp2040
make -C build swap3_checker
```
