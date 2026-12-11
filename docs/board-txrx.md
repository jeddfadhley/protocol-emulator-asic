# Real-hardware TX/RX matrix: board test tools

Host tools that run one protocol row of the TX/RX matrix on the Basys 3
with a real part on the other end. TX = Chronium drives the peer, and the
peer shows it understood; RX = the peer drives Chronium, and Chronium
decodes it. Everything here runs on a Basys 3 FPGA board with the lock
bitstream, not on silicon. The chip is frozen: these tools change no RTL and
no shipped program (`sw/programs/`); each row uses a program that already
exists.

Every command writes a witness folder (`test/board/<UTC date>-<tool>/`,
format in `sw/pemu/witness.py`): `run.json` with every raw word, the peer
record and the bitstream's SHA-256 (`--bit FILE`), `logs/log.txt`,
`logs/peer.txt` (the peer's own output, where it has one), `ledger.txt`,
`README.md` with the limits next to the measured values, and `SHA256SUMS`.
`python3 tools/check_witness.py <folder>` re-checks it. Exit status 0 = GO,
1 = NO-GO. Every tool has `--help`, `--port` (the Basys 3), `--bit`, `--out`
and `--note TEXT`.

Status: all tools are tested only on the Python model with pin models of
the peers (`sw/tests/test_board_txrx.py`, `sw/pemu/devmodels.py`). None
has run on the board yet.

## Peer firmware rule

The peer runs established firmware written by other people, flashed
unmodified at a pinned version; only build-time board and pin options are
allowed, and they are written down below as configuration. No peer firmware
is ours. Each tool records the peer in `run.json` (`peer`: board,
firmware, URL, version, licence, image SHA-256) and in the notes. Give the
flashed image with `--peer-fw-image FILE` (hashed) or `--peer-fw-sha HEX`;
without it the run still works, and its notes say the image is not tied to
the run. `--peer-board`, `--peer-fw`, `--peer-fw-url`, `--peer-fw-version`
override the defaults.

The host code that sends, logs and compares (these tools) is ours. It never
drives the wire on the peer's side. The optional sigrok capture is the
independent third record: record the run with sigrok-pico on a second
RP2040 (or any sigrok device) and pass `--capture FILE.sr --capture-P
"spi:clk=D0:mosi=D1:miso=D2:cs=D3"` (your channel names). For SPI
(controller role) and CAN the tool knows what the wire must carry and
judges the decode (classes `spi=mosi-data`, `can=id/dlc/data`); for the
other rows the capture and its decode are kept as a record only.

### Peers (minimum kit: one STM32F103 "Blue Pill", two 3.3 V CAN transceivers, the XIAO RP2040, the Mac)

| Row | Peer | Firmware, pinned (unmodified) | Licence | Configuration (not code) |
|---|---|---|---|---|
| SWD | Blue Pill's own SW-DP | any; the debug port does not depend on it | n/a | none |
| SWD (alternative) | Raspberry Pi Pico's RP2040, multidrop | any | n/a | none |
| JTAG | Blue Pill's TAP chain (Cortex-M3 JTAG-DP + boundary scan) | any; hold BOOT0 = 1 and reset so the firmware cannot turn JTAG off | n/a | BOOT0 jumper to 1 |
| CAN | Blue Pill's bxCAN through an SN65HVD230-type transceiver | `pazi88/STM32_CAN` example `Read` @ `3fe2247` (12 Jun 2025) on STM32duino `Arduino_Core_STM32` 3.1.0 | GPL-3.0 (library) | CAN1 on PA11/PA12 (`DEF`), 500 kbit/s, frames printed on `Serial` at 115200; build flag `-DHAL_CAN_MODULE_ENABLED` (the example's own `hal_conf_extra.h`); USB support "None" |
| CAN (alternative) | Pico with Klipper v0.14.0 @ `c9559fa` USB to CAN bus bridge (can2040 v1.7.0 @ `90515f5`) | as named | GPL-3.0 | `make menuconfig`: RP2040, USB to CAN bridge, CAN pins, bit rate; logged with Linux `candump` |
| PS/2 | Blue Pill as a keyboard | `Harvie/ps2dev` v0.0.4 @ `15cb56c`, example `ps2_keyboard` (types `1` once a second, answers ED, FF, F2) | MIT | `PS2dev keyboard(3, 2)`: Arduino pin 3 = PB6 = CLK, pin 2 = PB7 = DATA on the STM32duino Blue Pill variant. The library says `architectures=avr`: it builds for STM32 with a warning; check it on the bench |
| PS/2 (alternative) | Pico relaying a real USB keyboard | `No0ne/ps2x2pico` 2.1 (release UF2) | MIT | data GP11, clock GP12 |
| PS/2 (bridge variant) | the Basys 3's own USB HID host relaying a USB keyboard | Digilent's PIC24 firmware, as shipped on the board | n/a | none; needs the PS/2 bridge variant bitstream (below), not the lock bitstream |
| SPI | Pico (PL022) | `raspberrypi/pico-examples` `spi/spi_master_slave/spi_slave` and `spi_master`, tag `sdk-2.3.1` @ `0d62f75` | BSD-3-Clause | `PICO_BOARD=pico`; GP16 RX, GP17 CSn, GP18 SCK, GP19 TX; 1 MHz |
| UART RX rerun | the XIAO RP2040 | `raspberrypi/debugprobe` `debugprobe-v2.3.1`, `debugprobe_on_pico.uf2` | MIT | none: UART TX is GP4 = XIAO D9 |
| Ethernet (real port) | a computer's Ethernet port (Mac USB adapter, Pi, laptop) | its own OS stack, `ping`, `tcpdump`/Wireshark | n/a | IP 192.168.7.1/24 |

