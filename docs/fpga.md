# Running PEMU on a Basys 3 FPGA board

This guide puts the PEMU chip design onto a **Digilent Basys 3** FPGA board,
so you can use it before (or without) real silicon. It is the same design that
goes on the chip, unchanged; the FPGA just adds a small adapter so your Mac can
talk to it over the board's USB cable.

```
  Mac ──USB cable──► Basys 3: USB-serial ──► UART-to-SPI bridge ──► PEMU (the chip design)
                                                                     │
                                         Pmod headers JA, JB, JC ◄───┘  (PEMU's pins)
```

No programming is needed to follow this guide: you copy and paste a few
commands.

## 1. What you need

- A **Digilent Basys 3** board (Artix-7 xc7a35t).
- A **micro-USB cable** (data, not charge-only). It powers the board and
  carries both the programming link and the serial link.
- A Mac (Linux works too) with Python 3.

Optional, for experiments:

- Jumper wires (female-to-female for the Pmod headers).
- A USB-serial adapter (any 3.3 V one) to see PEMU's UART output.
- For Ethernet: an **RJ45 MagJack breakout** (an RJ45 socket with built-in
  transformer, e.g. a HanRun HR911105A breakout board), two 33 Ω resistors,
  two 49.9 Ω (or 51 Ω) resistors, two 470 Ω resistors, two 2.2 kΩ and one
  1.5 kΩ resistor, a 100 nF capacitor and jumper wires. Transmit only (the
  laptop sees the packets in Wireshark) needs just the jack and the two 33 Ω
  resistors. See [section 7](#7-ethernet-wiring).

## 2. Install the tools (once)

Open the **Terminal** app and paste:

```bash
brew install openfpgaloader     # loads designs onto the FPGA (needs Homebrew: https://brew.sh)
pip3 install pyserial           # lets Python talk to the board's serial port
```

You also need a copy of this repository (on GitHub: **Code → Download ZIP**,
then unzip it, or `git clone`).

## 3. Get the FPGA design file (the "bitstream")

The design file is called `pemu_basys3.bit`. GitHub builds it automatically
with open-source tools every time the code changes.

1. On the repository's GitHub page, click **Actions**, then the **basys3**
   workflow on the left.
2. Click the most recent run with a green tick.
3. Under **Artifacts** at the bottom, download **pemu_basys3**. It is a zip
   file; unzip it to get `pemu_basys3.bit`.

(With the GitHub command-line tool this is one command:
`gh run download --repo jeddfadhley/protocol-emulator-asic -n pemu_basys3`.)

**Alternatively, build it with Vivado** (Xilinx's free tools, Windows or
Linux only): in `fpga/basys3/` run
`vivado -mode batch -source build_vivado.tcl`. Vivado also checks the design's
timing exactly, which the open-source tools can only estimate.

## 4. Load the design onto the board

1. Plug the board into your Mac with the micro-USB cable (the port marked
   PROG/UART) and switch it on (the power switch next to the USB port).
2. In Terminal, go to the folder with `pemu_basys3.bit` and run:

```bash
openFPGALoader -b basys3 pemu_basys3.bit
```

This loads the design into the FPGA's working memory. It takes about a
second, and is forgotten when the board is switched off.

To make it permanent, write it to the board's flash memory instead:

```bash
openFPGALoader -b basys3 -f pemu_basys3.bit
```

Then move the programming-mode jumper **JP1** to **QSPI**, and the board
loads PEMU by itself at every power-up.

When the design is running, LED 15 (far left) blinks whenever the Mac talks
to PEMU, and LEDs 0-7 show the level of PEMU pins 0-7 on header JA. With
nothing plugged in those eight LEDs are lit, because the pins have pull-up
resistors. The centre button (**btnC**) resets PEMU.

## 5. Talk to PEMU

In Terminal, go to the `sw` folder of the repository:

```bash
cd path/to/repository/sw
python3 -m pemu.fpga check
```

You should see `PEMU found: chip ID 0x5045, version 4` (an older bitstream
shows a lower version). Then run the self-test:

```bash
python3 -m pemu.fpga selftest
```

It prints `PEMU self-test PASSED`: one of PEMU's two engines sends serial
(UART) data, the other receives it through an internal loopback, and the bytes
come back intact. No wiring is needed.

### The first hour with the board

One command runs every check that needs no wiring, one after the other,
and prints one line for each. It is safe with nothing plugged into the Pmod
headers.

```bash
python3 -m pemu.fpga demo-all
```

You should see something like this (from the Python model of the chip:
the board has not run it yet, so the times and bit counts will differ):

```
PEMU on the Basys 3: the no-wiring checks (nothing needs to be plugged in)
  PASS  chip ID                       0.0 s  PEMU found: chip ID 0x5045, version 4
  PASS  UART self-test                0.2 s  PEMU self-test PASSED
  PASS  lockstep with the model       4.5 s  PEMU lockstep PASSED: 240 ticks, every register equal to the model
  PASS  record/replay self-test       0.5 s  PEMU record/replay self-test PASSED (24 edges, every interval exact)
  PASS  timing X-ray of uart_rx       1.6 s  PEMU uart_rx at CLKDIV 9 (625,000 baud): 8 shots, 95 cells of the glit
  PASS  BERT, on-chip loopback        4.0 s  BERT PASSED: 100,032 bits, 0 errors, BER < 3e-05
  PASS  What is this wire? (demo)     3.7 s  wire demo PASSED: sent uart, found UART, decoded live by uart_rx
ALL 7 PASSED: the board and PEMU work.
```

| Check | What it shows |
|-------|---------------|
| chip ID | the Mac can talk to PEMU over USB |
| UART self-test | one engine sends serial bytes, the other receives them |
| lockstep with the model | 4 short programs, run one tick at a time on the board and on the Python model, every register equal (the full check is `lockstep`, about 5 minutes) |
| record/replay self-test | a signal recorded, replayed and recorded again, exact to the clock |
| timing X-ray of uart_rx | PEMU measures its own UART receiver with glitches and compares it with the prediction from its program |
| BERT, on-chip loopback | 100,000 pseudo-random bits sent and checked bit by bit |
| What is this wire? (demo) | one engine sends a UART signal, the other records it, names it "UART 115200 baud" and decodes it |

If a line says **FAIL**, the last lines of that check's output are printed
under it, and the other checks still run. Run that check on its own (the
commands are in the tables below) to see everything, or add `--verbose` to
`demo-all` to see every check's full output.

Other commands:

| Command | What it does |
|---------|--------------|
| `python3 -m pemu.fpga ports` | lists serial ports; the Basys 3 one is marked |
| `python3 -m pemu.fpga check` | reads PEMU's chip ID |
| `python3 -m pemu.fpga selftest` | on-chip UART loopback test |
| `python3 -m pemu.fpga uart "Hello\r\n"` | PEMU sends the text as 115200-baud serial out of **Pmod JB7** (PEMU pin 12). Connect JB7 to a USB-serial adapter's RX and a GND pin (JB5 or JB11) to its GND to see it. |
| `python3 -m pemu.fpga peek 0x65` | reads a PEMU register (`peek ADDR COUNT` reads several) |
| `python3 -m pemu.fpga poke 0x63 0x0055` | writes a register. This example sets PIN_OUT; follow it with `poke 0x64 0x00ff` (PIN_OE: pins 0-7 become outputs) and LEDs 1, 3, 5 and 7 go dark. |

The register map is in [isa.md](isa.md#register-map).

Ethernet commands:

| Command | What it does |
|---------|--------------|
| `python3 -m pemu.fpga usb-selftest` | engine 0 sends USB low-speed packets from the packet RAM, engine 1 records and decodes them, inside the chip; no wiring needed |
| `python3 -m pemu.fpga eth-selftest` | sends a 10BASE-T frame from engine 0 to engine 1 inside the chip; no wiring needed |
| `python3 -m pemu.fpga lockstep` | runs random programs (and directed ones for skip, wake and add) on the board and on the Python model, one tick at a time, and compares every engine register, the pins and the flags after each tick. About 5 minutes; `--seed N` for other programs |
| `python3 -m pemu.fpga eth-send "hello"` | broadcasts a UDP packet (port 7777, from 192.168.7.2). Add `--count 10` to send several, one per second. Watch them arrive in Wireshark on the laptop. |
| `python3 -m pemu.fpga eth-serve` | PEMU becomes 192.168.7.2 and answers ARP, ping and UDP echo (port 7). Every received frame is printed. Ctrl-C stops it. |

### Pictures, music and MIDI

| Command | What it does |
|---------|--------------|
| `python3 -m pemu.fpga vga` | a 640×480 picture on the Basys 3's **VGA port**: plug in any monitor. With no text it shows the PEMU emu. Give your own text: `vga "HI" "THERE"` (one big word of up to 5 letters, then up to two lines of 10), or `vga --emu "HI" "MUM"` to keep the emu (up to 3 lines of 5) |
| `python3 -m pemu.fpga music` | PEMU plays Ode to Joy on a speaker on **Pmod JA10** (PEMU pin 7). The whole tune is in the packet RAM, and the PC does nothing once it starts. `--bpm 90` plays it slower |
| `python3 -m pemu.fpga midi` | a MIDI synthesizer: play a MIDI keyboard into **Pmod JC3** (PEMU pin 11) and PEMU plays the notes on the speaker, over the whole piano. Hold several keys for a chiptune chord (the notes take turns, 25 ms each; `--arp-ms 40` slows them). Ctrl-C stops it |

**VGA**: nothing to wire; the board's VGA connector is driven from PEMU pins
0-7. The same signals are on Pmod JA in the order of the Tiny Tapeout VGA
Pmod (JA1 red, JA2 green, JA3 blue, JA4 vsync, JA7-JA9 the low colour bits,
JA10 hsync), which is how the real chip would drive a monitor.

**Speaker**: a small 8 Ω speaker or a piezo buzzer between JA10 and GND (JA11),
with a 100 Ω resistor in series (the board's own 200 Ω resistor is also in
the path, so it is quiet but safe). For headphones, add a 1 kΩ resistor and
a 10 µF capacitor in series and keep the volume down.

**MIDI in**: a MIDI keyboard with a round 5-pin DIN **MIDI OUT** socket, and
the standard opto-isolated input: a 6N138 optocoupler, a 220 Ω resistor in
series with its LED (DIN pins 4 and 5), a 1N4148 diode across the LED, and
a 470 Ω pull-up from its output to 3.3 V. Its output goes to JC3. MIDI
breakout boards with this circuit cost a few pounds. Keyboards with only a
USB socket need a computer in between, so they will not work directly.

### Learn a TV remote

`python3 -m pemu.fpga ir-learn` turns PEMU into a learning remote. Engine 0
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
JC2**, and **GND (black) to JC5**. PEMU only listens; the keyboard keeps
working normally. `--all` also shows the polling traffic (IN, NAK, ACK)
that the computer exchanges with the keyboard every 10 ms.

### Ping the chip

1. Wire the RJ45 jack as in [section 7](#7-ethernet-wiring) and connect it to
   the laptop with an Ethernet cable (a USB-Ethernet adapter is fine).
2. Give the laptop's Ethernet port a fixed address. On a Mac: System
   Settings → Network → (the adapter) → Details → TCP/IP → Configure IPv4:
   Manually, IP address `192.168.7.1`, subnet mask `255.255.255.0`.
3. Run `python3 -m pemu.fpga eth-serve`. Within a second the adapter should
   show a link (10 Mbit/s, half duplex): PEMU is sending link pulses.
4. In another terminal: `ping 192.168.7.2`. Each ping shows up in the
   `eth-serve` window as `rx ... ICMP -> reply`, and `ping` prints the reply.

The reply path is: Ethernet → PEMU's `eth_rx` program → packet RAM → USB
serial → the Python code on the laptop, which builds the reply → back
through the packet RAM → `eth_tx` → Ethernet. Expect ping times of roughly
50-80 ms. Almost all of that is the USB serial chip, which holds small
replies for up to 16 ms; on the wire a frame takes about 0.1 ms.

### New instruments: X-ray, BERT and "What is this wire?"

These were written after the chip was frozen (firmware and PC software
only). Every one has a no-wiring mode, and each has been run through the
same serial-link code against the Python model of the chip
(`sw/tests/test_instruments.py`), but **not yet on the board**.

| Command | Wiring | What it does |
|---------|--------|--------------|
| `python3 -m pemu.fpga xray self` | none | PEMU X-rays its own UART receiver: it sends itself bytes with glitches and timing errors and checks every result against the prediction from the program. Ends with `0 shots differ`. `--quick` does a quarter of the map |
| `python3 -m pemu.fpga xray calibrate` | a wire **JB1 → JC1** | measures the delay from PEMU's output pin back to its input, in clocks (used by `xray ws2812`) |
| `python3 -m pemu.fpga xray ws2812` | JB1 → the first LED's DIN, its DOUT → JC1 (see below) | measures how a WS2812-type LED reads its data: the 0/1 threshold, its internal oscillator, its reset time, and which LED family it looks like |
| `python3 -m pemu.fpga xray uart --baud 115200` | JB1 → the device's RX, its TX → JC1, GND to JB5 | how another chip's UART receiver is built (oversampling, sample point, voting, clock error). The device must echo every byte back |
| `python3 -m pemu.fpga bert` | none | bit-error-rate test: PEMU sends a pseudo-random bit sequence (PRBS-7) and checks every bit it gets back through the on-chip loopback. 1,000,000 bits at 142 kbit/s by default (about 10 s) |
| `python3 -m pemu.fpga bert --external` | a wire **JB1 → JC1** | the same, through a real wire: TX is JB1 (PEMU pin 8), RX is JC1 (PEMU pin 9). Put your cable, connector or level shifter in between to test it |
| `python3 -m pemu.fpga wire --demo uart` | none | "What is this wire?" with a known signal: engine 1 sends text as 115200-baud serial, engine 0 records it, the PC names the protocol, loads the matching decoder into the chip and decodes the live signal. `--demo prbs` does the same with a PRBS-7 |
| `python3 -m pemu.fpga wire` | the unknown signal → **JC1**, its ground → JC5 | records the signal, names the protocol (UART, DMX512, S.BUS, NEC IR, SENT, IrDA, DShot, WS2812, PWM, 1-Wire, LIN, Manchester, PRBS), measures it, and decodes it live |
| `python3 -m pemu.fpga wire --second-pin JC2` | two wires → JC1 and JC2, ground → JC5 | the same for two-wire buses: I2C, SPI (clock and one data line), PS/2, Wiegand |

Options:

- `bert --bits 10000000` checks more bits (the 95 % bound on the error rate
  is about 3 / bits when there are no errors); `--prbs 15` sends PRBS-15;
  `--clkdiv N` sets the bit rate, 50 MHz / (11 × (N + 1)). Keep N at 15
  or more on the board: the PC keeps track of PEMU's 16-bit time counter
  with its own clock, and USB delays make that unsafe when the counter
  wraps faster than every 20 ms.
- `wire --pin JC3` records another input (JC1-JC4); `--vcd signal.vcd`
  also saves the recording for PulseView or GTKWave (PEMU as a logic
  analyser); `--seconds 5` waits longer for the signal to start;
  `--clkdiv 49` records in 1 µs steps instead of 20 ns, for signals with
  pauses longer than 1.3 ms (slow serial, IR remotes, servo pulses).

Wiring (Pmod pins: see [section 6](#6-pin-map); pins 5 and 11 of each
header are GND):

| Signal | PEMU pin | Pmod pin | Used by |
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

If a command says the board was not found, check the cable and the power
switch, run `python3 -m pemu.fpga ports`, and pass the port explicitly, e.g.
`python3 -m pemu.fpga --port /dev/tty.usbserial-210183A27BA71 check`. The
Basys 3 shows up as two ports; PEMU is on the one ending in **1**.

## 6. Pin map

Pmod pin numbers: each header has two rows of six pins. Pins 1-6 are one row
(pin 1 is marked on the board) and pins 7-12 the other, with 7 next to 1.
Pins 5 and 11 are GND, pins 6 and 12 are 3.3 V.

| PEMU pin | Chip signal | Basys 3 | FPGA pin | Notes |
|----------|-------------|---------|----------|-------|
| 0 | uio[0] | JA1 | J1 | bidirectional, pull-up; Ethernet TD+ |
| 1 | uio[1] | JA2 | L2 | bidirectional, pull-up; Ethernet TD- |
| 2 | uio[2] | JA3 | J2 | bidirectional, pull-up |
| 3 | uio[3] | JA4 | G2 | bidirectional, pull-up |
| 4 | uio[4] | JA7 | H1 | bidirectional, pull-up; I2C SDA in the demos |
| 5 | uio[5] | JA8 | K2 | bidirectional, pull-up; I2C SCL in the demos |
| 6 | uio[6] | JA9 | H2 | bidirectional, pull-up |
| 7 | uio[7] | JA10 | G3 | bidirectional, pull-up; speaker in the music demos |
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
| | | LED 0-7 | | actual levels of PEMU pins 0-7 |
| | | LED 8-14 | | PEMU output pins 8-14 |
| | | LED 15 | | serial activity |
| 0-7 (copy) | uio[0..7] | VGA connector | G19 … R19 | the colours (each 2-bit colour fills a 4-bit DAC) and syncs, TinyVGA order |
| | | btnC | U18 | reset |

PEMU pins 8-11 exist both as an output (JB) and as an input (JXADC/JC), as on
the chip. All signals are 3.3 V. **The Basys 3 has a 200 Ω resistor in series
with every JA, JB and JC pin** (protection; see the board schematic), but not
on JXADC.

## 7. Ethernet wiring

PEMU can produce 10BASE-T Ethernet signals in firmware: the transmit pair comes
from PEMU pins 0 and 1, and the receive pair goes into the differential input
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
  RD- ───┴──────────────────┼─[ 470 Ω ]──────── JXADC7  (XA1_N, FPGA pin K3)
                            │
                           GND

  bias point:  JXADC6 (3.3 V) ──[ 2.2 kΩ ]──┬──[ 1.5 kΩ ]── JXADC5 (GND)
                                             └── bias point

  idle offset: 2.2 kΩ from RD- to JXADC12 (3.3 V)
```

What each part does:

- **2 x 49.9 Ω (total 100 Ω)** terminates the cable properly. FPGA's own
  internal termination cannot be used in this bank (it runs at 3.3 V).
- **The bias point** sets the middle voltage of the pair to about 1.3 V,
  where the FPGA's differential receiver works (the transformer's output
  floats otherwise). The 2.2 kΩ / 1.5 kΩ divider makes the voltage; the
  100 nF capacitor keeps it steady.
- **The idle offset** (2.2 kΩ from RD- to 3.3 V) holds RD- about 45 mV
  above RD+ when nothing is being sent. The FPGA's differential receiver has
  no hysteresis, so without it the idle line would read as random noise. A
  real signal is tens of times bigger and overrides it.
- **470 Ω in series** with each wire protects the FPGA pins. The inputs draw
  almost no current, so these do not reduce the signal.

The FPGA input is configured as `LVDS_25` with internal termination off,
which Xilinx allows in a 3.3 V bank. A 10BASE-T signal (up to about ±2.5 V
between the wires, so about 0.1-2.6 V on each pin with this bias) is larger
than LVDS but stays inside the pins' safe range.

## 8. How it works (for the curious)

The bridge inside the FPGA (`fpga/rtl/uart_spi_bridge.v`) turns serial
commands from the Mac into SPI transactions on PEMU's host port, exactly as a
microcontroller would on the real chip:

| Mac sends | Bridge does | Reply |
|-----------|-------------|-------|
| `S`, length (2 bytes, high first), then that many bytes | one SPI transaction: CS low, each byte exchanged, CS high | the bytes read back |
| `R` | resets PEMU | `R` |
| `I` | nothing | `PEMU` |

PEMU runs at 50 MHz (a PLL makes it from the board's 100 MHz clock), the SPI
clock is 5 MHz, and the serial link runs at 1,000,000 baud. If the Mac stops
half way through a transaction, the bridge gives up after half a second.

Files:

| File | Purpose |
|------|---------|
| `fpga/rtl/uart_spi_bridge.v` | UART-to-SPI bridge (portable Verilog) |
| `fpga/rtl/pemu_fpga_top.v` | PEMU + bridge + power-on reset (portable) |
| `fpga/basys3/pemu_basys3.v` | Basys 3 top: clock, I/O buffers, LEDs |
| `fpga/basys3/basys3.xdc` | pin constraints |
| `fpga/basys3/Makefile` | open-source build (Yosys, nextpnr-xilinx, Project X-Ray) |
| `fpga/basys3/build_vivado.tcl` | Vivado build |
| `fpga/test/` | simulation test: UART in, PEMU out, including the self-test |
| `sw/pemu/fpga.py` | the `python3 -m pemu.fpga` tool |

The open-source build runs in GitHub Actions in the `regymm/openxc7` Docker
image. To run it yourself with Docker:

```bash
docker run --rm -v "$PWD":/work -w /work/fpga/basys3 regymm/openxc7 make
```

## 9. What has been tested

- In simulation (`fpga/test`, run in CI): the bridge, the chip ID, register
  and packet-RAM read/write, reset, recovery from an abandoned
  transaction, the UART and Ethernet self-tests and UART output, all through
  the serial line.
- The Ethernet commands, against the Python model with a simulated link
  partner checking every bit (`sw/tests/test_fpga_host.py`), and the ping
  responder against a simulated laptop (`sw/tests/test_board_driver.py`).
- The `pemu.fpga` tool, against the Python model of the chip (`sw/tests`).
- The open-source tools build a bitstream in CI, and their timing estimate
  says the design runs at about 66 MHz, above the 50 MHz it needs (the
  Vivado script also stops if timing is not met).
- **On a real Basys 3** (macOS, openFPGALoader, 2026-10-11): the bitstream
  loads, `check` reads the chip ID, the UART and Ethernet self-tests pass,
  all 128 packet-RAM words and 64 instruction words read back correctly (v2;
  from v3 the instruction memory is write-only), and
  100 out of 100 Ethernet frames of random sizes and contents made it through
  the on-chip 10BASE-T loopback (about 80 ms per round trip, mostly USB
  latency). With the half-clock pins and USB receiver added, the same tests
  pass again, and `usb-selftest` decodes every USB packet sent on-chip.
- **v4 on a real Basys 3** (2026-11-22): `check` reads version 4; the
  UART, USB and Ethernet self-tests pass; and `lockstep` passes with seeds
  1, 2 and 3: 120 program pairs (24 directed at skip, wake and add, 96
  random over the whole instruction encoding), 18,000 single-stepped ticks,
  every register equal to the Python model after every tick. Each program
  pair starts from reset and writes all 64 words of both program memories,
  because reset clears the chip's latch memories but not the FPGA's LUT RAM
  (the first version of the check missed this and reported false
  differences). If USB loses a reply, that pair is rerun from reset and
  the retry is reported.
- The new instruments (`xray`, `bert`, `wire`, `demo-all`), end to end
  through the serial-link code against the Python model, with simulated
  devices on JC1 (a wire that flips chosen bits, an echoing UART, a
  serial text source) and a simulated USB link so slow that PEMU's time
  counter wraps between any two reads (`sw/tests/test_instruments.py`).
  Not yet run on the board.
- **Not yet tried:** Ethernet to a real laptop through an RJ45 jack (the
  signal levels), UART
  output to a USB-serial adapter, I2C and WS2812 devices.
