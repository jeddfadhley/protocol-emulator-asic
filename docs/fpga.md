# Running Chronium on an FPGA board

## At a glance

- Put the same Chronium design on an FPGA board and talk to it from any computer over USB.
- Three steps: get the bitstream (CI builds it), load it, run `python3 -m pemu.fpga check`.
- The host tool, the bitstream and the source use the code name PEMU, so their output reads "PEMU".
- Reference board: Digilent Basys 3. The design builds for it in CI. On a board it has 84 witness folders from 9 to 15 Dec 2026, PASS and FAIL both kept ([test/board](../test/board/README.md)), including 34 runs of record against real devices, 26 of them on 14 Dec ([14 Dec lab](lab-2026-12-14.md)), and 41 off-record diagnostic runs. The 13 of 9 and 10 Dec (4 record a FAIL) cover self-tests, edge timing of the reflex and the DMX-to-WS2812 bridge ([board-probe.md](board-probe.md)), ten protocol captures decoded by `sigrok-cli`, and a lockstep check of 240 ticks against the model (engines 0 and 1 only, [suite](../test/board/2026-12-09-suite/README.md)). ULX3S and Tang Nano 20K builds are untried on boards.

![Run Chronium on an FPGA in three steps: get the bitstream, load it onto the board, talk to Chronium from Python](figures/v5-fpga-steps.svg)

## Overview

This guide puts the Chronium chip design onto an FPGA board, so you can use it
before (or without) real silicon. It is the same RTL that goes on the
chip, with FPGA block RAM in place of the chip's SRAM macros; the FPGA also
adds a small adapter so your computer can talk to it over a USB serial link. Any computer works: Windows, macOS or Linux,
with Python 3.

```
  computer ──USB cable──► board: USB-serial ──► UART-to-SPI bridge ──► Chronium (the chip design)
                                                                        │
                                               the board's header pins ◄┘  (Chronium's pins)
```

