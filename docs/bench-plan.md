# Bench plan: real-hardware evidence

Most important first. Each session is one sitting; Claude gives the exact
commands and reads the results. Tick a box when a session is done and its
results (logs, screenshots, photos) are saved in `bench/`.

## What we have, what to borrow, what to buy

**Have:** Basys 3 + USB cable, a VGA-compatible monitor, a computer, a TV and
its remote.

**Ask to borrow (university lab):**
- [ ] Logic analyser (Analog Discovery 2/3, Saleae, or any sigrok-compatible one) — most important
- [ ] 2–3 USB-to-serial adapters, different makes: FTDI (FT232), CH340, CP2102
- [ ] Jumper wires (male–male, male–female) and a small breadboard
- [ ] IR receiver module (TSOP38238 or similar, 38 kHz)
- [ ] IR LED (940 nm)
- [ ] NPN transistor (2N2222, BC547 or similar)
- [ ] Resistors: about 100 Ω, 1 kΩ, 10 kΩ
- [ ] 3.3 V → 5 V level shifter (or a 74HCT245 / 74AHCT125)
- [ ] Small buzzer or speaker
- [ ] A short piece of WS2812 / NeoPixel LED strip
- [ ] 5 V supply for the strip (USB power bank or charger + USB breakout)

**Buy (about £10–25):**
- [ ] RJ45 MagJack breakout (~£5–10)
- [ ] VGA cable (~£3–5), if the monitor has none
- [ ] Anything above that the lab cannot lend (logic analyser ~£10, USB-serial adapters ~£3–8 each, LED strip ~£5)

**Optional later:** Tang Nano 20K (~£25, to test the new port); USB-to-Ethernet adapter (~£10) if the laptop has no Ethernet port.

## Sessions

- [ ] **1. First proof on real hardware** — Basys 3 only, ~30 min.
  `python3 -m pemu.fpga demo-all`: chip ID, self-test, lockstep with the
  model, record/replay, X-ray of PEMU's own receiver, 100,000-bit error test,
  "What is this wire?" on a built-in signal. Proves the new features run on
  hardware, not only in simulation.

- [ ] **2. Real signals decoded by sigrok** — logic analyser, one USB-serial
  adapter, jumper wires, 1–2 h. PEMU sends serial text that the computer reads
  through the adapter; the logic analyser records the pins and sigrok decodes
  them; then SPI and I2C. Save PulseView screenshots. Proves "real signals
  from the chip, decoded by software we did not write".

- [ ] **3. The timing X-ray on real chips** — 2–3 different USB-serial
  adapters, ~1 h. `fpga xray uart` on each: different chips should give
  different fingerprints. A result no other entry has.

- [ ] **4. A protocol nobody wrote** — IR parts + TV remote, ~1 h.
  `fpga ir-learn`: record a button, then work the TV from PEMU. Also
  `fpga wire` on the remote: it should say NEC infrared.

- [ ] **5. LED strip and its X-ray** — strip, level shifter, 5 V supply, ~1 h.
  Drive the strip; `fpga xray ws2812` measures its real timing tolerance.

- [ ] **6. VGA and music** — monitor, VGA cable, buzzer, ~30 min.
  `fpga vga`, `fpga music`, `fpga midi`.

- [ ] **7. Ethernet to a laptop** — MagJack + Ethernet cable, 1–2 h,
  time-boxed. The laptop pings PEMU; Wireshark captures the frames. Even one
  frame seen in Wireshark counts.

- [ ] **8. Film the video** — 2–3 minutes from sessions 2–7 (Claude writes
  the shot list and narration).

## Dates
- This week: session 1.
- As soon as the logic analyser is borrowed: sessions 2–3.
- Sessions 4–7 before about 3 January 2027.
- 5–8 January: re-run sessions 1–2 on the v5 FPGA build (if v5 passes on 22 December), then film.
- 15 January: submit (deadline 18 January).
