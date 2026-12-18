# Results: the five added programs on the signed-off gate-level netlist

Pre-registration: `PREREG.md` (commit 449d3c0d on branch `gl-added-programs`; 4f4bfdf5 after the rebase onto main),
committed before the counted runs; verdict script `check.py` (commit bd3d2bd9; b5935b53 after the rebase
onto main), also committed before them. All runs 2026-12-18, workflow
`gl-programs.yaml` unchanged, GitHub-hosted. No RTL, harness or firmware
change. No deviation from the pre-registration.

## Summary

All five programs pass every criterion (C1-C6) at all three corners.

| corner | run | SDF | verdict |
|---|---|---|---|
| typ | [50368170559](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/50368170559) | `nom_typ_1p20V_25C` | ALL PASS |
| slow | [50370702907](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/50370702907) | `nom_slow_1p08V_125C` | ALL PASS |
| fast | [50378900818](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/50378900818) | `nom_fast_1p32V_m40C` | ALL PASS |

Netlist: gds run 48342849016 (`lock-candidate`, 05ab6850b), netlist sha256
`3b48a100495b9ddb9ee9623daf3d728aac296d7be62f4822450e010e3ab6732b` (typ SDF
sha256 `01972e23b81b0129a7b9e4a700174f5052e6e467bd9920d90d8e2d9ce42a3201`).
Cell delays, 20 ns clock. In each run the harness self-test (one model pin
flipped at clock 3000 in `uart_tx`) was caught at clock 3000.

## Per program and per job (the same numbers at all three corners)

SDF: `tt_um_jeddfadhley_protocol_emu__nom_typ_1p20V_25C.sdf`

| program | jobs | clocks compared (gates) | pin edges compared | host reads compared (RTL) | verdict |
|---|---|---:|---:|---:|---|
| `spi_master_mode1` | spi_master_mode1, spi_master_mode_limit | 75,114 | 1,321 | 192 | PASS |
| `spi_master_mode2` | spi_master_mode2 | 35,649 | 661 | 100 | PASS |
| `spi_master_mode3` | spi_master_mode3, spi_master_mode_limit | 75,114 | 1,322 | 192 | PASS |
| `spi_device_modes` | spi_device_modes | 74,345 | 113 | 80 | PASS |
| `i2c_target` | i2c_target_100k, i2c_target_400k, i2c_target_host | 151,407 | 72 | 128 | PASS |

| job | RTL clocks | gate clocks | gates = RTL trace |
|---|---:|---:|---|
| spi_master_mode1 | 37,689 | 37,689 | True |
| spi_master_mode2 | 35,649 | 35,649 | True |
| spi_master_mode3 | 37,689 | 37,689 | True |
| spi_master_mode_limit | 37,425 | 37,425 | True |
| spi_device_modes | 74,345 | 74,345 | True |
| i2c_target_100k | 90,889 | 90,889 | True |
| i2c_target_400k | 35,789 | 35,789 | True |
| i2c_target_host | 24,729 | 24,729 | True |

8 jobs, 374,204 clocks in all per corner, every one compared on the gates
and on the RTL; the gate-level pin trace equals the RTL trace on every clock
at every corner. `spi_master_mode_limit` loads modes 1 and 3, so its clocks
appear in both rows.

## Notes

- The pin-edge counts for `spi_device_modes` and `i2c_target` are small
  because in those jobs the chip mostly listens: SCK, MOSI and CS_N (SPI
  device) and SCL (I2C) are inputs, which the harness does not count as
  output edges. The chip's own outputs (MISO; SDA) are
  compared on every clock.
- Re-check: `gh run download <run> -R jeddfadhley/protocol-emulator-asic -p 'glp-shard-*' -D DIR && python3 test/gl-added/check.py DIR`.
- Limits as in the pre-registration: cell delays only, one clock, no wire
  delays or setup/hold checks; device and controller models are the
  scenarios' own.
