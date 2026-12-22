| program | corner | verdict | patterns | GL edges | C1 pin fails | C1b | off-grid (per pattern) | distinct waveforms | delay min-max (ps) | max same-instant spread (ps) |
|---|---|---|---:|---:|---:|---|---|---:|---|---:|
| dac | fast | PASS | 8 | 2579 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 1060-1070 | 0 |
| dshot | fast | PASS | 8 | 512 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 1060-1070 | 0 |
| i2s | fast | PASS | 8 | 7930 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 1020-1070 | 0 |
| irda_tx | fast | PASS | 8 | 482 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 1060-1070 | 0 |
| irda_tx_min | fast | PASS | 8 | 482 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 1060-1070 | 0 |
| pdm_mic | fast | PASS | 8 | 968 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 1 | 1060-1070 | 0 |
| prbs_tx | fast | PASS | 8 | 323 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 7 | 1060-1070 | 0 |
| reflex | fast | PASS | 8 | 424 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 1 | 1060-1070 | 0 |
| sd_cmd | fast | PASS | 8 | 1916 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 1020-1070 | 0 |
| spi_fast | fast | PASS | 8 | 10252 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 1020-1070 | 0 |
| spi_master | fast | PASS | 8 | 655 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 1020-1070 | 0 |
| uart_tx | fast | PASS | 8 | 350 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 1060-1070 | 0 |
| uart_tx_min | fast | PASS | 8 | 350 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 1060-1070 | 0 |
| vga_pixels | fast | PASS | 8 | 2394 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 970-1350 | 0 |
| vga_plasma | fast | PASS | 8 | 5411 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 970-1350 | 0 |
| vga_sync | fast | PASS | 8 | 2142 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 970-1350 | 0 |
| ws2812 | fast | PASS | 8 | 1280 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 1060-1070 | 0 |
| uart_tx_branchy (control) | fast | CONTROL OK (edges moved) | 8 | 350 | 0 | NO | 263 (0,0,68,54,33,40,39,29) | 8 | 1060-1070 | 0 |


OVERALL: PASS (17/17 program-corners pass; control ['CONTROL OK (edges moved)'])
