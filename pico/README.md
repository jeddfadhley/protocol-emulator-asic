# XIAO RP2040 and Raspberry Pi Pico hosts for PEMU v5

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
