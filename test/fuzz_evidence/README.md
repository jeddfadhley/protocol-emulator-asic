# Random program differential fuzzing

Run from the repository root with Python 3.11+ and Verilator 5. Pass a fresh output directory for each campaign.

```sh
python3 test/fuzz_programs.py --seed 100000 --hours 3 --clocks 1024 --asm-cases 10000 --out overnight
python3 test/fuzz_programs.py --seed 200000 --asm-only --asm-cases 1000000 --out assembler
python3 test/fuzz_programs.py --replay test/fuzz_evidence/asm-trap.json
```

One seed generates three assembled engine images, a register configuration, DMA descriptors, packet RAM contents, pin inputs and SPI traffic. Each case starts a fresh Verilator process with zeroed SRAM. A parallel test port loads the images and programs the registers. During execution, SPI frames go through the serial slave and its registered host decoder at four core clocks per SCK half-period. The model receives the bus operations predicted from the host waveform. The harness checks the RTL bus strobes, addresses, write data, read loads and MISO samples against that prediction.

Every reset, loader and execution clock contributes once to the clock total. The checks cover pins on both clock edges, architectural pin output and OE, shared flags, per-engine stall/timeout/overflow status, all PCs, all six FIFO levels, and write enables, addresses and data at the packet and instruction SRAM ports. The packet write oracle also checks the model's copy-on-write RAM update, including same-value writes. The opcode counters count completed, unannulled instructions in RTL. Reducer trials and smoke tests are excluded.

On a mismatch the CLI saves the case before reducing it. It removes instruction chunks and individual instructions across the three engines until no single instruction deletion reproduces the same discrepancy. The reducer preserves the failing phase and signal, the wrong bits and their direction for pins/flags/levels, the relative PC error per engine, or the exact mismatched bus transaction. The JSON contains the reduced programs, configuration, traffic, original seed, and first divergent clock and values. Replay it with `--replay <file>`. Both a reproduced discrepancy and an assembler property failure give a nonzero exit status. The manual CI job uploads the evidence on failure. Install Hypothesis to enable the additional `--hypothesis N` source strategy used in CI.

## Assembler finding

`.trap -1` assembles successfully with `Program.trap == -1`. Adding `nop` gives a one-word image (`0xa042`) with `trap_reg() == -1`. The hardware trap field is nine bits, and loading this value sets all 15 implemented trap-register bits, including the upper wrap fields. The positive out-of-range address `.trap 512` with `nop` encodes `trap_reg() == 0x0200`, setting a wrap bit and decoding to trap address zero. The minimized input and the expected property failure are in [asm-trap.json](asm-trap.json).

| Assembler input stream | Inputs | Clean rejection | Valid image and exact round trip | Invalid trap configuration | Crashes | Round-trip failures |
|---|---:|---:|---:|---:|---:|---:|
| Seed 100000 | 10,000 | 5,149 | 4,814 | 37 | 0 | 0 |
| Seed 200000 | 1,000,000 | 515,657 | 480,552 | 3,791 | 0 | 0 |
| Total | 1,010,000 | 520,806 | 485,366 | 3,828 | 0 | 0 |

The additional stream's [summary](assembler-million.json) and [oversized-address reproducer](asm-trap-high.json) are saved here. The counts come from the CLI's seeded source generator. Hypothesis was unavailable locally. The manual workflow enables both generators.

A separate exhaustive round-trip check assembled every 16-bit value through `.word`, disassembled it with each side-set width from zero through three, and reassembled the resulting text in 512-word batches. All [262,144 word comparisons](word-roundtrip.json) matched. The existing assembler suite also passed all 41 tests.
