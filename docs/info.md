<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

Chronium runs hardware protocols as firmware. The program fixes the instants at which a pin can change; the data only chooses whether it does. This holds for programs whose branches and waits do not depend on the data. A timing tool flags programs that fail this; it is tested, not proved.

It is a programmable protocol emulator: a tiny processor whose instruction set is built for driving and
sampling pins with cycle-exact timing. Hardware protocols (UART, SPI, I2C, WS2812, SD card commands and
more) are firmware, so new protocols can be added after the chip is made.

- **Three engines** run independent programs, each from its own 512-word instruction SRAM (8 pages of
  64 words). Each has X/Y
  registers, 16-bit input and output shift registers, 4-word TX and RX FIFOs, a clock divider, and
  side-set pins that change in the same cycle as any instruction.
- **Every instruction takes exactly 1 + delay ticks, plus any stall ticks**, so the timing is set by the program. The core
  properties are proven formally.
- **Additions to the RP2040 PIO model:** waits with a hardware timeout that traps to a recovery routine (bus hang
  detection, presence detect); a CRC unit for any polynomial up to 32 bits (CRC-32, so the Ethernet frame
  check is made and checked on chip); edge-triggered waits; a
  timestamp counter; relocatable programs; single-step debugging; and an **on-chip loopback mode**, in which
  every pin's input reads what the chip drives, so one engine can drive another's inputs and the chip can test
  its own programs with no external hardware.
- **Compare, add and wait-for-either:** `skip <cond>` cancels the next instruction when a
  condition holds (X < Y, X == Y, a pin, a flag, FIFO levels) while keeping its time slot, so branches
  stay constant-time; `mov x, x + src` adds; `wake <cond>` lets a wait also end on a second event. With
  these, a CAN receiver that checks the CRC and acknowledges frames fits in 42 instructions (`can_rx_line`, using the line decoder).
- **Packet RAM and DMA:** a 1,024-word SRAM and one DMA channel per engine, so frames stream at wire speed.
- **Shared multiply-accumulate unit:** owned by one engine at a time, constant-time (proven). It runs an
  on-chip neural protocol recogniser as engine firmware.
- **Receive line decoding:** per engine, clock recovery plus NRZ, NRZI, Manchester and biphase-mark
  decoding and bit destuffing, for USB full-speed, 10BASE-T and CAN receivers.
- **USB low-speed sniffer:** records and decodes USB keyboard/mouse traffic (firmware + ring-buffer DMA).
- **Half-clock pin timing:** 10 ns output resolution at 50 MHz.
- **10BASE-T Ethernet in firmware:** the chip can be plugged into a laptop and pinged (see
  [docs/ethernet.md](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/ethernet.md); not yet tried with a real laptop). Differential output pairs and any-edge waits make this possible.
- **Host interface:** SPI slave (mode 0). The host loads programs, configures engines and moves data
  through the FIFOs and the packet RAM.

The full ISA and register map are in [docs/isa.md](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/isa.md) in the project repository,
<https://github.com/jeddfadhley/protocol-emulator-asic>.

### Pins

![Pinout: ui 0-3 and ui 7 are engine inputs IN8-IN11 and IN15; ui 4-6 and uo 7 are the host SPI port; uo 0-6 are engine outputs OUT8-OUT14; uio 0-7 are eight bidirectional engine pins](pinout.png)

| Pins | Use |
|------|-----|
| `uio[7:0]` | engine pins 0-7, bidirectional (open-drain capable) |
| `uo_out[6:0]` | engine pins 8-14, outputs |
| `ui_in[3:0]`, `ui_in[7]` | engine inputs (pins 8-11, 15). `ui_in[7]` is also read during reset: high starts `uo_out[6:0]` high. Hold it for 2 clocks after releasing reset |
| `ui_in[4]`, `ui_in[5]`, `ui_in[6]`, `uo_out[7]` | host SPI: CS_N, SCK, MOSI, MISO |

## How to test

