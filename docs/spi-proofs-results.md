# SPI host-port proofs on the lock commit's RTL

The proofs in [`formal/deep/`](../formal/deep/) for the SPI host port ran again, unchanged, as declared in [`formal/deep/SPI-PREREG-2026-12-16.md`](../formal/deep/SPI-PREREG-2026-12-16.md).
All 15 prover calls passed.

**Counted run:** [49753545555](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49753545555), main `49a46c5a`, 16 December 2026. Tools: Yosys 0.72+2, Yices 2.8.0.
The run's first step checked that `src/` equals the lock commit `05ab6850`'s `src/`. `src/pe_spi.v` is git blob `21b8b364`, the same file as at the first run on 9 Dec.

| Model | What it proves | BMC from reset | Induction | Covers |
|---|---|---|---|---|
| `spi_words` | Command and word bit counts, the write strobe and the read-commit strobe. SCK, CS and MOSI are free | 64 PASSED | 12 PASSED | rated SCK: PASSED |
| `spi_payload` | Direction, command address, burst address increment, the fixed FIFO and RAM addresses, and the 16-bit write word. SCK, CS and MOSI are free | 64 PASSED | 12 PASSED | two-word bursts: PASSED |
| `spi_readback` | A mode-0 read burst of any length at a fixed SCK rate. Each MISO bit is the matching bit of the word loaded on the read strobe. The prefetch, load and commit strobes fall on the right clocks | 1,024 PASSED | 192 PASSED | three-word read: PASSED |
| `spi_readback_variable` | The same with variable SCK. The host launches on either clock edge and holds each SCK level for any time of at least four clocks | 320 PASSED | 32 PASSED | both edges, stretched high and low: PASSED |
| `dma_window` | DMA descriptor address windows (in the same script) | 64 PASSED | 12 PASSED | PASSED |

Depths are solver steps; the SPI models step in half clocks. The longest call was the variable-rate BMC, 121 s.
The JSON record, with the arguments, time and model hash of every call, and both logs are in [`spi-proofs-results/`](spi-proofs-results/).

**What this means.** For any SCK, chip-select and MOSI timing, every command, address, burst and write word reaches the register bus as sent.
In a read burst with each SCK level held at least four clocks, every MISO bit is the register's bit.
The covers reach real transactions, so the assumptions are not vacuous.

**Limits.** The proofs are on the RTL, not the netlist or the layout. The read-back proofs model mode-0 read bursts with one SCK minimum of four clocks. The run repeats proofs written on 9 Dec; it adds no new property.