The reference board is the **Digilent Basys 3**, the one board the design
has run on (84 witness folders from 9 to 15 Dec 2026:
[test/board](../test/board/README.md)). Two more boards are built automatically with open-source
tools but have not been tried on real hardware yet (see
[section 2](#2-supported-boards)), and section 1 shows how to put Chronium on
any other board.

No programming is needed to follow this guide: you copy and paste a few
commands. If you already have a Basys 3, skip to
[section 3](#3-set-up-your-computer-once).

## 1. Any FPGA board: what a port needs

Chronium is plain Verilog with no vendor-specific parts. A "port" to a board is
one short Verilog file (about 50 lines) plus that board's pin list.

### What the FPGA needs

| Need | How much | Notes |
|------|----------|-------|
| Logic | about 5,500 LUT6 (Xilinx 7-series) or 8,400-9,800 LUT4 (Lattice ECP5, Gowin, iCE40) | plus flip-flops: about 1,300-1,700 in earlier builds, not re-measured for the current RTL. Despite its name, `-DPEMU_LUTRAM` gives Chronium's memories a registered read, which infers block RAM (`src/pe_sram.v`). No build log in this repository records the current block RAM or DSP count. |
| Speed | 50 MHz | See "The clock" below. |
| A serial link to the computer | 2 pins | most boards have a USB-serial chip on board; otherwise any 3.3 V USB-serial adapter on two header pins |
| Chronium's pins | 20 pins | 8 bidirectional, 7 outputs, 5 inputs (table below) |
| A reset button and LEDs | optional | |

Measured (open-source tools; the Fmax figures are nextpnr's estimates):

| FPGA | Logic used | Fmax estimate | Fits? |
|------|-----------|---------------|-------|
| Xilinx Artix-7 xc7a35t (Basys 3) | ~5,500 LUT6; flip-flops not re-measured; memories in block RAM | ~64 MHz | yes, 50 MHz |
| Lattice ECP5 LFE5U-85F, speed -6 (ULX3S) | 8,376 LUT4, 1,309 FF | 33 MHz (41 MHz on speed -8) | yes, at 25 MHz |
| Gowin GW2AR-18 (Tang Nano 20K) | 9,745 LUT4, 1,718 FF | about 48.5 MHz | yes, at 27 MHz (misses 50.14 MHz) |
| Lattice iCE40 UP5K / HX8K | ~8,200 LUT4 | | no: UP5K has 5,280 LUTs; HX8K (7,680) is too tight |

Rule of thumb: a board with a Xilinx 7-series FPGA (Artix-7, Spartan-7,
Zynq-7000) of 10k LUT6 or more should run Chronium at full speed, like the
Basys 3. LUT4 FPGAs (ECP5, Gowin, iCE40) need about 10k LUTs and reach
roughly 30-50 MHz with this design, so they may have to run Chronium at a
lower clock.

### The clock

Chronium's firmware and the PC software assume **50 MHz**. A board port should
make exactly 50 MHz with the FPGA's PLL (Xilinx: PLLE2/MMCM; Lattice:
EHXPLLL, `ecppll -i 25 -o 50` writes it; Gowin: rPLL, `gowin_pll -i 27 -o 50`
finds the closest, 50.14 MHz; Intel: ALTPLL), or feed a 50 MHz oscillator
straight in.

If your FPGA cannot run at 50 MHz, or no PLL setting gives it exactly, run
Chronium at another frequency and set `CLK_HZ` to match (that is the generic
fallback: no PLL needed, just the board's own oscillator). Chronium still
works, but every protocol runs at `CLK_HZ / 50 MHz` of its normal speed:
at 25 MHz, the 115200-baud UART demo sends at 57600 baud, and so on. The
on-chip self-tests, `lockstep` and the slower protocols are fine; Ethernet
(10BASE-T), USB, VGA and the music pitch need 50 MHz (within about 0.3 %;
Ethernet's standard asks for 0.01 %). The build prints `Chronium warning:
clocked at ... Hz`, and the PC tool reads the clock from the board and warns
too.

### Chronium's pins (the logical pin table)

Every port connects the same signals. "Chronium pin" is the numbering used in
the rest of this guide (0-7 bidirectional, 8-14 out, 8-11 and 15 in).

| Chronium signal | Direction | Basys 3 | ULX3S | Tang Nano 20K | What it is for |
|-------------|-----------|---------|-------|---------------|----------------|
| pin 0-7: `uio[0..7]` | in/out, pull-ups | Pmod JA1-4, JA7-10 | gp[0..7] | header pins 27 28 29 30 31 73 74 75 | general pins: I2C, VGA, speaker, Ethernet TX (0, 1) |
| pin 8-14: `uo_out[0..6]` | out | Pmod JB1-4, JB7-9 | gn[0..6] | 41 42 48 49 51 54 55 | outputs: UART TX demo (12), WS2812 (13), BERT/X-ray stimulus (8) |
| pin 8 in: `ui_in[0]` | in | JXADC1/7 (differential) | gp[8] | 56 | Ethernet RX (needs a differential input; Basys 3 only) |
| pin 9-11 in: `ui_in[1..3]` | in (11: pull-up) | Pmod JC1-3 | gp[9], gp[10], gn[8] | 71 72 76 | the instruments' inputs, USB sniffer, MIDI in (11) |
| pin 15 in: `ui_in[7]` | in, pull-up | Pmod JC4 | gn[9] | 77 | spare input |
| host link to PC: UART RX / TX | in / out | RsRx B18 / RsTx A18 | ftdi_txd M1 / ftdi_rxd L4 | 70 / 69 | 1,000,000 baud 8N1 to the board's USB-serial chip |
| reset | in | btnC | FIRE1 | S1 | resets Chronium |
| LEDs (optional) | out | LED0-7 pins 0-7, LED8-14 pins 8-14, LED15 serial | led0-6 pins 0-6, led7 serial | LED0-4 pins 0-4, LED5 serial | |
| clock | in | 100 MHz → PLL → 50 MHz | 25 MHz, used directly | 27 MHz → PLL → 50.14 MHz | |

`ui_in[4..6]` and `uo_out[7]` are Chronium's SPI host port; the bridge drives
them inside the FPGA, so they need no pins. All pins are 3.3 V. Board
silkscreen names: the Basys 3 pin map is in [section 7](#7-basys-3-pin-map);
ULX3S `gp[n]`/`gn[n]` are the names in its official constraint file; Tang
Nano 20K pins are numbered on the board's headers.

### How to write a port

Everything board-independent is in `fpga/rtl/`:

- `pemu_fpga_top.v`: Chronium, the UART-to-SPI bridge and a power-on reset.
  Parameters `CLK_HZ` (your clock) and `BAUD` (default 1,000,000; needs
  `CLK_HZ / BAUD` of at least 8).
- `uart_spi_bridge.v`: the bridge (section 9 has its byte protocol).

Your board file (`fpga/<board>/pemu_<board>.v`) adds the clock, the pins
and optional LEDs. This is a complete port for a board with a 50 MHz
oscillator (with another oscillator, add a PLL in front, or set `CLK_HZ` to
its frequency):

```verilog
module pemu_myboard (
    input  wire       clk50,      // 50 MHz oscillator
    input  wire       btn,        // reset button, active high
    input  wire       uart_rx,    // from the USB-serial chip's TX
    output wire       uart_tx,    // to its RX
    inout  wire [7:0] uio,        // PEMU pins 0-7
    output wire [6:0] uo,         // PEMU pins 8-14
    input  wire [4:0] ui,         // ui_in[0..3] and ui_in[7]
    output wire       led         // serial activity
);
  wire [7:0] uio_out, uio_oe, uo_out;
  wire       activity;

  pemu_fpga_top #(.CLK_HZ(50_000_000), .BAUD(1_000_000)) u_top (
      .clk(clk50), .rst_n_in(~btn),
      .uart_rx(uart_rx), .uart_tx(uart_tx), .uart_activity(activity),
      .ui_ext({ui[4], 3'b111, ui[3:0]}),   // ui_in[4..6] are the bridge's
      .uo_out(uo_out),
      .uio_in(uio), .uio_out(uio_out), .uio_oe(uio_oe));

  genvar i;   // tristate pins: every synthesis tool maps this to I/O buffers
  generate for (i = 0; i < 8; i = i + 1) begin : g_uio
    assign uio[i] = uio_oe[i] ? uio_out[i] : 1'bz;
  end endgenerate

  assign uo  = uo_out[6:0];
  assign led = activity;     // a one-clock pulse per byte: stretch it to see it
endmodule
```

Then:

1. **Pins:** write the board's constraint file (`.xdc`, `.lpf`, `.pcf`,
   `.cst`, `.qsf`...) for these ports. Turn on pull-ups for `uio` and for
   `ui[3]`, `ui[4]` (the music, I2C and MIDI demos expect them).
2. **Build:** read `fpga/rtl/*.v`, your file and
   `src/project.v pe_spi.v pe_core.v pe_engine.v pe_fifo.v pe_dma.v` with
   the define `PEMU_LUTRAM`, top module `pemu_myboard`, and check that
   timing is met at your clock. `fpga/ulx3s/Makefile` and
   `fpga/tangnano20k/Makefile` are short examples for the open-source
   tools; `fpga/basys3/build_vivado.tcl` for Vivado.
3. **Talk to it:** `python3 -m pemu.fpga check` (sections 3-6). On another
   board, find the pins in the logical table above instead of the Basys 3's
   Pmod names.

## 2. Supported boards

| Board | FPGA | Clock for Chronium | Status | Build |
|-------|------|----------------|--------|-------|
| **Digilent Basys 3** (reference) | Artix-7 xc7a35t | 50 MHz | builds in CI; 84 witness folders on a board, 9 to 15 Dec, PASS and FAIL both kept ([test/board](../test/board/README.md)): timing, ten protocol captures decoded, a 240-tick lockstep check of engines 0 and 1, 34 runs of record against real devices ([14 Dec lab](lab-2026-12-14.md)) | `fpga/basys3`: open-source (openXC7) in CI, or Vivado |
| Radiona **ULX3S** (12F/25F/45F/85F) | Lattice ECP5 | 25 MHz (half speed: the ECP5 reaches about 33 MHz) | builds and meets timing with the open-source tools (CI workflow `fpga-ports`); **not yet tested on hardware** | `fpga/ulx3s`: Yosys + nextpnr-ecp5 |
| Sipeed **Tang Nano 20K** | Gowin GW2AR-18 | 27 MHz, straight from the board's oscillator (`make NO_PLL=1`): the design is too slow for the 50.14 MHz PLL clock (27 MHz × 13 / 7); nextpnr estimates about 48.5 MHz | the 27 MHz build meets timing with the open-source tools (CI workflow `fpga-ports`); the 50.14 MHz build (`make`) fails timing and is not built in CI; **not yet tested on hardware** | `fpga/tangnano20k`: Yosys + nextpnr-himbaechel + Apicula |

The Tiny Tapeout template's iCE40UP5K demo flow (its `fpga` workflow) does
not apply: the design uses IHP SRAM macros the iCE40 flow cannot map, and at
about 9.4k LUT-equivalents it would not fit the UP5K's 5,280 LUTs anyway. That
workflow was removed; the FPGA builds are `basys3` and `fpga-ports`.

What works at a lower clock: the self-tests, `check`, `lockstep`,
`demo-all`, the X-ray, BERT and "What is this wire?" (they measure in Chronium
clocks), and every protocol at proportionally lower speed. What does not:
Ethernet, USB, VGA and the music pitch.

On the ULX3S, Chronium's input pin 8 is an ordinary input, so Ethernet receive
(which needs the Basys 3's differential input) is not available on any
board but the Basys 3.

## 3. Set up your computer (once)

You need **Python 3**, the **pyserial** package, and **openFPGALoader** (or
the FPGA vendor's own programming tool) to load the design onto the board.
You also need a copy of this repository (on GitHub: **Code → Download ZIP**,
then unzip it, or `git clone`).

### Windows

1. Install Python from [python.org](https://www.python.org/downloads/)
   (tick "Add python.exe to PATH" in the installer). In this guide, type
   `py` wherever it says `python3`.
2. In PowerShell or Command Prompt: `py -m pip install pyserial`
3. openFPGALoader: install [MSYS2](https://www.msys2.org), then in its
   terminal `pacman -S mingw-w64-ucrt-x86_64-openFPGALoader`. Or use the
   vendor tool: Vivado's Hardware Manager (Basys 3), Gowin Programmer (Tang
   Nano 20K). Programming over FTDI may need the
   [Zadig](https://zadig.akeo.ie) WinUSB driver on the board's *first*
   interface (interface 0, JTAG) only; leave the second one, the serial
   port, on the FTDI driver.
4. Serial ports are called `COM3`, `COM4` and so on. Device Manager →
   Ports (COM & LPT) shows which one appeared when you plugged the board
   in. Boards with a CH340 or CP210x serial chip may need that maker's
   driver; FTDI's comes with Windows Update.

### macOS

1. Python 3: `python3` comes with the Xcode command-line tools
   (`xcode-select --install`) or from [python.org](https://www.python.org/downloads/).
2. `python3 -m pip install pyserial`
3. openFPGALoader: `brew install openfpgaloader` (needs
   [Homebrew](https://brew.sh)).
4. Serial ports are called `/dev/cu.usbserial-...` (FTDI chips) or
   `/dev/cu.usbmodem...`. No drivers needed for FTDI chips.

### Linux

1. Python 3 is usually installed. `python3 -m pip install pyserial`, or
   your distribution's package (`sudo apt install python3-serial`).
2. openFPGALoader: `sudo apt install openfpgaloader` (Debian 12+, Ubuntu
   22.04+), or your distribution's package, or the
   [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build).
3. Serial ports are called `/dev/ttyUSB0`, `/dev/ttyUSB1` (FTDI, CH340,
   CP210x) or `/dev/ttyACM0`. To use them without `sudo`, add yourself to
   the `dialout` group (`sudo usermod -aG dialout $USER`, then log out and
   in; on Arch and Fedora the group is `uucp`), and install openFPGALoader's
   udev rules so it can program the board.

### Which serial port is the board?

`python3 -m pemu.fpga ports` lists every serial port, marks the likely ones,
and says which one the tool would pick by itself. It picks, in order:

1. the second channel of a dual FTDI chip (the UART; the first is JTAG for
   programming). This is the Basys 3 and most Digilent boards, and the Tang
   Nano 20K;
2. any known USB-serial chip (FTDI FT231X as on the ULX3S, FT232, CP210x,
   CH340, PL2303);
3. any other USB serial port.

If several ports tie, it sends each one Chronium's "who are you?" byte and
uses the one that answers. If it picks the wrong one, pass the port
yourself (or set the `PEMU_PORT` environment variable):

```bash
python3 -m pemu.fpga --port COM4 check                              # Windows
python3 -m pemu.fpga --port /dev/ttyUSB1 check                      # Linux
python3 -m pemu.fpga --port /dev/cu.usbserial-210183A27BA71 check   # macOS
```

The Basys 3 shows up as two ports; Chronium is on the second one (Linux:
usually `/dev/ttyUSB1`; macOS: the name ending in **1**; Windows: Device
Manager shows the COM port that appears when you plug it in).

## 4. Get the FPGA design file (the "bitstream")

GitHub builds the design files automatically with open-source tools every
time the code changes.

1. On the repository's GitHub page, click **Actions**, then the workflow
   on the left: **basys3** for the Basys 3, **fpga-ports** for the ULX3S and
   the Tang Nano 20K.
2. Set the branch filter to **main** and click the most recent run with a
   green tick (runs on other branches build work in progress).
3. Under **Artifacts** at the bottom, download **pemu_basys3**,
   **pemu_ulx3s** or **pemu_tangnano20k**. It is a zip file; unzip it to get
   `pemu_basys3.bit`, `pemu_ulx3s.bit` or `pemu_tangnano20k.fs`.

(With the GitHub command-line tool this is one command, e.g.
`gh run download --repo jeddfadhley/protocol-emulator-asic -n pemu_basys3 $(gh run list --repo jeddfadhley/protocol-emulator-asic --workflow basys3.yaml --branch main --status success -L 1 --json databaseId -q '.[0].databaseId')`.)

**Build it yourself:**

- Basys 3 with Vivado (Xilinx's free tools, Windows or Linux): in
  `fpga/basys3/` run `vivado -mode batch -source build_vivado.tcl`. Vivado
  also checks the design's timing exactly, which the open-source tools can
  only estimate. Or the open-source build with Docker (section 9).
- ULX3S and Tang Nano 20K, on any OS, with the open-source tools from pip:

  ```bash
  python3 -m pip install yowasp-yosys yowasp-nextpnr-ecp5 yowasp-nextpnr-himbaechel-gowin apycula
  cd fpga/ulx3s && make YOSYS=yowasp-yosys NEXTPNR=yowasp-nextpnr-ecp5 ECPPACK=yowasp-ecppack
  cd fpga/tangnano20k && make YOSYS=yowasp-yosys NEXTPNR=yowasp-nextpnr-himbaechel-gowin
  ```

  (`make` itself comes with Linux and macOS' command-line tools, and with
  MSYS2 on Windows.) With the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build)
  installed, plain `make` works.

## 5. Load the design onto the board

1. Plug the board in with a USB **data** cable (not a charge-only one) and
   switch it on. On the Basys 3 use the micro-USB port marked PROG/UART and
   the power switch next to it; on the ULX3S the port marked US1.
2. In a terminal, go to the folder with the design file and run the line
   for your board:

```bash
openFPGALoader -b basys3      pemu_basys3.bit
openFPGALoader -b ulx3s       pemu_ulx3s.bit
openFPGALoader -b tangnano20k pemu_tangnano20k.fs
```

This loads the design into the FPGA's working memory. It takes a second or
so, and is forgotten when the board is switched off. To make it permanent,
add `-f` to write it to the board's flash memory instead (on the Basys 3,
then move the programming-mode jumper **JP1** to **QSPI**, and the board
loads Chronium by itself at every power-up).

On the Basys 3, when the design is running, LED 15 (far left) blinks
whenever the computer talks to Chronium, and LEDs 0-7 show the level of Chronium
pins 0-7 on header JA. With nothing plugged in those eight LEDs are lit,
because the pins have pull-up resistors. The centre button (**btnC**)
resets Chronium. The other boards do the same with their LEDs (section 1).

## 6. Talk to Chronium

In a terminal (Terminal on macOS, PowerShell on Windows), go to the `sw`
folder of the repository:

```bash
cd path/to/repository/sw
python3 -m pemu.fpga check
```

You should see `Chronium found: chip ID 0x5045, version 5` (an older bitstream
shows a lower version). Then run the self-test:

```bash
python3 -m pemu.fpga selftest
```

It prints `Chronium self-test PASSED`: engine 0 sends serial (UART) data,
engine 1 receives it through an internal loopback, and the bytes
come back intact. No wiring is needed.

On a board whose Chronium clock is not 50 MHz, `check` also prints the clock
(`FPGA bridge: Chronium clocked at 25.000 MHz`) and every command starts with a
warning saying which protocols are off speed.

The pin names in the rest of this section (JA, JB, JC) are the Basys 3's.
On another board, look the Chronium pin up in the logical pin table in
section 1: for example, Basys 3 **JC1** is Chronium input pin 9 (`ui_in[1]`),
which is `gp[9]` on the ULX3S and pin 71 on the Tang Nano 20K. Where a
command takes a pin name (`wire --pin JC1`), you can also give the Chronium pin
(`--pin in9`).

### The first hour with the board

One command runs every check that needs no wiring, one after the other,
and prints one line for each. It is safe with nothing plugged into the Pmod
headers.

```bash
python3 -m pemu.fpga demo-all
```

You should see something like this (from the Python model of the chip;
the board's run, 7 of 7 PASS, is in
[2026-12-09-suite](../test/board/2026-12-09-suite/README.md), and its times and bit counts differ):

```
Chronium on the FPGA: the no-wiring checks (nothing needs to be plugged in)
  PASS  chip ID                       0.0 s  Chronium found: chip ID 0x5045, version 5
  PASS  UART self-test                0.2 s  Chronium self-test PASSED
  PASS  lockstep with the model       4.5 s  Chronium lockstep PASSED: 240 ticks, every register equal to the model
  PASS  record/replay self-test       0.5 s  Chronium record/replay self-test PASSED (24 edges, every interval exact)
  PASS  timing X-ray of uart_rx       1.6 s  Chronium uart_rx at CLKDIV 9 (625,000 baud): 8 shots, 95 cells of the glit
  PASS  BERT, on-chip loopback        4.0 s  BERT PASSED: 100,032 bits, 0 errors, BER < 3e-05
  PASS  What is this wire? (demo)     3.7 s  wire demo PASSED: sent uart, found UART, decoded live by uart_rx
ALL 7 PASSED: the board and Chronium work.
```

| Check | What it shows |
|-------|---------------|
| chip ID | the computer can talk to Chronium over USB |
| UART self-test | one engine sends serial bytes, the other receives them |
| lockstep with the model | 4 short programs, run one tick at a time on the board and on the Python model, every register equal (the full check is `lockstep`, about 5 minutes) |
| record/replay self-test | a signal recorded, replayed and recorded again, exact to the clock |
| timing X-ray of uart_rx | Chronium measures its own UART receiver with glitches and compares it with the prediction from its program |
| BERT, on-chip loopback | 100,000 pseudo-random bits sent and checked bit by bit |
| What is this wire? (demo) | one engine sends a UART signal, the other records it, names it "UART 115200 baud" and decodes it |

If a line says **FAIL**, the last lines of that check's output are printed
under it, and the other checks still run. Run that check on its own (the
commands are in the tables below) to see everything, or add `--verbose` to
`demo-all` to see every check's full output.

Other commands:

| Command | What it does |
|---------|--------------|
| `python3 -m pemu.fpga ports` | lists serial ports, marks the likely board ones and shows which one auto-detect picks |
| `python3 -m pemu.fpga check` | reads Chronium's chip ID |
| `python3 -m pemu.fpga selftest` | on-chip UART loopback test |
| `python3 -m pemu.fpga uart "Hello\r\n"` | Chronium sends the text as 115200-baud serial out of **Pmod JB7** (Chronium pin 12). Connect JB7 to a USB-serial adapter's RX and a GND pin (JB5 or JB11) to its GND to see it. |
| `python3 -m pemu.fpga peek 0x65` | reads a Chronium register (`peek ADDR COUNT` reads several) |
| `python3 -m pemu.fpga poke 0x63 0x0055` | writes a register. This example sets PIN_OUT; follow it with `poke 0x64 0x00ff` (PIN_OE: pins 0-7 become outputs) and LEDs 1, 3, 5 and 7 go dark. |

The register map is in [isa.md](isa.md#register-map).

Ethernet commands:

| Command | What it does |
|---------|--------------|
| `python3 -m pemu.fpga usb-selftest` | engine 0 sends USB low-speed packets from the packet RAM, engine 1 records and decodes them, inside the chip; no wiring needed |
| `python3 -m pemu.fpga usb-device` | Chronium becomes a USB low-speed device on **JA9** (D-) and **JA10** (D+) that a PC enumerates; this computer supplies the descriptors. Wiring, the D+ pull-up change and limits: [usb-device.md](usb-device.md). Not yet tried on a board. The keyboard variant, `usb-keyboard`, typed to a Mac on 10 Dec 2026 ([records](../test/board/2026-12-10-usb-keyboard-mac-session/README.md)) |
| `python3 -m pemu.fpga eth-selftest` | sends a 10BASE-T frame from engine 0 to engine 1 inside the chip; no wiring needed |
| `python3 -m pemu.fpga lockstep` | runs random programs (and directed ones for skip, wake and add) on the board and on the Python model, one tick at a time, and compares every engine register, the pins and the flags after each tick. About 5 minutes; `--seed N` for other programs |
| `python3 -m pemu.fpga eth-send "hello"` | broadcasts a UDP packet (port 7777, from 192.168.7.2). Add `--count 10` to send several, one per second. Watch them arrive in Wireshark on the laptop. |
| `python3 -m pemu.fpga eth-serve` | Chronium becomes 192.168.7.2 and answers ARP, ping and UDP echo (port 7). Every received frame is printed. Ctrl-C stops it. |

### Pictures, music and MIDI

| Command | What it does |
|---------|--------------|
| `python3 -m pemu.fpga vga` | a 640×480 picture on the Basys 3's **VGA port** (other boards: a TinyVGA Pmod on Chronium pins 0-7): plug in any monitor. With no text it shows the Chronium emu. Give your own text: `vga "HI" "THERE"` (one big word of up to 5 letters, then up to two lines of 10), or `vga --emu "HI" "MUM"` to keep the emu (up to 3 lines of 5) |
| `python3 -m pemu.fpga music` | Chronium plays Ode to Joy on a speaker on **Pmod JA10** (Chronium pin 7). The whole tune is in the packet RAM, and the PC does nothing once it starts. `--bpm 90` plays it slower |
| `python3 -m pemu.fpga music --song gut-genug` | the same music box with *Gut Genug*, an original composition by the project owner. One voice can't play a chord, so it plays its melody (the packet RAM holds 127 notes: its melody interleaved with its chords would need 256) |
| `python3 -m pemu.fpga music --song gut-genug --voices 2` | two voices, sent by the PC: the melody on **JA10** (pin 7), the bass on **JA9** (pin 6), one steady note each (`--arp` instead plays the rest of each chord on JA9 as a fast arpeggio, 20 ms a note). Also `--song smooth-grooves` (mine too). Wire both pins to the speaker as below |
| `python3 -m pemu.fpga dac --song smooth-grooves` | the **sound card**: the PC mixes every note of the song (or of any `.mid` file: `--song my.mid`), turns the mix into a 1-bit sigma-delta stream and sends it; `dac.pasm` puts one bit on **JA10** every 1.28 µs (781,250 a second). The stream needs 97,656 bytes a second, 97.7% of the 1 Mbaud link: the PC keeps the line busy and works out from the byte count how full Chronium's ring buffer (the whole 1,024-word packet RAM on v5) is, checking it now and then. Needs the RC filter below. Worked out and tested on the model with a simulated bridge; not yet run on the board |
| `python3 -m pemu.fpga midi` | a MIDI synthesizer: play a MIDI keyboard into **Pmod JC3** (Chronium pin 11) and Chronium plays the notes on the speaker, over the whole piano. Hold several keys for a chiptune chord (the notes take turns, 25 ms each; `--arp-ms 40` slows them). Ctrl-C stops it |

**VGA**: nothing to wire; the board's VGA connector is driven from Chronium pins
0-7. The same signals are on Pmod JA in the order of the Tiny Tapeout VGA
Pmod (JA1 red, JA2 green, JA3 blue, JA4 vsync, JA7-JA9 the low colour bits,
JA10 hsync), which is how the real chip would drive a monitor.

**Speaker**: a small 8 Ω speaker or a piezo buzzer between JA10 and GND (JA11),
with a 100 Ω resistor in series (the board's own 200 Ω resistor is also in
the path, so it is quiet but safe). For headphones, add a 1 kΩ resistor and
a 10 µF capacitor in series and keep the volume down.

**Two voices** (`music --voices 2`): a 1 kΩ resistor from JA10 and another
from JA9, joined at the far end; that join goes to the speaker (or the
amplifier's or headphones' input) and the speaker's other side to GND. The
resistors mix the two square waves (the input sees their average) and stop
one pin from shorting the other. With an 8 Ω speaker this is quiet; a small
amplifier module (e.g. a PAM8302 board) or powered speakers on the join are
much louder. The chip's third voice would add pin 5 (JA8) through a third
1 kΩ resistor.

**Sound card** (`dac`): the pin carries bits, not a tone, so it needs a
low-pass filter to turn them into sound. Wire a **1 kΩ** resistor from JA10
to the amplifier's input and a **10 nF** capacitor from that input to GND
(JA11):

```
JA10 (pin 7) ──[ 1 kΩ ]──┬──► amplifier / powered speakers input
                         │
                       ═══ 10 nF
                         │
JA11 (GND) ──────────────┴──► amplifier ground
```

That is a 15.9 kHz low-pass (the sound card's simulated renders model
exactly this). It leaves a little ultrasonic hiss that no ear or
speaker reproduces; a second identical RC stage after the first removes
most of it. Use an amplifier or powered speakers: the filtered signal has
almost no current to drive a bare speaker.

**Low notes**: `tone` makes notes from 123 Hz (B2) at 1 µs ticks. A song
whose bass goes lower plays at 2 µs ticks (CLKDIV 99, notes from B1 and
still within 2 cents of the right pitch up to A5).
`sw/board/midi2pemu.py` picks the tick for each song, turns any MIDI file
into Chronium's note words, and renders what the model plays to a WAV.

**MIDI in**: a MIDI keyboard with a round 5-pin DIN **MIDI OUT** socket, and
the standard opto-isolated input: a 6N138 optocoupler, a 220 Ω resistor in
series with its LED (DIN pins 4 and 5), a 1N4148 diode across the LED, and
a 470 Ω pull-up from its output to 3.3 V. Its output goes to JC3. MIDI
breakout boards with this circuit cost a few pounds. Keyboards with only a
USB socket need a computer in between, so they will not work directly.

### Learn a TV remote

`python3 -m pemu.fpga ir-learn` turns Chronium into a learning remote. Engine 0
records an infrared receiver's output into the packet RAM while you press
one button on any remote. After that, each press of Enter makes engine 1
play the recording through an IR LED, with the 38 kHz carrier made on the
chip. Point the LED at the TV.

Wiring (about £3 of parts):

- **Receiver:** a TSOP38238 (or any 38 kHz IR receiver module that runs on
  3.3 V). OUT to **JC1**, VS to 3.3 V (JC6), GND to JC5.
- **LED:** an IR LED (940 nm) and a 47 Ω resistor from 3.3 V, switched by an
  NPN transistor (2N2222 or BC337). Its base goes through 1 kΩ to **JB1**,
  and its emitter goes to GND. A bare LED on the pin works too, but only
  from about 30 cm.

`replay-selftest` checks the same programs with no wiring: engine 1 sends
a UART signal, engine 0 records it, engine 1 replays the recording and
engine 0 records that again. Every interval must match to the clock.
`bringup` runs every on-chip self-test in one go.

### Sniff a USB keyboard

Tested in simulation only; no sniffer run on a board is recorded.

`python3 -m pemu.fpga usb-sniff` records USB low-speed traffic (1.5 Mbit/s:
most keyboards and mice) and decodes it. Typing on the keyboard prints the
keys:

```
  DATA0 02 00 0b 00 00 00 00 00
  keys: 'H'   typed so far: 'H'
```

Wiring: cut open a USB extension cable (or use a USB "pass-through"
breakout) so the keyboard still plugs into a computer, and tap three wires
without cutting them: **D+ (usually green) to JC1**, **D- (usually white) to
JC2**, and **GND (black) to JC5**. Chronium only listens; the keyboard keeps
working normally. `--all` also shows the polling traffic (IN, NAK, ACK)
that the computer exchanges with the keyboard every 10 ms.

### Ping the chip

Not yet tried through an RJ45 jack to a laptop (see the list in section 10).
On 10 Dec lwIP on a XIAO RP2040 answered ARP and 10 of 10 pings from the
board over two logic wires, with no transformer
([record](../test/board/2026-12-10-lab/README.md)).

1. Wire the RJ45 jack as in [section 8](#8-ethernet-wiring) and connect it to
   the laptop with an Ethernet cable (a USB-Ethernet adapter is fine).
2. Give the laptop's Ethernet port a fixed address, IP address
   `192.168.7.1`, subnet mask `255.255.255.0`. On a Mac: System Settings →
   Network → (the adapter) → Details → TCP/IP → Configure IPv4: Manually.
   On Windows: Settings → Network & Internet → Ethernet → IP assignment →
   Edit → Manual. On Linux: `sudo ip addr add 192.168.7.1/24 dev eth0`
   (with your adapter's name from `ip link`).
3. Run `python3 -m pemu.fpga eth-serve`. Within a second the adapter should
   show a link (10 Mbit/s, half duplex): Chronium is sending link pulses.
4. In another terminal: `ping 192.168.7.2`. Each ping shows up in the
   `eth-serve` window as `rx ... ICMP -> reply`, and `ping` prints the reply.

The reply path is: Ethernet → Chronium's `eth_rx` program → packet RAM → USB
serial → the Python code on the laptop, which builds the reply → back
through the packet RAM → `eth_tx` → Ethernet. Expect ping times of roughly
50-80 ms. Almost all of that is the USB serial chip, which holds small
replies for up to 16 ms; on the wire a frame takes about 0.1 ms.

### Test signals for an oscilloscope

`python3 -m pemu.fpga lab <signal>` makes Chronium send one known signal
continuously (until Ctrl-C) and first prints the pins to probe, the scope
settings and what the screen should show. `python3 -m pemu.fpga lab` lists
the signals.

| Signal | Pins | What Chronium sends |
|--------|------|-----------------|
| `uart-random` | JB7 (pin 12) | random bytes back to back, 115200 8N1 (`--baud`): every edge on a fixed grid |
| `uart-text` | JB7 (pin 12) | `PEMU says hello 0001` CR LF, counting up |
| `spi` | JA1 SCK, JA2 MOSI, JA4 CS (pins 0, 1, 3) | `PEMU0001`, ... as SPI controller, mode 0, 1.04 MHz (`--khz`) |
| `i2c` | JA7 SDA, JA8 SCL (pins 4, 5) | `PEMU` + a counter written to address 0x50 (`--address`), 100 kHz; NACKs with no device |
| `eth` | JXADC2 / JXADC8 (pins 0, 1) | 10BASE-T frames on the transmit pair, for the eye diagram |
| `echo` | JC3 in (pin 11), JB7 out (pin 12) | echoes what a USB-serial adapter sends, and prints it |

The wiring card for the lab session with the R&S RTB2004 scope (which
Pmod pin goes to which channel, the scope settings, what to save) is
[lab-wiring.md](lab-wiring.md). Tested against the Python model
(`sw/tests/test_lab.py`: sigrok's decoders read the pin waveforms), not yet
on the board.

### New instruments: X-ray, BERT and "What is this wire?"

These were written after the chip was frozen (firmware and PC software
only). Every one has a no-wiring mode, and each has been run through the
same serial-link code against the Python model of the chip
(`sw/tests/test_instruments.py`). On the board, only the no-wiring modes
have run (`xray self`, `bert`, `wire --demo prbs`:
[2026-12-09-suite](../test/board/2026-12-09-suite/README.md)); the modes that
need wiring have **not**.

| Command | Wiring | What it does |
|---------|--------|--------------|
| `python3 -m pemu.fpga xray self` | none | Chronium X-rays its own UART receiver: it sends itself bytes with glitches and timing errors and checks every result against the prediction from the program. Ends with `0 shots differ`. `--quick` does a quarter of the map |
| `python3 -m pemu.fpga xray calibrate` | a wire **JB1 → JC1** | measures the delay from Chronium's output pin back to its input, in clocks (used by `xray ws2812`) |
| `python3 -m pemu.fpga xray ws2812` | JB1 → the first LED's DIN, its DOUT → JC1 (see below) | measures how a WS2812-type LED reads its data: the 0/1 threshold, its internal oscillator, its reset time, and which LED family it looks like |
| `python3 -m pemu.fpga xray uart --baud 115200` | JB1 → the device's RX, its TX → JC1, GND to JB5 | how another chip's UART receiver is built (oversampling, sample point, voting, clock error). The device must echo every byte back |
| `python3 -m pemu.fpga bert` | none | bit-error-rate test: Chronium sends a pseudo-random bit sequence (PRBS-7) and checks every bit it gets back through the on-chip loopback. 1,000,000 bits at 142 kbit/s by default (about 10 s) |
| `python3 -m pemu.fpga bert --external` | a wire **JB1 → JC1** | the same, through a real wire: TX is JB1 (Chronium pin 8), RX is JC1 (Chronium pin 9). Put your cable, connector or level shifter in between to test it |
| `python3 -m pemu.fpga wire --demo uart` | none | "What is this wire?" with a known signal: engine 1 sends text as 115200-baud serial, engine 0 records it, the PC names the protocol, loads the matching decoder into the chip and decodes the live signal. `--demo prbs` does the same with a PRBS-7 |
| `python3 -m pemu.fpga wire` | the unknown signal → **JC1**, its ground → JC5 | records the signal, names the protocol (UART, DMX512, S.BUS, NEC IR, SENT, IrDA, DShot, WS2812, PWM, 1-Wire, LIN, Manchester, PRBS), measures it, and decodes it live |
| `python3 -m pemu.fpga wire --second-pin JC2` | two wires → JC1 and JC2, ground → JC5 | the same for two-wire buses: I2C, SPI (clock and one data line), PS/2, Wiegand |

Options:

- `bert --bits 10000000` checks more bits (the 95 % bound on the error rate
  is about 3 / bits when there are no errors); `--prbs 15` sends PRBS-15;
  `--clkdiv N` sets the bit rate, 50 MHz / (11 × (N + 1)). Keep N at 15
  or more on the board: the PC keeps track of Chronium's 16-bit time counter
  with its own clock, and USB delays make that unsafe when the counter
  wraps faster than every 20 ms.
- `wire --pin JC3` records another input (JC1-JC4); `--vcd signal.vcd`
  also saves the recording for PulseView or GTKWave; `--seconds 5` waits longer for the signal to start;
  `--clkdiv 49` records in 1 µs steps instead of 20 ns, for signals with
  pauses longer than 1.3 ms (slow serial, IR remotes, servo pulses).

Wiring (Pmod pins: see [section 7](#7-basys-3-pin-map); pins 5 and 11 of each
header are GND):

| Signal | Chronium pin | Pmod pin | Used by |
|--------|----------|----------|---------|
| stimulus / PRBS out | 8 (uo_out[0]) | **JB1** | `xray calibrate/ws2812/uart`, `bert --external` |
| response / PRBS in / the unknown signal | 9 (ui_in[1]) | **JC1** | the same, and `wire` |
| second wire of a bus | 10 (ui_in[2]) | **JC2** | `wire --second-pin JC2` |
| other inputs | 11, 15 (ui_in[3], ui_in[7]) | JC3, JC4 (with pull-ups) | `wire --pin JC3` / `JC4` |
| demo signal | 9 (uo_out[1]) | JB2 | `wire --demo` (also comes out here; leave it unconnected) |
| ground | | JB5, JC5 | everything with an external device |

**3.3 V signals only.** The FPGA pins are not 5 V tolerant: a 5 V signal
needs a divider (e.g. 10 kΩ / 20 kΩ) before it goes into JC1. For a
5 V WS2812 strip, drive DIN from JB1 through a 3.3 V → 5 V buffer such as
a 74AHCT125, and bring DOUT back to JC1 through a 10 kΩ / 20 kΩ divider.

What you should see (from the model; the bit count on the board will be a
little higher, because the chip keeps sending while the PC reads):

```
$ python3 -m pemu.fpga bert
BERT: PRBS-7 at 142,045 bit/s (CLKDIV 31), on-chip loopback (TX = RX = PEMU pin 8, nothing to wire)
  bits checked      1,000,064
  errors            0
  error positions   none
  events (resyncs)  none
  lost_after        -   (reports lost after this bit: too many errors between two polls)
  stuck_after       -   (the line stopped changing after this bit: wire off or dead)
  BER               0 (95 % upper bound: 3e-06)
BERT PASSED: 1,000,064 bits, 0 errors, BER < 3e-06
```

`errors` lists exactly which bits were wrong. `events` are bit slips (the
line jumped in time; the checker re-locks by itself). `lost_after` means
errors came faster than the PC could collect them, so nothing after that bit
is counted. `stuck_after` means the line stopped changing: a wire came off.
With `--external` and nothing connected it says `Nothing arrived on Pmod
JC1`.

```
$ python3 -m pemu.fpga wire --demo uart
What is this wire? Demo: engine 1 sends UART 8N1 at 115,741 baud sending 'ABCDEF...' on PEMU pin 9 ...
Protocol: UART  (score 1.00)
  baud: 1.157e+05
  std_baud: 115200
  framing: 8N1
  ...
  decoder: uart_rx
  from the recording as text: 'BCDEFGHIJKLMNOPQRS'
  live as text: 'ýWXYZ[\\]^_`abcdefghijklmnopq'
wire demo PASSED: sent uart, found UART, decoded live by uart_rx
```

The first live character may be garbage: the decoder can start in the
middle of a byte. One recording holds 127 edges, enough for about 20 bytes
of serial; the live decode keeps up with the signal for much longer.

If a command says the board was not found, check the cable (it must carry
data) and the power switch, run `python3 -m pemu.fpga ports`, and pass the
port explicitly (section 3): `--port COM4`, `--port /dev/ttyUSB1` or
`--port /dev/cu.usbserial-210183A27BA71`. If the port opens but Chronium does
not answer, the design is not loaded (load it again: section 5), or the
port is the board's other channel.

## 7. Basys 3 pin map

The other boards' pins are in the logical pin table in section 1.

Pmod pin numbers: each header has two rows of six pins. Pins 1-6 are one row
(pin 1 is marked on the board) and pins 7-12 the other, with 7 next to 1.
Pins 5 and 11 are GND, pins 6 and 12 are 3.3 V.

| Chronium pin | Chip signal | Basys 3 | FPGA pin | Notes |
|----------|-------------|---------|----------|-------|
| 0 | uio[0] | JA1 | J1 | bidirectional, pull-up; Ethernet TD+ |
| 1 | uio[1] | JA2 | L2 | bidirectional, pull-up; Ethernet TD- |
| 2 | uio[2] | JA3 | J2 | bidirectional, pull-up |
| 3 | uio[3] | JA4 | G2 | bidirectional, pull-up |
| 4 | uio[4] | JA7 | H1 | bidirectional, pull-up; I2C SDA in the demos |
| 5 | uio[5] | JA8 | K2 | bidirectional, pull-up; I2C SCL in the demos |
| 6 | uio[6] | JA9 | H2 | bidirectional, pull-up; second voice in `music --voices 2` |
| 7 | uio[7] | JA10 | G3 | bidirectional, pull-up; speaker in the music demos, the sound card's bits (`dac`) |
| 8 (out) | uo_out[0] | JB1 | A14 | output |
| 9 (out) | uo_out[1] | JB2 | A16 | output |
| 10 (out) | uo_out[2] | JB3 | B15 | output |
| 11 (out) | uo_out[3] | JB4 | B16 | output |
| 12 (out) | uo_out[4] | JB7 | A15 | output; UART TX in the demos |
| 13 (out) | uo_out[5] | JB8 | A17 | output; WS2812 data in the demos |
| 14 (out) | uo_out[6] | JB9 | C15 | output |
| 8 (in) | ui_in[0] | JXADC1 / JXADC7 | J3 / K3 | differential input (XA1_P / XA1_N); Ethernet RD+ / RD- |
| 0, 1 (copy) | uio[0], uio[1] | JXADC2 / JXADC8 | L3 / M3 | outputs, same as JA1/JA2 (released together with them); Ethernet TD+ / TD- without the 200 Ω resistors |
| 9 (in) | ui_in[1] | JC1 | K17 | input, no pull-up; USB sniffer D+ |
| 10 (in) | ui_in[2] | JC2 | M18 | input, no pull-up; USB sniffer D- |
| 11 (in) | ui_in[3] | JC3 | N17 | input, pull-up; MIDI in |
| 15 (in) | ui_in[7] | JC4 | P18 | input, pull-up |
| host CS_N, SCK, MOSI, MISO | ui_in[4..6], uo_out[7] | inside the FPGA | | driven by the UART bridge |
| | | RsRx / RsTx | B18 / A18 | USB serial, 1,000,000 baud |
| | | LED 0-7 | | actual levels of Chronium pins 0-7 |
| | | LED 8-14 | | Chronium output pins 8-14 |
| | | LED 15 | | serial activity |
| 0-7 (copy) | uio[0..7] | VGA connector | G19 … R19 | the colours (each 2-bit colour fills a 4-bit DAC) and syncs, TinyVGA order |
| | | btnC | U18 | reset |

Chronium pins 8-11 exist both as an output (JB) and as an input (JXADC/JC), as on
the chip. All signals are 3.3 V. **The Basys 3 has a 200 Ω resistor in series
with every JA, JB and JC pin** (protection; see the board schematic), but not
on JXADC.

## 8. Ethernet wiring

This section is for the Basys 3, the only supported board with a
differential input for the receive pair. On other boards, the transmit half
(Chronium pins 0 and 1, through 33 Ω resistors) works the same way.

Chronium can produce 10BASE-T Ethernet signals in firmware: the transmit pair comes
from Chronium pins 0 and 1, and the receive pair goes into the differential input
on JXADC. Pins 0 and 1 also appear on JXADC2 and JXADC8, which have no
200 Ω protection resistors, so the transmit signal is strong enough. Use
those for Ethernet, and the whole Ethernet connection is on the one JXADC
header. An Ethernet "MagJack" contains the isolation
transformer that every Ethernet port needs, so you only add a few resistors.

### Transmit (FPGA to cable)

```
  Basys 3 Pmod JXADC                                 RJ45 MagJack breakout

  JXADC2  (PEMU pin 0, FPGA L3) ─────[ 33 Ω ]──────  TD+
  JXADC8  (PEMU pin 1, FPGA M3) ─────[ 33 Ω ]──────  TD-
                                                     TCT (TX centre tap): leave unconnected
  JXADC5  (GND) ───────────────────────────────────  GND (shield)
```

The firmware drives TD+ and TD- in opposite directions, and releases both
between packets (that is the 10BASE-T idle state). With 33 Ω resistors the
signal on the cable is about ±1.5 V, a little under the standard's
2.2-2.8 V, which receivers handle easily over a normal cable. Smaller
resistors (down to 0 Ω) give a bigger signal but more current from the FPGA
pins; 33 Ω keeps them under their 16 mA setting.

The same pair is on JA1/JA2, but there the board's 200 Ω protection
resistors shrink the signal to about 0.6 V, which is marginal.

### Receive (cable to FPGA)

```
  RJ45 MagJack breakout                          Basys 3 Pmod JXADC

  RD+ ───┬───────────────────[ 470 Ω ]───────── JXADC1  (XA1_P, FPGA pin J3)
         │
      [ 49.9 Ω ]
         │
         ├──────────── bias point (~1.3 V)
         │                  │
      [ 49.9 Ω ]          100 nF
         │                  │
  RD- ───┴──────────────────┼─[ 470 Ω ]──┬───── JXADC7  (XA1_N, FPGA pin K3)
                            │              │
                           GND          [ 4.7 kΩ ]
                                           │
                                     JXADC12 (3.3 V)

  bias point:  JXADC6 (3.3 V) ──[ 2.2 kΩ ]──┬──[ 1.0 kΩ ]── JXADC5 (GND)
                                             └── bias point
```

What each part does:

- **2 x 49.9 Ω (total 100 Ω)** terminates the cable properly. FPGA's own
  internal termination cannot be used in this bank (it runs at 3.3 V).
- **The bias point** sets the middle voltage of the pair to about 1.3 V,
  where the FPGA's differential receiver works (the transformer's output
  floats otherwise). The 2.2 kΩ / 1.0 kΩ divider makes the voltage; the
  100 nF capacitor keeps it steady. The divider's lower resistor is 1.0 kΩ,
  not 1.5 kΩ, because the idle-offset current below also flows into this
  point; with 1.5 kΩ the bias would rise to about 1.6 V.
- **The idle offset** (4.7 kΩ from JXADC7, on the FPGA side of the 470 Ω,
  to 3.3 V) sends about 0.4 mA through that 470 Ω, so the FPGA's N input
  sits about 180 mV above its P input when nothing is being sent. The
  offset must be on the FPGA side: the MagJack's receive winding joins RD+
  and RD- at DC (about 1 Ω), so a resistor on RD- itself would leave only
  about 1 mV across the pair. The FPGA's differential receiver has no
  hysteresis, so without the offset the idle line would read as random
  noise. A real signal is several times bigger and overrides it.
- **Polarity matters.** The receive program has no automatic polarity
  correction. If nothing is received, swap RD+ and RD- (the laptop's
  adapter corrects its own side, so only this pair matters).
- **470 Ω in series** with each wire protects the FPGA pins. The inputs draw
  almost no current, so these do not reduce the signal.

The FPGA input is configured as `LVDS_25` with internal termination off,
which Xilinx allows in a 3.3 V bank. A 10BASE-T signal (up to about ±2.5 V
between the wires, so about 0.1-2.6 V on each pin with this bias) is larger
than LVDS but stays inside the pins' safe range.

## 9. How it works (for the curious)

The bridge inside the FPGA (`fpga/rtl/uart_spi_bridge.v`) turns serial
commands from the computer into SPI transactions on Chronium's host port, exactly
as a microcontroller would on the real chip:

| Computer sends | Bridge does | Reply |
|-----------|-------------|-------|
| `S`, length (2 bytes, high first), then that many bytes | one SPI transaction: CS low, each byte exchanged, CS high | the bytes read back |
| `R` | resets Chronium | `R` |
| `I` | nothing | `PEMU` |
| `C` | nothing | Chronium's clock in Hz, 4 bytes, high first (bitstreams from before December 2026 ignore it) |

On the Basys 3, Chronium runs at 50 MHz (a PLL makes it from the board's
100 MHz clock), the SPI clock is a tenth of Chronium's clock (5 MHz), and the
serial link runs at 1,000,000 baud. If the computer stops half way through
a transaction, the bridge gives up after half a second.

The PC side (`sw/pemu/fpga.py`) is pure Python plus pyserial, with nothing
specific to one operating system, and works with any USB-serial chip.

Files:

| File | Purpose |
|------|---------|
| `fpga/rtl/uart_spi_bridge.v` | UART-to-SPI bridge (portable Verilog) |
| `fpga/rtl/pemu_fpga_top.v` | Chronium + bridge + power-on reset (portable; `CLK_HZ`, `BAUD`) |
| `fpga/basys3/pemu_basys3.v` | Basys 3 top: clock, I/O buffers, VGA, LEDs |
| `fpga/basys3/basys3.xdc` | Basys 3 pin constraints |
| `fpga/basys3/Makefile` | Basys 3 open-source build (Yosys, nextpnr-xilinx, Project X-Ray) |
| `fpga/basys3/build_vivado.tcl` | Basys 3 Vivado build |
| `fpga/ulx3s/` | ULX3S top, `.lpf` pins, Makefile (Yosys, nextpnr-ecp5, ecppack) |
| `fpga/tangnano20k/` | Tang Nano 20K top, `.cst` pins, Makefile (Yosys, nextpnr-himbaechel, gowin_pack) |
| `fpga/test/` | simulation test: UART in, Chronium out, including the self-test |
| `sw/pemu/fpga.py` | the `python3 -m pemu.fpga` tool |

The Basys 3's open-source build runs in GitHub Actions (workflow `basys3`)
in the `regymm/openxc7` Docker image; the other boards' builds run in the
`fpga-ports` workflow with the tools from pip (section 4). To run the
Basys 3 build yourself with Docker:

```bash
docker run --rm -v "$PWD":/work -w /work/fpga/basys3 regymm/openxc7 make
```

## 10. What has been tested

- In simulation (`fpga/test`, run in CI): the bridge, the chip ID, register
  and packet-RAM read/write, reset, recovery from an abandoned
  transaction, the UART and Ethernet self-tests and UART output, all through
  the serial line.
- The Ethernet commands, against the Python model with a simulated link
  partner checking every bit (`sw/tests/test_fpga_host.py`), and the ping
  responder against a simulated laptop (`sw/tests/test_board_driver.py`).
- The `pemu.fpga` tool, against the Python model of the chip (`sw/tests`).
- The open-source tools build a bitstream in CI, and their timing estimate
  says the design runs at about 64-66 MHz, above the 50 MHz it needs (the
  Vivado script also stops if timing is not met).
- The `C` (clock) command, in simulation (`fpga/test`); port
  auto-detection with simulated Windows, macOS and Linux port lists, and
  the clock warning (`sw/tests/test_fpga_host.py`).
- **ULX3S and Tang Nano 20K: built only** (locally with the open-source
  tools from pip, and in the `fpga-ports` CI workflow): the
  bitstreams build and meet timing at their clocks (section 2), but they
  have **not been loaded onto real boards**. The pin assignments come from
  the boards' published constraint files and have not been checked with a
  meter.
- **On a real Basys 3** (2026-12-09): the reflex band and the DMX-to-WS2812
  bridge latency, timed with a XIAO RP2040 ([board-probe.md](board-probe.md)),
  and ten protocol captures decoded by `sigrok-cli`
  ([board-capture-2026-12-09/](https://github.com/jeddfadhley/protocol-emulator-asic/tree/4777d9f1/docs/board-capture-2026-12-09)). Earlier revisions
  of the design passed the self-tests and an 18,000-tick lockstep on this
  board (2026-10-11, 2026-11-22). Each lockstep program pair writes both
  program memories first, because reset does not clear the program memories.
- **On a real Basys 3 against real devices** (2026-12-09 to 2026-12-14):
  34 runs of record, 18 PASS and 16 FAIL, all published with their causes
  ([test/board](../test/board/README.md), [14 Dec lab](lab-2026-12-14.md)).
  A run of record is a run against a real device that wrote a witness folder
  and is not a diagnostic; FAILs and reruns count. 8 are from 9 to 11 Dec
  (5 PASS, 3 FAIL) and 26 from 14 Dec (13 PASS, 13 FAIL, each declared before
  it ran). On 14 Dec, 3 more starts were harness faults that wrote no witness
  folder and are not counted, and 41 off-record diagnostic runs (4 PASS,
  37 FAIL) were made to find the cause of a FAIL or to bring a test up; they
  are published and are not results.
  PS/2's result of record is a FAIL; it passed on a rerun that met the rerun
  rule only in part.
- The new instruments (`xray`, `bert`, `wire`, `demo-all`), end to end
  through the serial-link code against the Python model, with simulated
  devices on JC1 (a wire that flips chosen bits, an echoing UART, a
  serial text source) and a simulated USB link so slow that Chronium's time
  counter wraps between any two reads (`sw/tests/test_instruments.py`).
  On the board only the no-wiring modes have run.
- **Not yet tried:** Ethernet to a real laptop through an RJ45 jack (the
  signal levels), the USB sniffer (`usb-sniff`) on a real bus, UART
  output to a USB-serial adapter, WS2812 devices.
