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
- **Every instruction takes exactly 1 + delay ticks, plus any stall ticks**, so the timing is set by the program. A proof
  checks one engine's RTL against the manual, tick by tick.
- **Additions to the RP2040 PIO model:** waits with a hardware timeout that traps to a recovery routine (bus hang
  detection, presence detect); a CRC unit for any polynomial up to 32 bits (CRC-32, so the Ethernet frame
  check is made and checked on chip); edge-triggered waits; a
  timestamp counter; relocatable programs; single-step debugging; and an **on-chip loopback mode**, in which
  every pin's input reads what the chip drives, so one engine can drive another's inputs and the chip can test
  its own programs with no external hardware.
- **Compare, add and wait-for-either:** `skip <cond>` cancels the next instruction when a
  condition holds (X < Y, X == Y, a pin, a flag, FIFO levels) while keeping its time slot, so branches
  stay constant-time; `mov x, x + src` adds; `wake <cond>` lets a wait also end on a second event. With
  these, a CAN receiver that checks the CRC and acknowledges frames fits in 45 instructions (`can_rx_line`, using the line decoder).
- **Packet RAM and DMA:** a 1,024-word SRAM and one DMA channel per engine, so frames stream at wire speed.
- **Shared multiply-accumulate unit:** owned by one engine at a time, constant-time (proven). It runs an
  on-chip neural protocol recogniser as engine firmware.
- **Receive line decoding:** per engine, clock recovery plus NRZ, NRZI, Manchester and biphase-mark
  decoding and bit destuffing, for USB full-speed, 10BASE-T and CAN receivers.
- **USB low-speed sniffer:** records and decodes USB keyboard/mouse traffic (firmware + ring-buffer DMA). Tested in simulation; no board run is on record.
- **Half-clock pin timing:** 10 ns output resolution at 50 MHz.
- **10BASE-T Ethernet in firmware:** transmit and receive pass in simulation against a laptop model. On an FPGA board, an lwIP peer running our firmware answered pings over two logic wires. It has not been tried with a real laptop or with magnetics (see
  [docs/ethernet.md](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/ethernet.md)). Differential output pairs and any-edge waits make this possible.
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

### Quickstart

You need the demo board (RP2350B) with its MicroPython SDK. No wiring. [Full guide](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/tt-demoboard.md).

