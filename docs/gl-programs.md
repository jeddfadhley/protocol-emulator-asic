# Shipped programs on the signed-off netlist

Every shipped firmware program in `sw/programs` runs on the signed-off gate-level netlist through the chip's pins, and the netlist's output pins are compared with the Python model on every clock.

**Latest run:** [48580951392](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48580951392) on main (`9c8261ca`, 10 Dec): 67 of the 68 shipped programs, 155 jobs, 12,895,937 clocks, 145,022 output-pin edges, 0 mismatches, sigrok decoders 27 of 27. The 68th, `i2c_stream`, has no gate-level job: no scenario in `test/gl_programs.py` loads it. The run's `summary.json` lists it as not run. The workflow still ends green, because its merge step takes the exit status of `tee`. `sw/programs` has not changed since `9c8261ca`, so the 67 are the programs as they stand. An earlier green run, [48495657715](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48495657715) on `f2512eed`, gave the same result for the programs of that commit (12,892,597 clocks). The record below is an earlier run still.

**Counting.** `sw/programs` holds 72 programs (one `.pasm` file each). Four are shorter variants found by the superoptimiser (`uart_tx_min`, `irda_tx_min`, `edge_stamp_min`, `edge_stamp_any_min`) and are not run here, which leaves 68.

Run: [gl-programs.yaml](../.github/workflows/gl-programs.yaml) run [48440733149](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48440733149), branch `gl-programs` (commit `4456f26`, the firmware of that branch: 66 shipped programs, 154 jobs). The netlist and SDF come from the lock gds run [48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) (commit `05ab685`). Delays are at the typical corner (`nom_typ_1p20V_25C`) with a 20 ns clock.

## Result

- 154 jobs ran on the gates. All 154 match the model on every clock: 11,286,034 clocks and 134,879 output-pin edges compared, with 0 mismatches. Each gate-level trace also equals its RTL trace clock for clock.
- 27 of 27 sigrok decoder checks (`sw/pemu/independent.py`) pass on the gate-level traces.
- Self-test: with one model pin flipped at clock 3000 (`GLP_SELFTEST`), the `uart_tx` job fails at clock 3000.
- The run's only failure was in the RTL step, not on the gates, and it was a harness error. In `usb_device_enum` (`usb_ls_dev.pasm`), at clock 106,690, the RTL lockstep reported a host read of `RAM_DATA` (0x69) as 0x0201 from the RTL and 0x0001 from the model. The host gets 0x0001 from both: the SPI slave loads 0x0001 (`shift_out`), the word its pre-read fetched from RAM[10]. In the same load clock a TX DMA read of RAM[37] (0x0201) used the RAM port, which docs/isa.md section 3a allows ("The clock in which the SPI shifter loads the word is free for the DMA"). The harness read `bus_rdata` in the falling-edge callback before `pe_spi.v`'s falling-edge SCK flops (`sck_s`) updated. So it saw `bus_re` one clock late, and by then the DMA's word had replaced the SRAM output. The same delay meant the model received `bus_pre`/`bus_re` one clock after the RTL acted on them. The pins still matched on every clock. The fix: `test_gl_programs.py` lets the falling edge settle (1 ps) after sampling the pins and before it reads or replays the bus. With the fix, `usb_device_enum` passes the RTL lockstep on all 567,328 clocks (2,480 host reads compared). Neither the chip nor the model changed.
- Runtime: 30 shards. Gate-level simulation took 22,523 s in total, 3,367 s for the longest shard. The RTL steps took 3,995 s in total. The run took 6 h from start to finish because it queued behind other runs.

## How it works

The code is `test/test_gl_programs.py` and `test/gl_programs.py`. Each job is one of these:

- a protocol scenario from `sw/pemu/scenarios.py` that loads a program;
- the exact scenario call of one sigrok decoder check;
- for programs that no scenario loads, the repo's own bench code for that program: autobaud, the DMX512 to WS2812 bridge, reflex, the DAC, the band (`edges` and `drums`), and the synthwave VGA scene with its car (one whole frame, compared with the design's expected frame).

Each job runs twice:

1. **RTL.** Every host access goes over SPI. The model is clocked in lockstep with the RTL, using the same input pins and the bus operations the RTL's SPI slave hands to its core. The pins and every host read are compared, and the bus operations are recorded.
2. **Timed gate level** (`test/sdf.mk`). The SRAM macros' entries are removed from the SDF, because Icarus cannot parse their bus-bit IOPATHs. The netlist has no bus nets, so the model gets the RTL run's recorded bus operations clock by clock, together with the netlist's own input pins. If the netlist's SPI slave acted on a different clock, the pins would differ. Pins written late are compared with the model's value for the first half of the clock, because the falling edge is sampled before they switch.

## Limits

- The three long BERT runs are left out, as in `gl-timed.yaml`; `bert_rx` still runs in 11 shorter jobs.
- The superoptimiser variants (`uart_tx_min`, `irda_tx_min`, `edge_stamp_min`, `edge_stamp_any_min`) are not shipped programs and are not run. At run 48440733149, 66 of the 70 `.pasm` files were shipped.
- Receive-only programs (0 pin edges in the table) drive no output pins. Their gate-level evidence is the data the scenario reads back over SPI and checks. A decoder verdict on them judges the stimulus, not the chip.
- MISO (`uo_out[7]`) is not one of the compared pins. On the gates, host reads are checked only by each scenario's own assertions.
- The run used `gl-programs`' firmware and the harness before the fix above. Since then, main has changed `ws2812.pasm` and `ws2812_bridge.pasm` (bit timing), changed only a comment in `prbs_tx.pasm`, and added `usb_ls_hid.pasm` (job `usb_hid_keyboard`). Main has 67 shipped programs and 155 jobs. The run covers 64 of them as they are on main. On main, with the fix, a local run (Icarus, typ SDF from the same gds run, 20 ns) passed the RTL lockstep for `ws2812`, `dec_ws2812`, `x_dmx_bridge` (`ws2812_bridge`), `bert_loopback` (`prbs_tx`), `usb_device_enum` and `usb_hid_keyboard` (`usb_ls_hid`, 1,604,840 clocks, 8,226 host reads). It also passed the gate-level check, every clock and equal to RTL, for `ws2812`, `dec_ws2812`, `bert_loopback` and `usb_device_enum` (567,328 clocks). `usb_hid_keyboard` and `x_dmx_bridge` have not been run on the gates. The latest run, named at the top of this page, covers them with the fixed harness.
- Only one corner was run (typical), at 20 ns. `gl-timed.yaml` covers all three corners at 15.15 ns for the chip tests.

## Per program