Gaps found in the quick check (11 Dec 2026), stated rather than papered
over:

- **SPI on the Blue Pill**: the STM32duino SPI library has only controller
  examples for specific chips (`BarometricPressureSensor`,
  `DigitalPotControl`) and no peripheral example; libopencm3-examples has
  SPI examples only for the Lisa/M board. So the SPI row uses a £4 Pico with
  Raspberry Pi's own examples, or a borrowed W25Q flash with `pemu.w25q`.
- **CAN receive with the Blue Pill**: the stock `Write` example sends a
  fixed set that includes an extended-ID frame, which `can_rx` (standard
  frames only) does not decode. `can_peer rx` therefore needs a peer that
  sends chosen frames: `cansend` on Linux through the Klipper bridge, or any
  gs_usb/slcan adapter through python-can (`--peer-can gs_usb:0`).
- **CAN log on the Mac**: the F103 cannot use USB and bxCAN together (they
  share 512 bytes of packet memory), so `Read` prints on USART1 (PA9). The
  XIAO's debugprobe UART receives on GP5, which the XIAO does not bring
  out. Use a USB-serial adapter (CP2102/FT232, 3.3 V) on PA9, or build
  debugprobe with its UART on GP0/GP1 (D6/D7): a pin setting in its board
  configuration, nothing else.

### Programming the Blue Pill with the XIAO (debugprobe)

1. Flash `debugprobe_on_pico.uf2` (debugprobe-v2.3.1) onto the XIAO: hold
   BOOT, plug it in, copy the file to the RPI-RP2 drive. It becomes a
   CMSIS-DAP probe: SWCLK = GP2 (XIAO D8), SWDIO = GP3 (XIAO D10).