1. Turn every input DIP switch off and leave the input Pmod empty. The RP2350 drives `ui_in[4:6]` as the host link.
2. Copy two files from the [repository](https://github.com/jeddfadhley/protocol-emulator-asic): `mpremote cp sw/ttboard/chronium.py sw/ttboard/chronium_programs.py :`
3. Run `import chronium` and `chronium.hello()`. It selects the design, clocks it at 50 MHz, resets it and loads `HELLO`.
4. It prints `UART: b'Hello from Chronium\r\n'`, sent at 115200 8N1 on `uo_out[4]`, the UART pin.
5. Run `chip = chronium.Chronium()`. `hex(chip.read(0x65))` returns ID `0x5045`. Selecting another design wipes the chip. After `chip.load(name)`, `chip.ensure()` reselects and reloads it.

### Pins and switches

- `ui_in[7]` is a reset strap (Pins table). Leave its switch off, so `uo_out[6:0]` start low. The loader holds it low.
- Memories start undefined, so write each before use. The demos do.

### Clock

- **50 MHz, guaranteed:** the demo board supplies it (Tiny Tapeout, Dec 2026). Worst setup slack +1.399 ns over every corner, pad delay and duty cycle.
- **60 MHz:** +0.733 ns with 5 ns pads at 50% duty, OK per the competition [FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/). A 55% high time misses by 0.101 ns at the slow corner.
- **66 MHz:** passes with 4 ns pads, misses by up to 0.8 ns with 5 ns pads.

The misses are falling-edge pad outputs, which get only the low phase. With Tiny Tapeout's template constraints (4 ns pads, 50% duty), 66 MHz passes at the slow corner by +0.617 ns ([run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016)). [Gate-level simulation](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48442610619) passes at 50 and 66 MHz on three corners with SDF cell delays. SRAMs are untimed, with no wire delays or setup/hold checks. Speed rests on [our constraints](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657) (commit `e5325367`, [details](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/signoff-extra.md)). Every input except `rst_n` enters a two-flop synchroniser and needs no timing relation to the clock.

### Host SPI

Mode 0, MSB first, SCK at most clk / 8. A frame is `CS_N` low, command byte `{R/W (1 = read), addr[6:0]}`, 16-bit words, `CS_N` high. The address increments per word, except at `RAM_DATA` and `FIFO`. Reads need no dummy bytes. Main registers ([full map](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/isa.md)):

```
0x00-0x3F  IMEM        write-only window into IMEM_PAGE, IMEM_SEL engines
0x40/0x50  engine 0/1  +0 CLKDIV +1 PROG +2 PINMAP +3 PINCFG +4 SHIFT +D STATUS +F FIFO
0x60       CTRL        [0] EN0 [1] EN1 [2] LOOPBACK
0x63/0x64  PIN_OUT/PIN_OE  (OE 1 = drive)
0x65       ID          0x5045
0x68/0x69  RAM_ADDR/RAM_DATA  packet RAM port
0x70/0x71  IMEM_SEL/IMEM_PAGE
0x78/0x79  BANK/CTRL2  BANK=1 puts engine 2 at 0x40. CTRL2[0] is EN2
```

**Host SPI timing.** The chip shifts MISO (`uo_out[7]`) 2 to 3 clocks after it sees SCK fall. The host samples MISO on the next SCK rise.

| clk, SCK = clk / 8 | SCK fall to MISO valid, chip pins | SCK low | Left for host setup |
|---|---|---|---|
| 50 MHz, 6.25 MHz | 39.5 to 72.1 ns | 80 ns | 7.9 ns |
| 66 MHz, 8.25 MHz | 29.8 to 57.5 ns | 60.6 ns | 3.1 ns |

- Measured: clock edge to `uo_out[7]` at the tile is 0.94, 1.36 and 2.09 ns at the fast, typical and slow corners ([STA](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657) of the routed layout).
- Assumed: 5 ns through each pad, Tiny Tapeout's estimate. The minimum assumes 0 ns pads.
- The limit stays SCK at clk / 8, set by the input sampler. MISO alone needs an SCK low phase of 3 clocks plus 12.1 ns plus the host's setup.
- The demo board's MicroPython SPI is far slower. A PIO host at clk / 8 should sample MISO late in the SCK high phase. RP2350 GPIO inputs pass a synchroniser of about two system-clock cycles unless PIO's input-sync bypass is set; add that delay to the host's setup. After the next SCK fall, MISO holds for the table's minimum.

### More demos

Also copy `sw/board/pemu_board.py` and `sw/board/pemu_demos.py`. Let `p = pemu_board.Pemu(pemu_board.TTBoardSpi())`.

- `pemu_board.bringup()`: a first-day check that stops at the first failing stage (SPI link, registers, packet RAM, instruction memory, self-tests). `bringup(max_mhz=66)` repeats it up to 66 MHz. For its USB stage also copy `sw/pemu/usb.py` as `pemu_usb.py`.

- `pemu_board.selftest()`: engine 0 sends UART frames to engine 1 over the internal loopback. It prints PASSED if every byte comes back.
- `pemu_board.eth_selftest()`: the same with a 10BASE-T frame. Also copy `sw/pemu/eth.py` as `pemu_eth.py`.
- `p.vga()`, TinyVGA Pmod on `uio`: 640x480 at 60 Hz, a 64x32 picture from the packet RAM. `vga(words)` shows yours (128 words, 4 per row).
- `p.music()`, piezo or speaker input on `uio[7]` through 1 kΩ: the chip plays a tune from the packet RAM alone.
- `p.eth_start(); p.eth_serve()`, untested on real hardware: a laptop at 192.168.7.1/24 can `ping 192.168.7.2`. Wiring: RJ45 jack with magnetics, TD+/TD- from `uio[0]`/`uio[1]` through 33-47 Ω, RD+/RD- through a comparator into `ui_in[0]`.

**Your own protocol:** write a program like `sw/programs/*.pasm`, then on a computer run `python3 sw/ttboard/mkprograms.py --custom MINE --engine 0 my.pasm <settings> -o chronium_programs.py` (usage at the top of that file), copy the result to the board and run `chip.load('MINE')`.

## External hardware

None for the self-tests. For protocol demos: a USB-serial adapter (UART), a WS2812 LED strip on `uo_out[5]`,
an I2C device on `uio[4]` (SDA) and `uio[5]` (SCL) with pull-up resistors, a TinyVGA Pmod and a monitor,
a piezo buzzer, or for Ethernet an RJ45 jack with magnetics, two resistors and a comparator.
