# XIAO RP2040 and Raspberry Pi Pico hosts for PEMU v5

For the VGA timing X-ray, the PC is the host and the XIAO is the UART under test. Go directly to [Timing X-ray on VGA](#timing-x-ray-on-vga).

**Build the direct-SPI image first.** From the repo root, run the following with Vivado on PATH. With openXC7, the equivalent build is `make -C fpga/basys3 PICO=1`. Wire and power the boards before the programming command. [Five-wire connection](WIRING.md)

```sh
vivado -mode batch -source fpga/basys3/build_vivado.tcl -tclargs pico
openFPGALoader -b basys3 fpga/basys3/pemu_basys3_pico.bit
```

**Install MicroPython.** Hold BOOT (BOOTSEL on the Pico) while connecting the board by USB. Use a USB-C data cable for the XIAO. Copy the UF2 for your board to the RPI-RP2 drive, wait for reboot, then press and release the Basys centre button. [XIAO RP2040 firmware](https://micropython.org/download/SEEED_XIAO_RP2040/) · [Pico firmware](https://micropython.org/download/RPI_PICO/)

**Run the test.** Install mpremote with `pipx install mpremote` and find the port with `mpremote connect list`. The host selects SPI0 pins from MicroPython’s board name. To override, pass `board="xiao"` or `board="pico"` to `selftest.run()` or `Pemu()`.

```sh
mpremote connect PORT fs cp pico/pemu_host.py pico/selftest.py :
mpremote connect PORT exec "import selftest; selftest.run()"
```

```text
PASS SPI identity
PASS registers
PASS IMEM execution
PASS packet RAM
PASS branch A
PASS branch B
```

The first mismatch prints `FAIL` with the check and observed value. For an ID of 0 or 65535, check the image name, common ground and MISO on JC10. IMEM reads return zero by design. The test executes `set x, 23` and reads X, then runs the lab branch with both inputs and reads its park PC and output latch. SPI0 uses mode 0, MSB first, at 1 MHz (500 ns per phase, 25 core clocks). PEMU needs four clocks per phase and one clock of CS high. [SPI timing](../docs/isa.md#spi-timing-requirements)

**Optional Pico logic analyser.** Flash a second RP2040 Pico with `pico_baseline.uf2` and select the Raspberry Pi Pico driver in a compatible PulseView build. For a single Pico, disconnect its host cable before reflashing and use the stock Basys bitstream with `python3 lab/session.py branch A` as the host. Restore MicroPython to use the Pico as host again. [sigrok-pico firmware and setup](https://github.com/pico-coder/sigrok-pico)

Connect analyser GP2, GP3, GP4 to JB1, JB2, JB3 respectively (1 kΩ series per input) and GND to JB5. Enable only D2–D4. Capture the JB1 rising edge with pretrigger and the final JB1 fall. With a separate analyser Pico, at the host REPL run `from selftest import Pemu, branch`, then `branch(Pemu(), "A", lambda: input("Arm, then Enter "))`. Repeat for B. Save each capture as an .sr session with the original D2–D4 names.

Three digital channels can reach 120 MSa/s (8.3 ns/sample) for short, untriggered captures in Pico RAM. Software triggering or exceeding the buffer streams over USB, roughly 0.5 MSa/s for busy signals, faster for sparse signals with run-length encoding. Record the actual rate. For a coarse check at 24 MSa/s, two samples are 84 ns rounded up. The lab’s ±4 ns measurement calls for its 500 MSa/s instrument. [Firmware limits](https://github.com/pico-coder/sigrok-pico/blob/main/USER_GUIDE.md#sample-rates) · [Lab procedure](../lab/README.md)

```sh
for shot in A B; do
  sigrok-cli -i branch-$shot.sr -C D2=JB1,D3=JB2,D4=JB3 -O csv:label=channel -o branch-$shot.csv
done
python3 lab/compare.py branch branch-A.csv branch-B.csv --tol-ns 84
```

**Host checks.** With the repo’s test dependencies installed, run `python -m pytest -q pico/test_host.py`. For pin-level SPI, run `(cd test && PYTHONPATH=../pico make COCOTB_TEST_MODULES=pico_rtl SIM_BUILD=sim_build/pico)`.

## Timing X-ray on VGA

1. With power off, remove any direct-SPI jumpers and wire the three connections below. Connect the monitor to the Basys VGA socket. VGA uses PEMU pins 0–7 on JA and the built-in connector, so the UART can stay connected throughout. Power each board by its own USB cable and leave the power rails separate. [Basys constraints](../fpga/basys3/basys3.xdc) · [Board routing](../fpga/basys3/pemu_basys3.v) · [Seeed XIAO pin map](https://wiki.seeedstudio.com/XIAO-RP2040/#pin-map)

   | Basys 3 header | PEMU signal | XIAO RP2040 header |
   |---|---|---|
   | JB1 (A14) | Pin 8 out, `uo_out[0]` → | D7 / GPIO1 / RX |
   | JC1 (K17) | Pin 9 in, `ui_in[1]` ← | D6 / GPIO0 / TX |
   | JB5 | GND | GND |

2. If the XIAO needs MicroPython, hold BOOT while plugging in USB and copy the board’s UF2 onto `RPI-RP2`. From the repo root, run the commands below. Replace `XIAO_PORT` with the XIAO USB port from the list. This installs the echo as the boot script, replacing any existing `main.py`. [XIAO MicroPython UF2](https://micropython.org/download/SEEED_XIAO_RP2040/)

   ```sh
   python3 -m pip install mpremote pyserial
   mpremote connect list
   mpremote connect XIAO_PORT fs cp pico/uart_echo.py :main.py
   mpremote connect XIAO_PORT reset
   ```

3. Load the stock USB image, substituting its downloaded path below. The PC talks to the Basys USB bridge at 1 Mbaud. The XIAO hardware UART handles 115200 8N1, and MicroPython echoes just one byte per shot. Each hardware shot includes 5 ms of extra reply time. [Stock image and programmer setup](../docs/fpga.md#4-get-the-fpga-design-file-the-bitstream)

   ```sh
   openFPGALoader -b basys3 pemu_basys3.bit
   cd sw
   python3 -m pemu.fpga xray-vga
   ```

   To select the Basys USB serial port explicitly, use `python3 -m pemu.fpga --port BASYS_PORT xray-vga`. A clean `0xA5` echo checks the wiring before measurement and again before display.

4. Film the terminal reporting each row, then the VGA monitor acquiring sync and showing **X-RAY** above the map. Keep the XIAO and its two signal wires in the shot. Each 2×2 block represents one damaged `0xFF` frame. Left to right, the low glitch starts 0–87% into data bit 3 (3% steps). Top to bottom, its width grows from 4% to 44% of a bit (4% steps). Green means PEMU received exactly `0xFF` with valid framing. Dark blue means the echo was missing, wrong, extra, or had a framing error. Look for a dark wedge where the glitch covers the receiver’s sampling time. Its edge can vary between runs.

**Hardware-free rehearsal.** From `sw/`, run the commands below. The model runs the same sweep against a simulated 16×, three-sample UART, then decodes the VGA pins and saves the 64×32 picture. The physical monitor expands each picture pixel to 10×15 screen pixels. [Example decoded PNG](../docs/media/xray-vga.png)

```sh
python3 -m pip install pillow
python3 -m pemu.fpga xray-vga --sim --png xray-vga.png
```
