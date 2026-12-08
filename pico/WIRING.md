# XIAO RP2040 or Raspberry Pi Pico to Basys 3

For the permanent XIAO SPI and UART bench, use the [breadboard layout](BREADBOARD.md). Its single ground connection to JB5 also serves SPI.

Load **pemu_basys3_pico.bit**. This build routes host SPI to the physical Pmod JC pins below. Use the column for your host board. [FPGA constraints](host.xdc) · [Seeed XIAO RP2040 pin map](https://wiki.seeedstudio.com/XIAO-RP2040/#pin-map) · [Raspberry Pi Pico pinout](https://datasheets.raspberrypi.com/pico/Pico-R3-A4-Pinout.pdf)

| XIAO pin (GPIO) | Pico GPIO (physical pin) | Basys 3 Pmod | Chip signal |
|---|---|---|---|
| D7 (GPIO1) | GP17 (22) | JC7 | HOST_CS_N · `ui_in[4]` |
| D8 (GPIO2) | GP18 (24) | JC8 | HOST_SCK · `ui_in[5]` |
| D10 (GPIO3) | GP19 (25) | JC9 | HOST_MOSI · `ui_in[6]` |
| D9 (GPIO4) | GP16 (21) | JC10 | HOST_MISO · `uo_out[7]` |
| GND | GND (23) | JC5 or JC11 | Common ground |

Wire with both boards off. The XIAO usually ships with loose headers. Solder the supplied headers or use hook clips on the pads. For exposed male headers, use **male-to-female jumpers** with the female end on the XIAO and the male end in the Basys 3 Pmod socket. With the headers seated in a breadboard, use male-to-male jumpers from the connected breadboard rows to the Pmod.

Power each board by USB and leave the XIAO **3V3** pin open. **Never connect the XIAO 5V pin to the Basys 3.** Programming the XIAO requires a **USB-C data cable**. A charge-only cable or USB-C-to-jumper power lead cannot transfer firmware. The Pico uses micro-USB. On the Basys 3, select USB power and use the PROG/UART port.

| Engine signals | Basys 3 pins, in signal order |
|---|---|
| GPIO0–7, bidirectional (`uio` bits 0–7) | JA1–4, JA7–10 |
| OUT8–14 (`uo_out` bits 0–6) | JB1–4, JB7–9 |
| IN8 (`ui_in[0]`), differential | JXADC1 (+) and JXADC7 (−) |
| IN9, IN10, IN11, IN15 (`ui_in` bits 1, 2, 3, 7) | JC1–4 |
| Copies of GPIO0 and GPIO1 | JXADC2 and JXADC8 |

The lab probes use **JB1** for the frame marker, **JB2** for the second signal, **JB3** for data and **JB5** for ground. All four stay available with the host cable attached. [Lab probe map](../lab/README.md) · [Board constraints](../fpga/basys3/basys3.xdc) · [TT pinout](../info.yaml) · [Digilent pad assignments](https://github.com/Digilent/digilent-xdc/blob/master/Basys-3-Master.xdc)