| program | jobs | clocks compared (gates) | pin edges compared | jobs with a mismatch | RTL lockstep failures | decoder |
|---|---:|---:|---:|---:|---:|---|
| autobaud | 1 | 20,883 | 0 | 0 | 0 | - |
| bert_rx | 11 | 505,685 | 10,069 | 0 | 0 | - |
| can_rx | 2 | 77,342 | 18 | 0 | 0 | can PASS |
| can_rx_line | 2 | 67,278 | 14 | 0 | 0 | - |
| can_tx | 3 | 65,111 | 180 | 0 | 0 | can PASS |
| conductor | 1 | 13,680 | 59 | 0 | 0 | - |
| dac | 1 | 41,481 | 286 | 0 | 0 | - |
| dali | 4 | 196,800 | 846 | 0 | 0 | dali PASS |
| dht22 | 3 | 927,319 | 12 | 0 | 0 | am230x PASS |
| dmx_bridge_rx | 1 | 219,035 | 288 | 0 | 0 | - |
| dmx_rx | 3 | 226,107 | 0 | 0 | 0 | uart > dmx512 PASS |
| drums | 1 | 97,206 | 610 | 0 | 0 | - |
| dshot | 2 | 33,246 | 320 | 0 | 0 | - |
| edge_stamp | 1 | 5,289 | 0 | 0 | 0 | - |
| edges | 1 | 97,206 | 610 | 0 | 0 | - |
| eth_rx | 6 | 418,475 | 6,900 | 0 | 0 | - |
| eth_rx_fcs | 3 | 263,347 | 2,133 | 0 | 0 | - |
| eth_rx_line | 1 | 55,125 | 0 | 0 | 0 | - |
| eth_trigger | 2 | 228,989 | 9,670 | 0 | 0 | - |
| eth_tx | 5 | 361,965 | 22,587 | 0 | 0 | - |
| eth_tx_fcs | 2 | 81,454 | 9,910 | 0 | 0 | - |
| hdlc_rx | 3 | 72,640 | 2,021 | 0 | 0 | - |
| hdlc_tx | 2 | 62,182 | 3,725 | 0 | 0 | - |
| i2c_master | 3 | 45,523 | 612 | 0 | 0 | i2c PASS |
| i2s | 3 | 382,585 | 25,417 | 0 | 0 | i2s PASS |
| irda_rx | 4 | 49,531 | 178 | 0 | 0 | - |
| irda_tx | 2 | 28,538 | 268 | 0 | 0 | - |
| jtag | 2 | 40,742 | 892 | 0 | 0 | jtag PASS |
| lin | 3 | 123,983 | 152 | 0 | 0 | uart > lin PASS |
| mdio | 2 | 63,754 | 3,049 | 0 | 0 | mdio PASS |
| nec_ir | 6 | 256,279 | 2,112 | 0 | 0 | ir_nec PASS |
| onewire | 2 | 139,130 | 698 | 0 | 0 | onewire_link > onewire_network PASS |
| pdm_mic | 2 | 122,674 | 8,514 | 0 | 0 | - |
| prbs_tx | 9 | 409,666 | 10,224 | 0 | 0 | - |
| ps2_host | 3 | 67,211 | 26 | 0 | 0 | ps2 PASS |
| pulse_bits | 2 | 77,539 | 0 | 0 | 0 | - |
| qspi_read | 2 | 37,014 | 1,358 | 0 | 0 | - |
| quadrature | 2 | 24,426 | 0 | 0 | 0 | graycode PASS |
| record | 23 | 1,430,776 | 2,775 | 0 | 0 | - |
| reflex | 1 | 12,711 | 1,428 | 0 | 0 | - |
| replay | 8 | 787,715 | 1,428 | 0 | 0 | - |
| replay_ir | 1 | 76,566 | 2,112 | 0 | 0 | - |
| sbus_rx | 3 | 401,117 | 0 | 0 | 0 | uart > sbus_futaba PASS |
| sd_cmd | 1 | 8,727 | 218 | 0 | 0 | spi + sdcard_sd PASS |
| sent_rx | 4 | 127,956 | 0 | 0 | 0 | - |
| smbus_pec | 2 | 42,638 | 866 | 0 | 0 | - |
| spi_device | 2 | 19,548 | 32 | 0 | 0 | spi PASS |
| spi_fast | 1 | 24,631 | 5,123 | 0 | 0 | - |
| spi_master | 7 | 133,923 | 2,819 | 0 | 0 | spi PASS |
| swd | 2 | 106,694 | 2,924 | 0 | 0 | swd PASS |
| synth | 1 | 150,611 | 323 | 0 | 0 | uart > midi PASS |
| tone | 2 | 119,357 | 156 | 0 | 0 | - |
| uart_rx | 6 | 559,849 | 1,109 | 0 | 0 | uart > midi PASS, uart PASS |
| uart_tx | 5 | 56,093 | 853 | 0 | 0 | uart PASS |
| usb_fs_rx | 2 | 63,212 | 0 | 0 | 0 | - |
| usb_ls_dev | 2 | 799,240 | 6,208 | 0 | 1 | usb_signalling > usb_packet > usb_request PASS |
| usb_ls_rx | 4 | 146,656 | 295 | 0 | 0 | usb_signalling > usb_packet PASS |
| usb_ls_tx | 2 | 37,077 | 590 | 0 | 0 | usb_signalling > usb_packet PASS |
| vga_car | 1 | 1,920,941 | 14,970 | 0 | 0 | - |
| vga_pixels | 1 | 432,909 | 5,484 | 0 | 0 | - |
| vga_plasma | 1 | 432,909 | 5,484 | 0 | 0 | - |
| vga_scene | 1 | 1,920,941 | 14,970 | 0 | 0 | - |
| vga_sync | 2 | 2,353,850 | 20,454 | 0 | 0 | - |
| wiegand | 2 | 282,014 | 0 | 0 | 0 | wiegand PASS |
| ws2812 | 3 | 38,571 | 853 | 0 | 0 | rgb_led_ws281x PASS |
| ws2812_bridge | 1 | 219,035 | 288 | 0 | 0 | - |

The rerun command is in the header of [gl-programs.yaml](../.github/workflows/gl-programs.yaml).