2. Wire XIAO D8 -> Blue Pill SWCLK (PA14), D10 <-> SWDIO (PA13), GND <-> GND.
   Power the Blue Pill from its own USB (or the XIAO's 3V3 pin to the Blue
   Pill's 3.3 pin, not both).
3. Build the example unmodified, for example
   `arduino-cli compile --fqbn STMicroelectronics:stm32:GenF1:pnum=BLUEPILL_F103C8 --output-dir build <example folder>`.
4. Flash and verify: `openocd -f interface/cmsis-dap.cfg -f target/stm32f1x.cfg -c "program build/<name>.elf verify reset exit"`
   (a clone that reports another DP ID: add `-c "set CPUTAPID 0"` before
   the target file), or `pyocd flash -t stm32f103c8 build/<name>.hex`.
   Record `shasum -a 256 build/<name>.bin` and pass it as `--peer-fw-sha`.
5. Afterwards flash sigrok-pico back onto the XIAO if it is the capture
   device for the next rows.

Clones: many Blue Pills carry CKS32, GD32 or APM32 chips with other
IDCODE/DPIDR values. The SWD and JTAG tools judge the ARM-defined
structure, record what they read, and check exact values only with
`--expect`. Photograph the chip marking with every run.

## Rows

Pins: Chronium pins 0-7 are Pmod JA1-4, JA7-10 (two-way, 200 Ohm series,
weak pull-ups); output pins 8-14 are JB1-4, JB7-9; input pins 9, 10, 11, 15
are JC1-JC4 (JC1, JC2 without pull-up). JA5/JB5/JC5 = GND, JA6 = 3.3 V. All
levels 3.3 V.

### SWD: `pemu.swd_target` (Blue Pill), `pemu.swd_rp2040` (RP2040)

Wiring: JA8 (pin 5) -> SWCLK, JA7 (pin 4) <-> SWDIO, JA5 -> GND. Program
`swd.pasm`; the host builds every packet (`sw/pemu/swdhost.py`).

```
cd sw
python3 -m pemu.swd_target --bit pemu_basys3.bit --peer-fw-sha <sha>   # STM32: JTAG-to-SWD, DPIDR, DBGMCU_IDCODE
python3 -m pemu.swd_target --expect 0x1BA01477 --expect-devid 0x410   # genuine STM32F103C8 only
python3 -m pemu.swd_rp2040 --bit pemu_basys3.bit                       # RP2040 multidrop
```

- STM32 (single drop, SWJ-DP): line reset, 0xE79E, line reset (ADIv5.2
  B5.2.2), DPIDR; then power-up in CTRL/STAT, MEM-AP IDR, and
  DBGMCU_IDCODE at 0xE0042000 (RM0008 31.6.1: DEV_ID 0x410 for the
  medium-density F103). GO = DPIDR has the ARM structure (RAO 1, DESIGNER
  0x23B, ADIv5.2 B2.2.5) and the MEM-AP read returned a non-zero DEV_ID;
  `--expect`/`--expect-devid` add exact checks. 0x1BA01477 is the genuine
  part's SW-DP; clones differ.
- RP2040 (multidrop): SWD-to-dormant, dormant-to-SWD (selection alert,
  activation code 0x1A; ADIv5.2 B5.3.4, OpenOCD `src/jtag/swd.h`), line
  reset, TARGETSEL 0x01002927 (core 0, RP2040 datasheet 2.3.4; no DP drives
  the ACK), DPIDR; TARGETID (DP bank 2) and DLPIDR (bank 3); a control
  TARGETSEL with instance 7 must get no answer; core 1 (0x11002927); then
  the bootrom word at 0x10 ('M', 'u', 0x01 and the version byte; RP2040
  datasheet 2.8, pico-sdk `rp2040_rom_version()`). GO = both cores
  answer, DPIDR ARM DPv2, TARGETID[27:0] = 0x1002927, the control is
  silent, the bootrom magic reads back. The exact DPIDR 0x0BC12477 is the
  value OpenOCD reports for the RP2040; the datasheet does not print it, so
  it is shown, not judged (`--expect 0x0BC12477` judges it).
- May say: "Read the debug port ID (and DBGMCU_IDCODE / a bootrom word) of
  a real STM32 / RP2040 over SWD." May not say: "a debug probe", "flashes or
  debugs firmware".

### JTAG: `pemu.jtag_target`

Wiring: JB1 (pin 8) -> TCK (Blue Pill PA14), JB2 (pin 9) -> TMS (PA13),
JB3 (pin 10) -> TDI (PA15), JC1 (input pin 9) <- TDO (PB3) with 10 kOhm
to 3.3 V, JB5 -> GND. NJTRST (PB4) unconnected (internal pull-up). BOOT0 = 1.

```
python3 -m pemu.jtag_target --bit pemu_basys3.bit --note "chip marking: STM32F103C8T6 ..."
python3 -m pemu.jtag_target --expect 0x3BA00477 --expect 0x16410041    # genuine STM32F103
```

Test-Logic-Reset, DR scan of the chain (IDCODE or one 0 bit per TAP), IR
scan of 64 ones (all TAPs to BYPASS; the capture ends in 01), BYPASS shift of
a seeded pattern (one bit of delay per TAP). GO = at least one TAP, every
IDCODE well formed (LSB 1, JEDEC id not 0 or 0x7F), IR capture ...01,
BYPASS delay = number of TAPs, and every `--expect` found. A genuine
STM32F103 shows two TAPs: the Cortex-M3 JTAG-DP 0x3BA00477 and the boundary
scan TAP 0x16410041 or 0x06410041 (RM0008 debug chapter, ST's BSDL files).
Cross-check once with openFPGALoader `--detect` or OpenOCD if a probe is at
hand. May say: "Read the IDCODEs of a real <part> and checked BYPASS." May
not say: "boundary scan test", "a JTAG debugger".

### SPI both ways: `pemu.spi_rp2040` (needs a Pico)

| Role | Pico firmware | Wiring |
|---|---|---|
| `controller` (Chronium `spi_master.pasm`, mode 0) | `spi_slave` | JA1 SCK -> GP18, JA2 MOSI -> GP16, JA3 MISO <- GP19, JA4 CS -> GP17, GND |
| `device` (Chronium `spi_device.pasm`) | `spi_master` | GP18 -> JC2 (pin 10), GP19 -> JC1 (pin 9), GP17 -> JC3 (pin 11), GP16 <- JA1 (pin 0), GND |

```
python3 -m pemu.spi_rp2040 controller --rates 250,1000,3125 --pages 3 --peer-port /dev/cu.usbmodemXXXX
python3 -m pemu.spi_rp2040 device --pages 3 --peer-port /dev/cu.usbmodemXXXX
```

- controller: per SCK rate, pages of 256 seeded random bytes, one byte per
  CS pulse (the PL022 in mode 0 needs CSn high between bytes). The Pico
  prints every page it received ("read page N from the MOSI line"); the
  tool waits for that printout before the next page and compares it with
  what it sent. Chronium reads the Pico's fixed reply ~i on MISO. GO = 0
  byte errors both ways at every rate. The SCK is the program's divider
  (not measured; the PL022 slave allows up to clk_peri/12).
- device: the stock master sends 0..255 at 1 MHz every 10 s and prints
  what it read on MISO. Chronium stores each page by DMA; it answers with
  two seeded bytes from its TX FIFO and then its idle byte (seeded per
  page). Only two: the engine's one DMA channel carries the received bytes,
  and `spi_device` pulls a reply byte both after each byte and when CSn
  falls, so with CSn pulsed per byte every second FIFO byte is skipped (the
  host fills [r0, pad, r1, pad]; the model shows exactly this). GO = the
  256 received bytes are 0..255 and the Pico read r0, r1, then the idle
  byte 254 times. 1 MHz only (the stock firmware's rate).
- May say: "An RP2040's hardware SPI (Raspberry Pi pico-examples, unmodified)
  exchanged N bytes with Chronium, 0 errors, at <rates>." May not say:
  "an off-the-shelf SPI chip", any rate not run.

### CAN: `pemu.can_peer`

Wiring (transceiver bus, the default `--bus transceiver`): JA7 (pin 4,
push-pull, recessive = high) -> transceiver A D/TXD; transceiver A R/RXD ->
JC3 (input pin 11); A's 3.3 V and GND from JA6/JA5. Blue Pill PA12
(CAN_TX) -> transceiver B D; B R -> PA11 (CAN_RX); B from the Blue Pill's
3.3 V. CANH-CANH and CANL-CANL as a twisted pair, 120 Ohm at each end (most
SN65HVD230 boards carry one: two boards give the right 60 Ohm; check with a
meter, power off). Blue Pill PA9 (USART1 TX) -> a 3.3 V USB-serial adapter
RX (see the gaps above). Only 3.3 V transceivers (SN65HVD230, TJA1051T/3,
MCP2562 with VIO at 3.3 V): never TJA1050/MCP2551 boards (5 V).

`--bus logic-level` (no transceivers): JA7 -> Schottky diode (cathode to
JA7) -> bus node; the peer's CAN_TX the same way; bus node -> JC3 and the
peer's CAN_RX; 4.7 kOhm from the bus node to 3.3 V. This is the wired-AND
method of Siemens application note AP2921, for two nodes and short wires.
It is off-spec: outside ISO 11898-2 for any controller and not supported by
can2040 upstream (its docs require a transceiver); the witness says so.

```
python3 -m pemu.can_peer tx --frames 20 --peer-serial /dev/cu.usbserial-XXXX     # Blue Pill Read example
python3 -m pemu.can_peer tx --rate 1000000 --peer-log candump.log --peer-fw "Klipper ..."   # Linux candump
python3 -m pemu.can_peer rx --peer-can gs_usb:0 --rate 500000                     # the peer sends (python-can)
python3 -m pemu.can_peer rx                                                       # writes can-rx-frames.sh for cansend
```

- tx: `can_tx.pasm` sends seeded random standard data frames (CRC and bit
  stuffing computed by the host, `pemu.can.tx_words`; the engine plays the
  bits, watches the bus for arbitration and reads the ACK slot). GO =
  Chronium saw every ACK slot dominant, and the peer's log lists every
  frame once, in order, with the same ID and data. The stock `Read`
  example runs at 500 kbit/s.
- rx: `can_rx.pasm` decodes, checks the CRC and drives the ACK slot; frames
  go to the packet RAM by DMA. A sender repeats a frame nobody ACKs, and
  Chronium is the only other node, so GO = each frame decoded exactly once
  in order with no error reported: the peer's controller saw Chronium's ACK.
- May say: "Frames ACKed and logged by a real CAN controller (STM32 bxCAN)
  through transceivers; Chronium decoded and ACKed N frames from it", with
  the rate. Note that the host computes CRC and stuffing for transmit. May
  not say: "error frames, CAN FD, extended IDs" (not run); for the
  logic-level bus, add "transceiver-less, off-spec bench bus".

### PS/2: `pemu.ps2_peer`

Wiring: JA3 (pin 2) <-> DATA (Blue Pill PB7), JA4 (pin 3) <-> CLK (PB6),
each with 4.7 kOhm to 3.3 V (JA6), GND. Both open drain. A real 5 V keyboard
needs a BSS138-type level shifter; never 5 V on the Basys 3.

```
python3 -m pemu.ps2_peer --seconds 6 --leds 0x02 --ask-leds        # Blue Pill, ps2dev example
python3 -m pemu.ps2_peer --text chronium --seconds 15               # a real keyboard / ps2x2pico: type it
```

`ps2_host.pasm` (1 us ticks); received frames go to the packet RAM by DMA.
Listen: with the ps2dev example every code must be the `1` key (16, F0 16);
with `--text` the make codes (set 2) must spell the word, each released.
Then 0xED + LED byte (line ACK, 0xFA each), 0xFF (ACK, 0xFA, 0xAA), 0xF2
(ACK, 0xFA, 0xAB, 0x83). GO = all of it, no parity or framing error.
May say: "Scan codes from a PS/2 keyboard emulated by an STM32 running the
ps2dev library (unmodified); it obeyed the LED, reset and identify
commands" (or "a real keyboard through a level shifter"). May not say:
"5 V tolerant", "a real keyboard" for the emulator.

### PS/2 through the Basys 3's USB HID host: `pemu.ps2_bridge`

A USB keyboard through the Basys 3's PS/2 bridge (Digilent PIC24 firmware).
The Basys 3's USB-A port is served by a PIC24 that presents a USB keyboard
to the FPGA as a PS/2 device on PS2Clk (C17) and PS2Data (B17); both lines
are open collector (Basys 3 Reference Manual, USB HID Host section and
6.2 Keyboard; pins from Digilent's `Basys-3-Master.xdc`, block
"USB HID (PS/2)"). The PIC24 firmware has no hub support, so plug the
keyboard in directly, not a keyboard+mouse combo.

This row needs a separate bitstream: the **PS/2 bridge variant**, not the
lock bitstream. `fpga/basys3/pemu_basys3_ps2.v` with
`fpga/basys3/basys3_ps2.xdc` (`make PROJECT=pemu_basys3_ps2
XDC=basys3_ps2.xdc`, or the `basys3` workflow run by hand with inputs
`project=pemu_basys3_ps2`, `xdc=basys3_ps2.xdc`) connects Chronium pin 2
(DATA) to PS2Data and pin 3 (CLK) to PS2Clk, driven open drain (0 or
released, FPGA pull-ups on), as JA is. JA3/JA4 then no longer reach the
chip; they become open-drain monitors of the two lines for a logic
analyser. The chip RTL and the standard build are unchanged. Swap back to
the lock bitstream for every other row.

Built 11 Dec 2026 from commit `53a18371` (openXC7 flow of
`fpga/basys3/Makefile`, `regymm/openxc7` container; nextpnr estimate
63.35 MHz, PASS at 50 MHz): `pemu_basys3_ps2.bit`, SHA-256
`431393a4105ee15507a35f57a1baa95f9ab8856981b759f666566bde92975e46`.
Not yet run on the board.

Wiring: none. Keyboard in the USB-A port, Basys 3 on the Mac's USB.

```
python3 -m pemu.ps2_bridge --bit pemu_basys3_ps2.bit      # loads it with openFPGALoader (--no-load if already loaded)
```

The tool asks for the keyboard's make and model (`--keyboard` to give it on
the command line), then: type `chronium` (`--text`) within 15 s
(`--seconds`) and press Enter; the make codes (set 2) must spell it, each
released. Then the host-to-keyboard commands from the manual's Table 3:
0xED + 0x04 (Caps Lock on; line ACK and 0xFA for each byte), and the tool
asks whether the Caps Lock LED lit (y/n, recorded); 0xED + 0x00 (off);
0xEE (echo: 0xEE back); 0xFF (reset: 0xFA, then 0xAA). GO = all of it, no
parity or framing error, LED answer `y`, and the `.bit` is the recorded
variant build (its SHA-256 is in `sw/pemu/ps2_bridge.py`). `run.json`
records `bitstream_variant`: "basys-ps2-bridge variant (NOT the lock
bitstream)", the peer ("Digilent Basys 3 PIC24 USB-HID bridge, factory
firmware") and the keyboard model typed by the owner.

May say: "Chronium's PS/2 host read scan codes from a USB keyboard through
the Basys 3's PS/2 bridge (Digilent PIC24 firmware); the bridge answered
its echo and reset commands and the keyboard's Caps Lock LED followed its
LED command; FPGA wrapper variant, chip unchanged." May not say: "a PS/2
keyboard", "the lock bitstream", or anything about the PIC24's timing being
like a real keyboard's (the replies come from the PIC24, not the keyboard).

### UART RX rerun: `pemu.uart_debugprobe`

The 9 Dec reverse run, [test/board/2026-12-09-xiao-uart-hw-reverse](../test/board/2026-12-09-xiao-uart-hw-reverse/README.md),
has verdict FAIL (stray bytes before one block at 1,562,500 Bd in a warm
run; three cold runs clean). It stays published and linked. It used
`sw/xiao/uart_hw.py`, a script of ours. The rerun uses Raspberry Pi's
debugprobe firmware, unmodified, on the same XIAO and the same wire: UART TX
GP4 = D9 -> JC1 (input pin 9), GND. Its TX idles high whenever the firmware
runs, so the input no longer floats between blocks. The receive side is the
same as before (`uart_rx.pasm`, RX DMA, FLUSH at setup, stray bytes counted
and NO-GO).

`python3 -m pemu.xiao_uart --hw --direction reverse` now defaults to
`--rx-pin 9` (JC1, as the 9 Dec runs used; an older note said 8) and takes
`--note`.

```
python3 -m pemu.uart_debugprobe --uart /dev/cu.usbmodemXXXX3 --bit pemu_basys3.bit   # 1 MiB at 3 rates
```

The probe shows two serial ports; the UART bridge is usually the second.
GO = every rate: every byte equal, no framing flag, RX overflow, short block
or stray byte. May say: "Clean rerun with Raspberry Pi debugprobe v2.3.1
as the sender", next to a link to the FAIL folder. May not say: anything
that hides the earlier FAIL.

### Ethernet into a real port: `pemu.eth_port`

Wiring: docs/fpga.md section 8 (MagJack on JXADC: TD+/TD- from JXADC2/8
through 33 Ohm; RD+/RD- into JXADC1/7 with 2 x 49.9 Ohm termination,
470 Ohm series, the 2.2 k/1.0 k bias with 100 nF, and the 4.7 kOhm idle
offset). On the computer: 10 Mbit/s half duplex if it can be set, IP
192.168.7.1/24, `sudo tcpdump -i <if> -w eth.pcap`, then
`ping -c 20 192.168.7.2 > ping.txt`.

```
python3 -m pemu.eth_port --seconds 90 --ping-log ping.txt --pcap eth.pcap \
    --peer-os "macOS 14.5" --peer-nic "<adapter model>" --amplitude-v 1.5 --link-led on
```

Chronium answers ARP and ping (`eth_rx`/`eth_tx`, the `eth-serve` path).
GO = the computer's ping reports N of N, its capture (classic pcap; the
file and its SHA-256 go into the witness) holds at least N echo replies
from 192.168.7.2, and every echo request Chronium received with a good FCS
was answered. May say: "Ping answered through a real computer's Ethernet
port at 10 Mbit/s half duplex, ±1.5 V measured amplitude." May not say:
"standards-compliant 10BASE-T" (IEEE 802.3 clause 14 asks 2.2-2.8 V),
100 Mbit/s. The receive side is the FPGA's LVDS_25 differential input with
an external bias, not a 10BASE-T receiver.

## Every PASS

A witness folder, a photo of the peer's chip marking, the peer's image
SHA-256, and the weak point written next to the result (the rows' "may not
say" lines above).
