# Lab wiring card: Chronium on the Basys 3 with the R&S RTB2004

For sitting 2 of the [bench plan](bench-plan.md). Print this page. Every
Basys 3 command runs from the `sw` folder of the repository, prints the same pins and
settings again before it starts, and keeps sending until **Ctrl-C**.
Rehearse each command at home first (sitting 1b): `python3 -m pemu.fpga lab`
with no signal name lists them.

## Tiny Tapeout demo board v3 (RP2350)

For the ASIC sitting, use the Tiny Tapeout MicroPython firmware in
`ASIC_RP_CONTROL` mode with the input DIP switches off. Copy
`sw/ttboard/chronium.py`, `sw/ttboard/chronium_programs.py`,
`sw/board/pemu_board.py` and `sw/board/pemu_demos.py` to the board
([tt-demoboard.md](tt-demoboard.md)).
At the REPL, run one of these two clock settings:

```python
import pemu_board
pemu_board.selftest()                                  # 50 MHz, default
pemu_board.selftest(pemu_board.TTBoardSpi(clock_hz=66_000_000))  # 66 MHz
```

The driver asserts reset, stops any running clock, enables Chronium and pulses
the project clock ten times with CS high and the reset straps low. It then
releases reset and starts PWM. The SDK selects a 100 MHz system clock for
50 MHz or 132 MHz for 66 MHz. Dividing by two gives one system tick high
and one low. Probe project CLK (GPIO16) against GND. Expect 10 ns per half
at 50 MHz and 7.58 ns per half at 66 MHz. Use 50 MHz for the shipped demo
timings and 66 MHz to test silicon speed.

