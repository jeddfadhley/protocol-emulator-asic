# Unbounded properties

Each proved row has a reset-reachable base and a successful inductive step for the same model. The base column gives the number of verified states, starting at step 0. For a firmware tail, induction starts at the stated boundary. The base includes at least k consecutive states satisfying the stronger invariant. The ledger records individual retries, exact bounds and model hashes. [Attempt ledger](attempts.tsv) · [All bounded and mutation results](results.md)

| Property | Result | Base states | Induction begins | Actual k | Base s | Step s | Solver model |
|---|---|---:|---:|---:|---:|---:|---|
| FIFO occupancy, pointers and tracked word | Proved | 20 | 0 | 1 | 25.854 | 0.253 | `pe_fifo` |
| Engine execution and FIFO safety | Proved | 7 (prefix) | 0 | 2 | 32.051 | 8.932 | `pe_engine` |
| DMA arbitration and FIFO safety | Proved | 64 | 0 | 3 | 8.048 | 0.249 | `pe_dma` |
| MAC sequencer and RAM controls | Proved | 64 | 0 | 3 | 28.908 | 0.415 | `pe_mac` |
| Line recovery and sticky flags | Proved | 64 | 0 | 2 | 6.077 | 0.229 | `pe_line` |
| Host bus decode | Proved | 64 | 0 | 3 | 0.720 | 0.139 | `f_hostdec` |
| Core and submodule assertions | Proved | 4 (prefix) | 0 | 3 | 32.027 | 27.637 | `pe_core` |
| Matched-decision engine timing | Proved | 6 | 0 | 1 | 14.017 | 1.772 | `ni_decisions` |
| Restricted-program engine timing | Proved | 12 | 0 | 1 | 27.904 | 1.087 | `ni_straight` |
| Complete pin-write footprint | Proved | 12 | 0 | 1 | 22.742 | 4.224 | `ni_pad_foot` |
| Half-clock pin path | Proved | 12 | 0 | 3 | 0.291 | 0.151 | `ni_pins` |
| Two-chip physical pads, matched decisions | Proved | 5 | 0 | 2 | 1.656 | 59.603 | 67 original assertions, 27 helpers, 31 checked preservation/recombination obligations. Direct bound 8, k=4 in 666.192 s. Direct bound 16, k=4 in 578.567 s |
| Two-chip physical pads, restricted programs | Proved | 5 | 0 | 2 | 1.407 | 52.512 | 76 original assertions, 27 helpers, 34 checked preservation/recombination obligations. Direct bound 16, k=4 in 1165.302 s |
| UART timing at physical pads | Proved | 12 | 0 | 3 | 1.467 | 9.640 | `ni_uart` |
| Half-clock transformation for the cut chip | Proved | 24 | 0 | 1 | 0.171 | 0.132 | `xh_cell + 152-block structural certificate` |
| MAC constant time | Proved | 24 | 0 | 2 | 7.696 | 0.164 | `mac_ct` |
| Manchester ISA refinement | Proved | 12 | 0 | 1 | 1.675 | 0.197 | `man` |
| Speed restructure with a common shipping Manchester decoder | Proved | 4 | 1 | 1 | 3.046 | 79.933 | Retained state plus all 618 comparisons at an arbitrary state |
| Per-pin data value at OE release | Proved | 24 | 0 | 3 | 0.909 | 0.110 | `ni_release_all_pins` |
| Three-channel DMA address windows | Proved | 64 | 0 | 1 | 20.751 | 0.394 | `dma_window` |
| Host SPI command and word counts | Proved | 64 | 0 | 1 | 0.629 | 0.202 | `spi_words` |
| Host SPI direction, burst address and received payload | Proved | 64 | 0 | 1 | 1.003 | 0.083 | `spi_payload` |
| Host SPI read strobes and MSB-first MISO, variable SCK | Proved | 320 | 0 | 8 | 64.995 | 0.298 | `spi_readback_variable_variable_edges` |
| Six-word UART TX arbitrary push timing | Proved | 32 | 13 | 1 | 3.669 | 0.178 | `uart_tx_relation_uart2` |
| Five-word UART TX arbitrary push timing | Proved | 32 | 13 | 1 | 2.702 | 0.177 | `uart_tx_min_relation_uart2` |
| SENT receiver arbitrary stream | Proved | 40 | 17 | 8 | 1.639 | 11.054 | `sent_relation3` |
| SPI master divider 0 arbitrary push timing | Proved | 36 | 13 | 3 | 5.221 | 0.228 | `spi_rel1` |
| SPI master divider 1 fixed two pushes | Proved | 176 | 160 | 1 | 0.568 | 0.092 | `spi_tail1_flat` |
| SPI master divider 2 fixed two pushes | Proved | 246 | 230 | 1 | 0.916 | 0.097 | `spi_tail2_flat` |
| SPI master divider 3 fixed two pushes | Proved | 316 | 300 | 1 | 1.316 | 0.095 | `spi_tail3_flat` |
| Ethernet arbitrary frame and periodic normal link pulses | Proved | 144 | 128 | 1 | 0.547 | 0.131 | `eth_link2` |
| WS2812 arbitrary colour | Proved | 296 | 280 | 1 | 9.160 | 0.088 | `ws2812_tail_flat` |
| IrDA two arbitrary bytes | Proved | 366 | 350 | 2 | 2.370 | 0.209 | `irda_tail_final` |
| I²C master arbitrary stretch up to 3 on each fall | Proved | 211 | 195 | 1 | 4.139 | 0.133 | `i2c_tail_spec_flat` |
| I²C master common stretch up to 8 after every fall | Proved | 261 | 245 | 1 | 74.389 | 0.138 | `i2c_tail_once_flat` |
| UART RX jitter and framing error | Proved | 416 | 400 | 1 | 63.035 | 0.099 | `uart_rx_tail_flat` |

36 of 36 property groups have a complete unbounded certificate (measured on the pre-fix RTL `65634bd`; rerun on the lock commit pending). Rows for firmware describe the stimulus limits of the individual protocol harnesses. A prefix taken from a timeout counts only solver queries that completed before the interrupted query. The Ethernet theorem uses the frame and link-pulse specification in the report. The original indefinite-idle claim has a concrete counterexample.
