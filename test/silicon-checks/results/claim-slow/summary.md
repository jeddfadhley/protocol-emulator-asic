| program | corner | verdict | patterns | GL edges | C1 pin fails | C1b | off-grid (per pattern) | distinct waveforms | delay min-max (ps) | max same-instant spread (ps) |
|---|---|---|---:|---:|---:|---|---|---:|---|---:|
| dac | slow | PASS | 8 | 2579 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 2420-2450 | 0 |
| dshot | slow | PASS | 8 | 512 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 2420-2450 | 0 |
| i2s | slow | PASS | 8 | 7930 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 2290-2450 | 0 |
| irda_tx | slow | PASS | 8 | 482 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 2420-2450 | 0 |
| irda_tx_min | slow | PASS | 8 | 482 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 2420-2450 | 0 |
| pdm_mic | slow | PASS | 8 | 968 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 1 | 2420-2450 | 0 |
| prbs_tx | slow | PASS | 8 | 323 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 7 | 2420-2450 | 0 |
| reflex | slow | PASS | 8 | 424 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 1 | 2420-2450 | 0 |
| sd_cmd | slow | PASS | 8 | 1916 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 2290-2450 | 0 |
| spi_fast | slow | PASS | 8 | 10252 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 2290-2450 | 0 |
| spi_master | slow | PASS | 8 | 655 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 2290-2450 | 0 |
| uart_tx | slow | PASS | 8 | 350 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 2420-2450 | 0 |
| uart_tx_min | slow | PASS | 8 | 350 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 2420-2450 | 0 |
| vga_pixels | slow | PASS | 8 | 2394 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 2160-3040 | 0 |
| vga_plasma | slow | PASS | 8 | 5411 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 2160-3040 | 0 |
| vga_sync | slow | PASS | 8 | 2142 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 2160-3040 | 0 |
| ws2812 | slow | PASS | 8 | 1280 | 0 | yes | 0 (0,0,0,0,0,0,0,0) | 8 | 2420-2450 | 0 |
| uart_tx_branchy (control) | slow | CONTROL OK (edges moved) | 8 | 350 | 0 | NO | 263 (0,0,68,54,33,40,39,29) | 8 | 2420-2450 | 0 |


OVERALL: PASS (17/17 program-corners pass; control ['CONTROL OK (edges moved)'])