For a host SPI capture, use CS_N on GPIO21 (`ui_in[4]`), SCK on GPIO22
(`ui_in[5]`), MOSI on GPIO23 (`ui_in[6]`) and MISO on GPIO40
(`uo_out[7]`). Decode mode 0, MSB first. `TTBoardSpi` bit-bangs these pins
because the RP2350 assigns GPIO22/23 to SPI0 and GPIO40 to SPI1.
[Tiny Tapeout board pinout](https://github.com/TinyTapeout/tt-demo-pcb#rp2-pinout)
and [RP2350 GPIO functions](https://www.raspberrypi.com/documentation/pico-sdk/hardware.html).

## Before you start on the Basys 3

**The Pmod headers are sockets.** Push a male–male jumper wire into each
Pmod pin you need, and clip the scope lead onto the free end of the jumper
(the logic pod's leads also push straight onto a jumper's pin). Where two
things share a pin (a probe and a USB-serial adapter), take the jumper to a
row of the breadboard and plug both into that row.

**Pmod pin numbers:** each header has two rows of six. Pin 1 is marked on
the board; pins 1–6 are one row, 7–12 the other (7 next to 1). **Pins 5 and
11 are ground (GND), pins 6 and 12 are 3.3 V.** Never connect anything to
3.3 V except a pull-up resistor.

**One setup for the whole session.** The logic pod's lead numbers match
Chronium's pin numbers, so nothing needs re-clipping between 2b, 2c and 2d:

| Logic pod lead | Basys 3 pin | Chronium pin | Used in |
|----------------|-------------|----------|---------|
| D0 | JA1 | 0 (SPI clock SCK) | 2b SPI |
| D1 | JA2 | 1 (SPI data MOSI) | 2b SPI |
| D3 | JA4 | 3 (SPI chip select CS) | 2b SPI |
| D4 | JA7 | 4 (I2C data SDA) | 2b I2C |
| D5 | JA8 | 5 (I2C clock SCL) | 2b I2C |
| D0–D7 ground lead | JA5 | GND | |
| D8 | JB1 | 8 out (X-ray stimulus) | 2d |
| D9 | JC1 | 9 in (X-ray response) | 2d |
| D11 | JC3 | 11 in (serial into Chronium) | 2c |
| D12 | JB7 | 12 out (serial out of Chronium) | 2b, 2c |
| D8–D15 ground lead | JB5 (or JB11) | GND | |
| Analogue CH1 | JB7 (2a); JXADC2 (2e) | 12; 0 | 2a, 2e |
| Analogue CH2 | JXADC8 (2e) | 1 | 2e |
| Analogue ground clips | JB5 (2a); JXADC5 (2e) | GND | |

**Logic pod threshold:** 1.5 V (user setting) or the TTL preset. All Chronium
signals are 0–3.3 V. **Menu names below are approximate:** the RTB2004's
keys are Trigger, Horizontal, Protocol (serial buses), Display, Save/Recall.
The serial decoders need the scope's options (I2C/SPI: K1, UART: K2). If an
option is missing, still take the screenshot and export the waveform: sigrok
decodes it later on the laptop.

**Saving:** USB stick in the scope's front USB socket. Screenshot:
Save/Recall → Screenshot (PNG). Waveform: Save/Recall → Waveforms → source
(CH1, or the logic channels) → CSV. Use the file names given below.

---

## 2a. The promise, photographed (most important)

**Command:** `python3 -m pemu.fpga lab uart-random`

**Wiring:** analogue **CH1** tip → **JB7**; its ground clip → **JB5**.

**Scope:**
- CH1: 1 V/div, DC coupling, 0 V two divisions from the bottom.
- Timebase **20 µs/div**, trigger point one division from the left.
- Trigger: **Edge, CH1, falling, 1.65 V, mode Normal** (or, with the UART
  option, Protocol trigger UART → Start bit).
- Display → Persistence → **Infinite**. Clear the persistence after any change.

**What the screen should show:** thousands of random bytes drawn on top of
each other. Every edge, up or down, lands on one of a set of fixed vertical
lines **8.64 µs apart** (one bit at 115,741 baud: 432 ticks of Chronium's
50 MHz clock). Between the lines the trace is flat high or flat low: a
"ladder", never a smear. The data decides *whether* an edge happens, never
*when*. Chronium sends the bytes back to back, so every edge on the screen is on
the grid, whatever the trigger caught.

**Measure:**
1. Bit time: cursors on the trigger edge and the edge 10 bits later →
   86.4 µs (8.64 µs a bit).
2. Spread: set the horizontal position to 86.4 µs and the timebase to
   **2 ns/div**. The edge stays a thin line; its width is the spread. Expect
   under 1 ns (that is the scope's own jitter, not Chronium's). Note the value.

**Save:** `2a_ladder.png` (20 µs/div), `2a_edge_spread.png` (2 ns/div),
`2a_bit_time.png` (with the cursors).

---

## 2b. The scope decodes Chronium

Logic pod as in the table above. Run each command in turn (Ctrl-C between).

**SPI** — `python3 -m pemu.fpga lab spi`
- Leads: D0 = SCK (JA1), D1 = MOSI (JA2), D3 = CS (JA4); ground JA5.
- Timebase **10 µs/div**. Trigger: Edge, D3, falling, Normal.
- Decoder: SPI, clock D0, MOSI D1, chip select D3 **active low**, **mode 0**
  (CPOL 0, CPHA 0: data read on the rising clock edge), MSB first, 8 bits,
  MISO off. Show as ASCII.
- Should show: CS low for about 61 µs, 64 clock pulses at 1.04 MHz, decoded
  `P E M U 0 0 0 1` (the number counts up). CS stays high a few
  milliseconds between messages: that is the USB link, and it is fine.
- Save: `2b_spi.png`, `2b_spi.csv` (logic channels).

**I2C** — `python3 -m pemu.fpga lab i2c`
- Leads: D4 = SDA (JA7), D5 = SCL (JA8); ground JA5.
- Pull-ups: none needed (the FPGA's own pull-ups are on). Optional for
  sharper edges: 4.7 kΩ from JA7 to JA12 and from JA8 to JA12.
- Timebase **100 µs/div**. Trigger: Protocol I2C → Start (or Edge, D4,
  falling, Normal).
- Decoder: I2C, SDA D4, SCL D5, 7-bit addresses.
- Should show: Start, **address 0x50, write**, then `50 45 4D 55`
  ("Chronium") and a counter byte, then Stop, at 100 kHz. **Every byte shows
  NACK**: no I2C chip is connected, so nobody answers. That is expected,
  and the decoder still shows every byte.
- Save: `2b_i2c.png`, `2b_i2c.csv`.

**Serial (UART)** — `python3 -m pemu.fpga lab uart-text`
- Lead: D12 = JB7; ground lead JB5.
- Timebase **200 µs/div**. Trigger: Protocol UART → Start bit (or Edge, D12,
  falling, Normal).
- Decoder: UART, data D12, **115200 baud, 8 data bits, no parity, 1 stop
  bit, idle high**, LSB first. Show as ASCII.
- Should show: `PEMU says hello 0001` CR LF, counting up. Short pauses
  between blocks of 64 characters are the USB link.
- Save: `2b_uart.png`, `2b_uart.csv`.

---

## 2c. A real computer reads Chronium

A borrowed USB-serial adapter, **set to 3.3 V** (many have a jumper). If it
only does 5 V, put a 10 kΩ / 20 kΩ divider between its TX and JC3.

**Wiring (breadboard rows, so the logic pod stays on):**
- adapter **RX** ← **JB7** (Chronium sends)
- adapter **TX** → **JC3** (Chronium receives)
- adapter **GND** → **JB5**

**Step 1:** `python3 -m pemu.fpga lab uart-text`. On the laptop, a terminal
on the adapter's port: `python3 -m serial.tools.miniterm PORT 115200`
(`python3 -m pemu.fpga ports` lists the ports). Should show:
`PEMU says hello 0001`, `0002`, ... scrolling. Save a photo of the terminal:
`2c_laptop_reads.png`.

**Step 2:** Ctrl-C, then `python3 -m pemu.fpga lab echo`. Type in the
miniterm window: every letter appears in the `lab echo` window (Chronium
decoded it) and comes back in miniterm (Chronium sent it back). On the scope
(timebase 2 ms/div, trigger Edge D11 falling, Normal; UART decoders on D11
and D12) each byte on D11 is followed a few milliseconds later by the same
byte on D12. Type; don't paste long texts. Save: `2c_echo.png` and a photo
of both windows.

---

## 2d. Timing X-ray on real chips

For each adapter (FTDI, CH340, CP2102):

**Wiring:** **JB1** → adapter **RX**; adapter **TX** → **JC1**; adapter
GND → **JB5**. Logic pod D8 on JB1, D9 on JC1.

The adapter must send back every byte it receives, so on the laptop run an
echo on the adapter's port (in a second terminal, replace PORT):

```
python3 -c "import serial,sys; s=serial.Serial(sys.argv[1],115200,timeout=0.01); [s.write(s.read(64)) for _ in iter(int,1)]" PORT
```

**Command:** `python3 -m pemu.fpga xray uart --baud 115200`

**Scope:** timebase 50 µs/div, trigger Edge D8 falling, Normal. Should show
Chronium's deliberately damaged frames (glitches, shifted edges) on D8 and the
adapter's echoes on D9.

**Save:** the terminal output as `2d_xray_<chip>.txt` (copy and paste), and
`2d_xray_<chip>.png` from the scope. Note which chip each adapter has
(`python3 -m pemu.fpga ports` names it).

---

## 2e. Ethernet signal quality (skip if short of time)

**Command:** `python3 -m pemu.fpga lab eth`

**Wiring:** analogue **CH1** → **JXADC2** (TD+), **CH2** → **JXADC8**
(TD−), both ground clips → **JXADC5**. These two pins carry the transmit
pair without the board's 200 Ω protection resistors. No cable or MagJack
needed.

**Scope:**
- CH1 and CH2: 1 V/div, DC, 10:1 probes, same settings.
- Math: **M1 = CH1 − CH2**, 2 V/div. Show M1 (hide CH1/CH2 if busy).
- Timebase **50 ns/div**. Trigger: Edge, CH1, rising, 1.65 V, Normal.
- Display → Persistence → **Infinite**.

**What the screen should show:** the difference swings between about
+3.3 V and −3.3 V. With persistence the edges pile up at fixed places
**50 ns apart**, leaving open "eyes" between them: the Manchester code has a
transition in the middle of every 100 ns bit, and sometimes one at the bit
boundary. Now and then a single 100 ns link pulse appears. Frames come a
few milliseconds apart (the USB link); each lasts about 0.06 ms.

**Measure:** the bit period with cursors (100 ns), the eye's height (volts)
and width (ns).

**Save:** `2e_eye.png`, `2e_eye.csv` (M1 or CH1 and CH2).

---

**Before leaving (2g):** copy the USB stick to the laptop, photograph the
setup, and write down the scope's options (logic pod, which decoders).