Clock the design at 50 MHz, the guaranteed clock. The TT demo board can supply 50 MHz (confirmed by the Tiny Tapeout team, Dec 2026). The competition FAQ says "Tiny Tapeout has confirmed 60 MHz is OK"
([FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/), "What clock frequency should I target?"). Our own timing constraints pass at 50 MHz (worst setup slack +1.399 ns over every corner, pad delay and duty cycle); at 66 MHz they pass with 4 ns pad delays and miss by up to 0.8 ns with 5 ns pads (falling-edge-to-pad paths). At 60 MHz, which Tiny Tapeout confirmed is OK for the demo board, they pass with 5 ns pads at a 50% duty cycle (+0.733 ns) and miss by 0.101 ns at the slow corner only if the clock is high for 55% of the period. Gate-level simulation passes at 50 MHz and at 66 MHz on all three corners with cell delays from the sign-off SDF, SRAM macros untimed, no wire (interconnect) delays, no setup/hold checks: it shows the logic is right with cell delays, not that the layout meets a clock speed; speed rests on the static timing above. The failing paths are pad outputs launched on the falling clock edge, which get only the low phase of the clock ([gate level with cell delays](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48442610619), [our constraints](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657), [details](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/signoff-extra.md)). Under the Tiny Tapeout template's own constraints (4 ns pad delays, 50% duty) the layout passes at 66 MHz with setup slack +0.617 ns at the slow corner ([gds run 48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016)). Every `ui_in` and `uio_in` pin enters a two-flop synchroniser, so the inputs need no timing relation to the clock; `rst_n` is not synchronised.
The host SPI clock must be at most clk / 8.

Memories start undefined at power-up: the host writes every memory before use (the demo functions do).

**Demo board loader:** [docs/tt-demoboard.md](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/tt-demoboard.md) covers selecting the design, the 50 MHz clock,
loading programs, reloading after a deselect, Pmod use and what the board clock means for Ethernet.

**Self-test with no external hardware.** Copy `sw/ttboard/chronium.py`, `sw/ttboard/chronium_programs.py`,
`sw/board/pemu_board.py` and `sw/board/pemu_demos.py` from the repository (<https://github.com/jeddfadhley/protocol-emulator-asic>) to the demo board and run:

```python
import pemu_board
pemu_board.selftest()
```

Engine 0 transmits UART frames, and engine 1 receives them through the internal loopback. The test
prints PASSED when every byte comes back intact.

**UART output:** `pemu_board.Pemu(pemu_board.TTBoardSpi()).uart_print("hello\r\n")` sends 115200 8N1 on
`uo_out[4]`, the demo board's UART pin.

**Ethernet self-test (no hardware):** `pemu_board.eth_selftest()` (also copy `sw/pemu/eth.py` to the
board as `pemu_eth.py`). Engine 0 transmits a 10BASE-T frame, and engine 1 receives it through the
loopback.

**Ping the chip (untested on real hardware):** wire an RJ45 jack with magnetics (TD+/TD- from `uio[0]`/`uio[1]` through 33-47 Ω,
RD+/RD- through a comparator into `ui_in[0]`), give the laptop the address 192.168.7.1/24, run
`chip = pemu_board.Pemu(pemu_board.TTBoardSpi()); chip.eth_start(); chip.eth_serve()`, then
`ping 192.168.7.2`.

**VGA picture:** plug a TinyVGA Pmod into the `uio` header and run
`pemu_board.Pemu(pemu_board.TTBoardSpi()).vga()`: 640x480 at 60 Hz, a 64x32 picture
from the packet RAM. `vga(words)` shows your own (128 words, 4 per row).

**Music box:** a piezo buzzer, or the input of a powered speaker, on `uio[7]` through a 1 kΩ resistor,
then `.music()`: the chip plays a tune from the packet RAM on its own.

**Writing your own protocol:** write a program (see `sw/programs/*.pasm`), assemble it with
`python3 -m pemu.asm prog.pasm`, then load the words into instruction memory over SPI.

## External hardware

None for the self-tests. For protocol demos: a USB-serial adapter (UART), a WS2812 LED strip on `uo_out[5]`,
an I2C device on `uio[4]` (SDA) and `uio[5]` (SCL) with pull-up resistors, a TinyVGA Pmod and a monitor,
a piezo buzzer, or for Ethernet an RJ45 jack with magnetics, two resistors and a comparator.
