# Pico ↔ Basys 3

Use **pemu_basys3_pico.bit** for this cable. The stock image connects the chip’s four SPI signals to the internal USB-UART bridge. The Pico build connects them to JC7–JC10. Use the physical Pmod numbers printed on the board. [Board wrapper](../fpga/basys3/pemu_basys3.v) · [Host selection](../fpga/rtl/pemu_fpga_top.v) · [Pico constraints](host.xdc)

| Pico GPIO (physical pin) | Basys 3 Pmod | FPGA pad | Chip signal | Direction |
|---|---|---|---|---|
| GP17 (22) | JC7 | L17 | `ui_in[4]` HOST_CS_N | Pico → FPGA |
| GP18 (24) | JC8 | M19 | `ui_in[5]` HOST_SCK | Pico → FPGA |
| GP19 (25) | JC9 | P17 | `ui_in[6]` HOST_MOSI | Pico → FPGA |
| GP16 (21) | JC10 | R18 | `uo_out[7]` HOST_MISO | FPGA → Pico |
| GND (23) | JC11 or JC5 | GND | Common ground | Connect |
| 3V3(OUT) (36) | JC6 and JC12 are 3.3 V | — | Board supplies | Leave open |

Wire with power off. Both boards use 3.3 V logic. Power the Pico from its own micro-USB and the Basys from its PROG/UART micro-USB with the power selector on USB and the board switched on. Keep the two supply rails separate. Connect only the four signals and ground. [Pico pinout](https://datasheets.raspberrypi.com/pico/Pico-R3-A4-Pinout.pdf) · [Basys 3 manual](https://digilent.com/reference/_media/basys3%3Abasys3_rm.pdf)

| Engine signals | Basys 3 pins, in signal order |
|---|---|
| GPIO0–7, bidirectional (`uio` bits 0–7) | JA1–4, JA7–10 |
| OUT8–14 (`uo_out` bits 0–6) | JB1–4, JB7–9 |
| IN8 (`ui_in[0]`), differential | JXADC1 (+) and JXADC7 (−) |
| IN9, IN10, IN11, IN15 (`ui_in` bits 1, 2, 3, 7) | JC1–4 |
| Copies of GPIO0 and GPIO1 | JXADC2 and JXADC8 |

The lab probes use **JB1** for the frame marker, **JB2** for the second signal, **JB3** for data and **JB5** for ground. All four stay available with the Pico cable attached. [Lab probe map](../lab/README.md) · [Board constraints](../fpga/basys3/basys3.xdc) · [TT pinout](../info.yaml) · [Digilent pad assignments](https://github.com/Digilent/digilent-xdc/blob/master/Basys-3-Master.xdc)
