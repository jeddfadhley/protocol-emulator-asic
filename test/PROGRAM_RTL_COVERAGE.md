# Shipped program RTL coverage

At `65634bd2c4ec5850bc263640696df5f0a6b53f34` (`v5-final`), 55 of the 62 files in `sw/programs/*.pasm` had a cocotb RTL execution path. The seven new core tests bring that count to 62. Each existing-test link identifies a scenario that the chip test instantiates with `RtlBench`. “Existing” records that source audit. The simulator runs below cover the seven new tests. [Chip test registration](test.py#L293) · [Scenario registry](../sw/pemu/scenarios.py#L709)

The DShot autodetection scenario loads `pulse_bits` for live decoding. The BERT scenarios read `prbs_tx.pasm` and `bert_rx.pasm` when building their PRBS programs. [Autodetect decoder selection](../sw/pemu/autodetect.py#L1619) · [BERT assembly helpers](../sw/pemu/more/bert.py#L205)

Three gaps had existing audio model tests. The four optimized programs had model scenarios under `tools/superopt`, and `uart_tx_min` also had a bounded RTL formal check. The all-program assembler tests in `sw/tests` check encodings. [Band model tests](../sw/tests/test_band.py) · [DAC model tests](../sw/tests/test_dac.py) · [Optimized program model scenarios](../tools/superopt/scenario_check.py) · [UART formal harness](../formal/superopt/run.sh)

The new tests assemble the named files, load them over the core bus and compare pin outputs, output enables, flags and all 1,024 packet-RAM words against the Python core after every rising edge. The existing lockstep also samples the pads in both clock phases and checks engine and DMA state. Counts include program loading and configuration, and exclude reset. [New cocotb tests](test_program_rtl.py) · [Core lockstep](test_cosim.py#L433)

| Program (.pasm) | Previously RTL-tested? | Existing cocotb test | New cocotb test | Icarus / Verilator | Clocks compared per simulator |
|---|---|---|---|---|---:|
| `bert_rx` | Yes | [test_bert_loopback](../sw/pemu/more/bert.py#L532) | — | Existing | — |
| `can_rx` | Yes | [test_can_rx](../sw/pemu/scenarios_ext.py#L413) | — | Existing | — |
| `can_rx_line` | Yes | [test_can_rx_line](../sw/pemu/scenarios_v5.py#L314) | — | Existing | — |
| `can_tx` | Yes | [test_can_tx](../sw/pemu/scenarios_ext.py#L331) | — | Existing | — |
| `conductor` | Yes | [test_music_box](../sw/pemu/scenarios_ext.py#L613) | — | Existing | — |
| `dac` | No | — | `test_dac` | PASS / PASS | 85 |
| `dali` | Yes | [test_dali](../sw/pemu/more/dali.py#L196) | — | Existing | — |
| `dht22` | Yes | [test_dht22](../sw/pemu/scenarios_ext.py#L523) | — | Existing | — |
| `dmx_rx` | Yes | [test_dmx_rx](../sw/pemu/scenarios_ext.py#L565) | — | Existing | — |
| `drums` | No | — | `test_drums` | PASS / PASS | 4,548 |
| `dshot` | Yes | [test_dshot600](../sw/pemu/more/dshot.py#L136) | — | Existing | — |
| `edge_stamp` | Yes | [test_edge_stamp](../sw/pemu/scenarios.py#L375) | — | Existing | — |
| `edge_stamp_any_min` | No | — | `test_edge_stamp_any_min` | PASS / PASS | 87 |
| `edge_stamp_min` | No | — | `test_edge_stamp_min` | PASS / PASS | 88 |
| `edges` | No | — | `test_edges` | PASS / PASS | 61 |
| `eth_rx` | Yes | [test_eth_rx](../sw/pemu/scenarios.py#L607) | — | Existing | — |
| `eth_rx_fcs` | Yes | [test_eth_rx_fcs](../sw/pemu/scenarios_v5.py#L94) | — | Existing | — |
| `eth_rx_line` | Yes | [test_eth_rx_line](../sw/pemu/scenarios_v5.py#L248) | — | Existing | — |
| `eth_trigger` | Yes | [test_eth_trigger](../sw/pemu/more/ethtrigger.py#L92) | — | Existing | — |
| `eth_tx` | Yes | [test_eth_tx](../sw/pemu/scenarios.py#L565) | — | Existing | — |
| `eth_tx_fcs` | Yes | [test_eth_tx_fcs](../sw/pemu/scenarios_v5.py#L56) | — | Existing | — |
| `hdlc_rx` | Yes | [test_hdlc_rx](../sw/pemu/more/hdlc.py#L315) | — | Existing | — |
| `hdlc_tx` | Yes | [test_hdlc_tx](../sw/pemu/more/hdlc.py#L284) | — | Existing | — |
| `i2c_master` | Yes | [test_i2c](../sw/pemu/scenarios.py#L294) | — | Existing | — |
| `i2s` | Yes | [test_i2s](../sw/pemu/more/i2s.py#L147) | — | Existing | — |
| `irda_rx` | Yes | [test_irda_rx](../sw/pemu/more/irda.py#L213) | — | Existing | — |
| `irda_tx` | Yes | [test_irda_tx](../sw/pemu/more/irda.py#L178) | — | Existing | — |
| `irda_tx_min` | No | — | `test_irda_tx_min` | PASS / PASS | 358 |
| `jtag` | Yes | [test_jtag](../sw/pemu/more/jtag.py#L235) | — | Existing | — |
| `lin` | Yes | [test_lin](../sw/pemu/more/lin.py#L235) | — | Existing | — |
| `mdio` | Yes | [test_mdio](../sw/pemu/more/mdio.py#L234) | — | Existing | — |
| `nec_ir` | Yes | [test_nec_ir](../sw/pemu/scenarios_ext.py#L125) | — | Existing | — |
| `onewire` | Yes | [test_onewire](../sw/pemu/scenarios_ext.py#L54) | — | Existing | — |
| `pdm_mic` | Yes | [test_pdm_sine](../sw/pemu/more/pdm.py#L197) | — | Existing | — |
| `prbs_tx` | Yes | [test_bert_prbs7_reference](../sw/pemu/more/bert.py#L496) | — | Existing | — |
| `ps2_host` | Yes | [test_ps2](../sw/pemu/scenarios_ext.py#L178) | — | Existing | — |
| `pulse_bits` | Yes | [test_autodetect_dshot](../sw/pemu/more/autodetect.py#L1009) | — | Existing | — |
| `qspi_read` | Yes | [test_qspi](../sw/pemu/more/limits.py#L225) | — | Existing | — |
| `quadrature` | Yes | [test_encoder](../sw/pemu/scenarios_ext.py#L498) | — | Existing | — |
| `record` | Yes | [test_replay](../sw/pemu/more/replay.py#L107) | — | Existing | — |
| `replay` | Yes | [test_replay](../sw/pemu/more/replay.py#L107) | — | Existing | — |
| `replay_ir` | Yes | [test_replay_ir](../sw/pemu/more/replay.py#L181) | — | Existing | — |
| `sbus_rx` | Yes | [test_sbus](../sw/pemu/more/sbus.py#L152) | — | Existing | — |
| `sd_cmd` | Yes | [test_sd_cmd](../sw/pemu/scenarios.py#L267) | — | Existing | — |
| `sent_rx` | Yes | [test_sent](../sw/pemu/more/sent.py#L185) | — | Existing | — |
| `smbus_pec` | Yes | [test_smbus_pec](../sw/pemu/more/limits.py#L415) | — | Existing | — |
| `spi_device` | Yes | [test_spi_device](../sw/pemu/scenarios_ext.py#L461) | — | Existing | — |
| `spi_fast` | Yes | [test_spi_25mhz](../sw/pemu/more/limits.py#L94) | — | Existing | — |
| `spi_master` | Yes | [test_spi](../sw/pemu/scenarios.py#L121) | — | Existing | — |
| `swd` | Yes | [test_swd](../sw/pemu/scenarios_ext.py#L256) | — | Existing | — |
| `synth` | Yes | [test_midi_synth](../sw/pemu/scenarios_ext.py#L647) | — | Existing | — |
| `tone` | Yes | [test_music_box](../sw/pemu/scenarios_ext.py#L613) | — | Existing | — |
| `uart_rx` | Yes | [test_uart_rx](../sw/pemu/scenarios.py#L87) | — | Existing | — |
| `uart_tx` | Yes | [test_uart_tx](../sw/pemu/scenarios.py#L55) | — | Existing | — |
| `uart_tx_min` | No | — | `test_uart_tx_min` | PASS / PASS | 197 |
| `usb_fs_rx` | Yes | [test_usb_fs_rx](../sw/pemu/scenarios_v5.py#L202) | — | Existing | — |
| `usb_ls_rx` | Yes | [test_usb_ls_rx](../sw/pemu/scenarios.py#L473) | — | Existing | — |
| `usb_ls_tx` | Yes | [test_usb_ls_tx](../sw/pemu/scenarios.py#L430) | — | Existing | — |
| `vga_pixels` | Yes | [test_vga](../sw/pemu/scenarios_ext.py#L588) | — | Existing | — |
| `vga_sync` | Yes | [test_vga](../sw/pemu/scenarios_ext.py#L588) | — | Existing | — |
| `wiegand` | Yes | [test_wiegand](../sw/pemu/more/wiegand.py#L166) | — | Existing | — |
| `ws2812` | Yes | [test_ws2812](../sw/pemu/scenarios.py#L346) | — | Existing | — |

Each simulator compared **5,424 clocks** (368 setup and 5,056 execution). Together they checked 10,848 clocks and made 11,108,352 post-edge packet-RAM word comparisons.

## Stimulus and reproduction

| Program | Independently checked behavior |
|---|---|
| `dac` | Three MSB-first words streamed continuously by DMA across packet-RAM addresses 1023, 0 and 1, followed by a held final bit. |
| `drums` | A zero-gap kick on engine 2 reaches two rising edges with a 2,051-clock first high pulse. The noise pin stays low. |
| `edge_stamp_any_min` | Input starts high and changes six times. RX DMA stores all six timestamps with the injected spacings. |
| `edge_stamp_min` | Same stimulus. RX DMA stores five timestamps beginning with the first rise and preserves the subsequent spacings. |
| `edges` | Four chord levels, 9, F, 6 and 0, with programmed durations of 3, 8, 11 and 4 clocks, followed by silence. |
| `irda_tx_min` | Back-to-back bytes A6 and 59, LSB first. Each zero produces a three-clock flash in a 16-clock bit cell. |
| `uart_tx_min` | Back-to-back 8N1 frames for A6 and 59, eight clocks per bit, followed by idle high. |

Icarus 12.0 and Verilator 5.052 each ran seven tests with cocotb 2.0.1. Both runs had seven passes, zero failures, zero skips and zero RTL/model mismatches. Run from the repository root with a private temporary directory and one simulator at a time.

```sh
cd test
TMPDIR=$(mktemp -d)
export TMPDIR
for sim in icarus verilator; do
    make TB=core SIM="$sim" SIM_BUILD="$TMPDIR/build-$sim" \
        COCOTB_TEST_MODULES=test_program_rtl \
        COCOTB_RESULTS_FILE="$TMPDIR/$sim.xml" > "$TMPDIR/$sim.log" 2>&1 || exit 1
    rg 'compared [0-9]+ clocks|TESTS=7' "$TMPDIR/$sim.log"
done
```
