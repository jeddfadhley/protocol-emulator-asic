# Pin timing bench · 14–18 December 2026

**Bring** a Basys 3, micro-USB data cable, four short male jumpers, USB stick and laptop with Python 3.10+, pyserial and openFPGALoader. Reserve a logic analyser or MSO with a digital pod capable of **500 MSa/s on three channels together**. No external supply or peripheral needed.

**Load.** Power on via PROG/UART. From the repo root run `openFPGALoader -b basys3 fpga/basys3/pemu_basys3.bit`. Use the matching v5 basys3 workflow artifact, or build in `fpga/basys3` with `vivado -mode batch -source build_vivado.tcl`. The PLL converts 100 MHz to **50 MHz at PEMU** (20 ns/clock). [Board setup](../docs/fpga.md) · [PLL](../fpga/basys3/pemu_basys3.v) · [Constraints](../fpga/basys3/basys3.xdc)

| Pod | Pmod | FPGA | Chip | Signal |
|---|---|---|---|---|
| D0 | JB1 | A14 | uo_out[0] | Frame marker |
| D1 | JB2 | A16 | uo_out[1] | SPI clock / second engine |
| D2 | JB3 | B15 | uo_out[2] | Data |
| Ground | JB5 | GND | GND | Short common ground |

**Capture one pair.** Set 1.65 V threshold, 500 MSa/s, 10 µs record, 10% pretrigger, single rising edge on D0. For an analogue screenshot add a ×10 probe with short ground, DC coupling and 1 MΩ input.

1. Run `python3 lab/session.py branch A`. At the prompt, arm, then press Enter. Save the full frame with the pretrigger baseline and final D0 fall. Repeat with `branch B`.
2. Save `branch-A.csv` and `branch-B.csv`, native traces, screenshot, sample rate and bitstream revision. Export digital 0/1 levels as `time_ns,D0,D1,D2`. Generic `time` means seconds. For PulseView save the session and run `sigrok-cli -i shot.sr -O csv:label=channel -o branch-A.csv` (change names for B). [CSV options](https://github.com/sigrokproject/libsigrok/blob/master/src/output/csv.c)
3. Run `python3 lab/compare.py branch branch-A.csv branch-B.csv > branch-report.txt`. Open the report. Expect opposite JB3 edges at **240 ns** and the same JB1 fall at **720 ns**. Repeat for every shot below.

| Shot | Evidence at 50 MHz |
|---|---|
| branch | Equal-cost paths for FFFF and 0000 (hex) |
| uart | 8N1, 640 ns/bit, bytes 0x53 and 0xAC |
| spi | Eight rising clock edges 320 ns apart, complementary data |
| manchester | Mid-bit transitions every 480 ns, opposite polarity |
| dual | Both engines switch together, first at 250 ns (half clock) |
| dma | Six RAM words through a four-word FIFO, 240 ns/data slot |

[Predictions](predicted/) use JB1 rising as zero. A dash means the pin holds. Five pairs share every edge time. UART has two payload-only transitions on the same bit grid. The report checks signed timing error (“jitter”) and measured A/B differences against ±4 ns (two samples).

**Chip later.** Probe the chip signals above. Run `python3 lab/session.py branch A --chip-script 60 > shot.py`, then execute it on the carrier with [pemu_board.py](../sw/board/pemu_board.py) and `pemu_demos.py`. Verify the applied clock. Use the matching `--clock chip60` or `--clock chip50` in the comparison.

**Offline rehearsal.** `python3 lab/compare.py branch lab/rtl50/branch-{A,B}.csv` reads RTL captures. Regenerate tables with `python3 lab/predict.py` and captures with `(cd test && PYTHONPATH=../lab make COCOTB_TEST_MODULES=lab_rtl SIM_BUILD=sim_build/lab50)`.
