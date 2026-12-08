<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

PEMU is a programmable protocol emulator: a tiny processor whose instruction set is built for driving and
sampling pins with cycle-exact timing. Hardware protocols (UART, SPI, I2C, WS2812, SD card commands and
more) are firmware, so new protocols can be added after the chip is made.

- **Three engines** run independent programs, each from its own 512-word instruction SRAM (8 pages of
  64 words). Each has X/Y
  registers, 16-bit input and output shift registers, 4-word TX and RX FIFOs, a clock divider, and
  side-set pins that change in the same cycle as any instruction.
- **Pin write times can be calculated from the program.** Away from stalls, ordinary instructions
  take `1 + delay` engine ticks. At `CLKDIV = 0`, a zero-delay jump that requires a fetch refill
  takes two ticks on every outcome, including cancellation. WAIT and blocking transfers retry on
  tick boundaries. The formal proofs cover pin write opportunities for the program's explicit
  control decisions. [ISA timing table](isa.md#21-ticks-and-timing)
- **Beyond RP2040 PIO:** waits with a hardware timeout that traps to a recovery routine (bus hang
  detection, presence detect); a CRC unit for any polynomial up to 32 bits (CRC-32, so the Ethernet frame
  check is made and checked on chip); edge-triggered waits; a
  timestamp counter; relocatable programs; single-step debugging; and an **on-chip loopback mode**, in which
  one engine can test the other with no external hardware.
- **Compare, add and wait-for-either:** `skip <cond>` cancels the next instruction when a
  condition holds (X < Y, X == Y, a pin, a flag, FIFO levels) while keeping its time slot, so branches
  stay constant-time; `mov x, x + src` adds; `wake <cond>` lets a wait also end on a second event. With
  these, a CAN receiver that checks the CRC and acknowledges frames fits in 64 instructions.
- **Packet RAM and DMA:** a 1,024-word SRAM and one DMA channel per engine, so frames stream at wire speed.
- **Shared multiply-accumulate unit:** owned by one engine at a time, constant-time (proven). It runs an
  on-chip neural protocol recogniser as engine firmware.
- **Receive line decoding:** per engine, clock recovery plus NRZ, NRZI, Manchester and biphase-mark
  decoding and bit destuffing, for USB full-speed, 10BASE-T and CAN receivers.
- **Memories start undefined at power-up:** the host writes every memory before use.
- **USB low-speed sniffer:** records and decodes USB keyboard/mouse traffic (firmware + ring-buffer DMA).
- **Half-clock pin timing:** 10 ns output resolution at 50 MHz.
- **10BASE-T Ethernet in firmware:** the chip can be plugged into a laptop and pinged (see
  docs/ethernet.md). Differential output pairs and any-edge waits make this possible.
- **Host interface:** SPI slave (mode 0). The host loads programs, configures engines and moves data
  through the FIFOs and the packet RAM.

The full ISA and register map are in [docs/isa.md](isa.md) in the project repository.

### Pins

| Pins | Use |
|------|-----|
| `uio[7:0]` | engine pins 0-7, bidirectional (open-drain capable) |
| `uo_out[6:0]` | engine pins 8-14, outputs |
| `ui_in[3:0]`, `ui_in[7]` | engine inputs (pins 8-11, 15). `ui_in[7]` is also read during reset: high starts `uo_out[6:0]` high (v4). Hold it for 2 clocks after releasing reset |
| `ui_in[4]`, `ui_in[5]`, `ui_in[6]`, `uo_out[7]` | host SPI: CS_N, SCK, MOSI, MISO |

## How to test

Clock the design at 50 MHz. The routed layout meets timing at 50 MHz at the
slow corner (1.08 V, 125 °C) with 2.13 ns of setup slack.
The host SPI clock must be at most clk / 8.

**Self-test with no external hardware.** Copy `sw/board/pemu_board.py` and `sw/board/pemu_demos.py` from
the repository to the demo board and run:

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

**Ping the chip:** wire an RJ45 jack with magnetics (TD+/TD- from `uio[0]`/`uio[1]` through 33-47 Ω,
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
