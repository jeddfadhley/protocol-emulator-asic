# Bench plan: real-hardware evidence

Three sittings, most important first: one at home with only the Basys 3, one
in the university lab with the Rohde & Schwarz RTB2004 scope, one at home
with the bought or borrowed parts. Then the video. Claude gives the exact
commands during each sitting and reads the results. Tick a box when a test
is done and its results (logs, screenshots, photos) are saved in `bench/`.

## What we have, what to borrow, what to buy

**Have:** Basys 3 + USB cable, a VGA-compatible monitor, a laptop, a TV and
its remote, a USB stick.

**In the lab:** R&S RTB2004 scope with its logic pod (MSO option, digital
channels D0–D15) and analogue probes.

**Ask to borrow from the lab:**
- [ ] 2–3 USB-to-serial adapters, different makes: FTDI (FT232), CH340, CP2102
- [ ] Jumper wires (male–male, male–female) and a small breadboard
- [ ] IR receiver module (TSOP38238 or similar, 38 kHz), IR LED (940 nm),
      NPN transistor (2N2222, BC547), resistors (about 100 Ω, 1 kΩ, 10 kΩ)
- [ ] 3.3 V → 5 V level shifter (or a 74HCT245 / 74AHCT125)
- [ ] Small buzzer or speaker
- [ ] A short piece of WS2812 / NeoPixel LED strip, and a 5 V supply for it

**Buy (about £10–20):**
- [ ] RJ45 MagJack breakout (~£5–10)
- [ ] VGA cable (~£3–5), if the monitor has none
- [ ] Anything the lab cannot lend (LED strip ~£5; USB-serial adapters ~£3–8 each)

A USB logic analyser is no longer needed: the scope's logic pod does that job.

## Sitting 1: home, Basys 3 only (about 45 minutes, this week)

- [ ] **1a. Everything that needs no wiring:** `python3 -m pemu.fpga demo-all`
  (chip ID, self-test, lockstep with the model, record and replay, X-ray of
  Chronium's own receiver, 100,000-bit error test, "What is this wire?" on a
  built-in signal). Proves the new features run on hardware.
- [ ] **1b. Rehearse the lab signals:** `python3 -m pemu.fpga lab ...` for each
  signal used in sitting 2, so nothing is debugged in the lab.
- [ ] Wire the MicroPython XIAO for SPI, load `pemu_basys3_pico.bit` and press the Basys centre reset. [Image, wiring and mpremote setup](https://github.com/jeddfadhley/protocol-emulator-asic/tree/7170cd3b6193c996a90acb7917f4bf81903505bf/pico)
  From the repo root, run `python3 pico/morse_board.py --port XIAO_PORT "SOS TEST"`. LED 8 and JB1 key high for 40 ms per dot and 120 ms per dash.

## Sitting 2: the lab, with the RTB2004 (about 2.5 hours)

Bring: Basys 3 + cable, laptop, USB stick, the wiring card (`docs/lab-wiring.md`),
borrowed USB-serial adapters and jumper wires. Everything runs from one
setup: probes stay clipped on, and `fpga lab` switches the signal.

- [ ] **2a. The promise, photographed (most important).** Probe on Chronium's
  serial output; Chronium sends random bytes; trigger on the start bit; infinite
  persistence. Every edge lands on a fixed grid whatever the byte: data
  chooses whether an edge happens at each instant the program fixes. Measure the bit time and the
  spread of edge positions. Screenshot.
- [ ] **2b. The scope decodes Chronium.** Logic pod on the SPI and I2C pins (and
  serial, if the scope has the UART option); Chronium sends known messages; the
  scope's decoders show them. Screenshot each, and export the waveforms to
  the USB stick so sigrok can decode the same real captures.
- [ ] **2c. A real computer reads Chronium.** A borrowed USB-serial adapter on
  Chronium's serial pins: the laptop receives Chronium's text, and sends text back
  that Chronium decodes.
- [ ] **2d. Timing X-ray on real chips.** `fpga xray uart` on each borrowed
  adapter (FTDI, CH340, CP2102): three different real fingerprints. A result
  no other entry has. The scope shows the damaged frames as they go out.
- [ ] **2e. Ethernet signal quality.** Two analogue probes on the transmit
  pair, the difference shown, persistence on: the Manchester eye diagram and
  a 100 ns bit period. Skip if short of time.
- [ ] **2f. Optional: sigrok talks to the scope.** PulseView on the laptop
  connected to the scope by USB or network (sigrok lists the R&S RT series
  as supported); if it works, sigrok reads Chronium's pins live.
- [ ] **2g. Before leaving:** copy the USB stick, photograph the setup, note
  the scope's options (logic pod, which decoders).

## Sitting 3: home, with the parts (about 2 hours)

Bring together the IR parts, LED strip and level shifter, buzzer, MagJack,
VGA cable. One wiring session, then the tests one after another.

- [ ] **3a. A protocol nobody wrote.** `fpga ir-learn`: record a TV remote
  button, then work the TV from Chronium. `fpga wire` on the remote: it should
  say NEC infrared.
- [ ] **3b. LED strip and its X-ray.** Drive the strip; `fpga xray ws2812`
  measures its real timing tolerance.
- [ ] **3c. VGA and music.** `fpga vga` on the monitor; `fpga music` and
  `fpga midi` on the buzzer.
- [ ] **3d. Ethernet to the laptop (time-boxed, 1 hour).** The laptop pings
  Chronium; Wireshark records the frames. One frame seen in Wireshark counts.

## Tiny Tapeout ASIC bring-up

- [ ] On the RP2350 demo board, run `pemu_board.selftest()` at the default
  50 MHz, then repeat with `pemu_board.selftest(pemu_board.TTBoardSpi(clock_hz=66_000_000))`.
  Save each UART loopback result and a project CLK capture showing the period
  and both pulse widths. The expected system clocks are 100 MHz and 132 MHz
  respectively. See the [ASIC wiring and scope settings](lab-wiring.md#tiny-tapeout-demo-board-v3-rp2350).

## Sitting 4: the video

- [ ] Film 2–3 minutes from sittings 2 and 3 (Claude writes the shot list and
  narration). Put the link in `VIDEO_URL` in `docs/site/build_site.py`.

## Dates
- This week: sitting 1.
- Next lab visit: sitting 2.
- Sitting 3 when the parts are in hand, before about 3 January 2027.
- 5–8 January: repeat 1a and 2a on the v5 FPGA build (if v5 passes on
  22 December), then film.
- 15 January: submit (deadline 18 January).
