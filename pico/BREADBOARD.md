# One XIAO breadboard for SPI and UART

With power off, seat the soldered headers across the centre gap. View from above,
USB-C toward row 1. Use male-male jumpers from the outer holes shown below.

```text
                  USB-C
 row    left (a-e)  ||  right (f-j)     jumper hole -> destination
  1         D0      ||  5V
  2         D1      ||  GND             j2 -> blue (-) rail -> JB5 (two jumpers)
  3         D2      ||  3V3             a3 -> JC1   UART TX
  4         D3      ||  D10             a4 -> JB1   UART RX     j4 -> JC9   MOSI
  5         D4      ||  D9                                      j5 -> JC10  MISO
  6         D5      ||  D8                                      j6 -> JC8   SCK
  7         D6      ||  D7                                      j7 -> JC7   CS_N
```

Check before power-up: USB-C at row 1, both ground jumpers on one rail segment, 5V and 3V3 open, XIAO powered only by USB-C, Basys by PROG/UART USB.

- **SPI host** — Load `pemu_basys3_pico.bit` and run `selftest.run()` on the XIAO with `pemu_host.py`. The XIAO drives CS_N, SCK and MOSI. The FPGA drives MISO. The host sets D2 and D3 to inputs.
- **X-ray on VGA** — Load stock `pemu_basys3.bit`, run `uart_echo.py` on the XIAO and run `python3 -m pemu.fpga xray-vga` from `sw/` on the PC. The echo sets D7-D10 to inputs. Stock JC7-JC10 are unused pads with no FPGA logic driver.

In both builds JB1 is an FPGA output and JC1 is an FPGA input. Only the Pico build adds the four SPI ports. [Board RTL](../fpga/basys3/pemu_basys3.v) · [Shared constraints](../fpga/basys3/basys3.xdc) · [Pico constraints](host.xdc)

UART0 function F2 maps TX to GPIO28 and RX to GPIO29. Seeed brings these out as D2 and D3 respectively. [RP2040 datasheet, GPIO bank 0 function table](https://pip-assets.raspberrypi.com/categories/814-rp2040/documents/RP-008371-DS-2-rp2040-datasheet.pdf#page=15) · [Seeed XIAO RP2040 pin map](https://wiki.seeedstudio.com/XIAO-RP2040/#pin-map)
