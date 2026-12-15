# board-all, attempt 1 (15 Dec 2026): stopped after 20 units, a bitstream fault

This is the first run of record of the [board-all declaration](../declarations/2026-12-15-board-all.md), kept as it fell. It is **not a witness folder** (it has no `witness.json`) and no unit in it counts for or against the chip. Nothing here was relabelled, rerun or deleted.

## What ran

- **Board:** Digilent Basys 3, USB only, nothing else attached.
- **Bitstream:** `pemu_basys3_rec.bit`, SHA-256 `aeb96d8abcf26f71364e5f4201e9c38056c932a4c70a158cd3fe8e4a057a23fb` (private build run 49437717603, openXC7 flow). The file is in this folder.
- **Tool:** branch `board-all` at `d57c8715`. Session started 15 Dec 2026, 21:22:36 GMT (`board_ledger.json`).
- **Command:** `python3 -m pemu.boardall board <out> --port <Basys 3> --bit pemu_basys3_rec.bit --note "HEAD d57c8715…"`, as declared.

## The stop

The first 20 units of 247 all came back FAIL at clock 0 with the same message. The run was stopped by hand (Ctrl-C, the traceback at the end of `run.log`) while the 21st unit was loading. That unit never ran and has no result. The other 227 units were not played.

## The 20 results, as the tool wrote them

Every one is recorded **FAIL**, and every one also carries a harness-fault flag from the player (a program error or an underrun). The tool labels a unit HARNESS FAULT only when all of its problems are harness faults. Here the wrong inputs also changed the CRCs and the entries, so the label is FAIL. We leave it as written.

| unit | verdict recorded | harness-fault flag | first difference reported | input CRC, board | input CRC, model | changes stored |
|---|---|---|---|---|---|---|
| `s-check_id` | FAIL | program error | clock 0: uio_in fb (model ff) | `b40e43ae` | `bf09283d` | 9 of 11 |
| `s-uart_tx` | FAIL | program error | clock 0: uio_in fb (model ff) | `2ba85b23` | `2a98a92a` | 1 of 74 |
| `s-uart_tx_timing` | FAIL | program error | clock 0: uio_in fb (model ff) | `f6797d08` | `10d534bb` | 1 of 12 |
| `s-uart_rx` | FAIL | program error | clock 0: uio_in fb (model ff), ui_in 00 (model 08) | `0533b834` | `30c38cc1` | 1 of 35 |
| `s-uart_loopback` | FAIL | program error | clock 0: uio_in fb (model ff) | `b2a76252` | `4257e905` | 1 of 48 |
| `s-spi` | FAIL | program error | clock 0: uio_in fb (model ff) | `d18c4af0` | `e7dd3f59` | 1 of 91 |
| `s-sd_cmd` | FAIL | underrun | clock 0: uio_in fb (model ff) | `7baa139d` | `8a12056a` | 1 of 234 |
| `s-spi_master_fast_read` | FAIL | underrun | clock 0: uio_in fb (model ff) | `f03b2117` | `d4f0303f` | 1 of 203 |
| `s-spi_master_read_6mhz` | FAIL | underrun | clock 0: uio_in fb (model ff) | `49055f63` | `e7fafe80` | 1 of 407 |
| `s-spi_master_read_3mhz` | FAIL | underrun | clock 0: uio_in fb (model ff) | `e0baa1b3` | `f4e97620` | 1 of 415 |
| `s-spi_master_read_limit` | FAIL | underrun | clock 0: uio_in fb (model ff) | `1cd5c119` | `2dd60e34` | 1 of 395 |
| `s-spi_master_v4_read` | FAIL | underrun | clock 0: uio_in fb (model ff) | `6704638b` | `61908c6e` | 1 of 877 |
| `s-i2c` | FAIL | underrun | clock 0: uio_in fb (model ff) | `706b84cf` | `ecb1b62e` | 1 of 380 |
| `s-i2c_timeout` | FAIL | underrun | clock 0: uio_in fb (model ff) | `82f4f38c` | `56f79c30` | 1 of 74 |
| `s-ws2812` | FAIL | program error | clock 0: uio_in fb (model ff) | `07a176f1` | `6b1160d2` | 1 of 49 |
| `s-edge_stamp` | FAIL | underrun | clock 0: uio_in fb (model ff), ui_in 00 (model 01) | `2fe1846b` | `83e64149` | 1 of 23 |
| `s-single_step` | FAIL | program error | clock 0: uio_in fb (model ff) | `1e001be5` | `cb8d06c3` | 1 of 28 |
| `s-program_memory` | FAIL | program error | clock 0: uio_in fb (model ff) | `b035d22b` | `5e40813c` | 1 of 33 |
| `s-usb_ls_tx` | FAIL | underrun | clock 0: uio_in fb (model ff) | `270b4bb2` | `bd1a068d` | 1 of 155 |
| `s-eth_loopback` | FAIL | underrun | clock 0: uio_in fb (model ff) | `4d62b68a` | `022cfe95` | 1 of 1386 |

The input CRC differs from the model's in all 20: the chip was not given the declared inputs.

## No output comparison happened

No unit's outputs were validly compared with the model. All 20 stopped at change 0. The output CRCs differ in all 20, but the inputs were wrong in all 20, so that says nothing about the chip. In 19 units the SPI setup never reached the chip, and only the clock-0 entry was stored.

## Diagnosis

The fault is in the bitstream, not in the chip, the driver or the wiring.

- The player memory has 36-bit entries and the recorder memory 72-bit entries. The open-source flow (Yosys and nextpnr-xilinx) placed every ninth bit of both on the block RAM parity pins. In the built bitstream those bits read as 0: bits 8, 17, 26 and 35 of each player entry, and bits 8, 17, 26, 35, 44, 53, 62 and 71 of each recorder entry.
- Player bit 35 is the top bit of the opcode. END became REPEAT with a count of 0 (the program error), and an SPI byte became a plain change. Bits 17 and 26 sit in the time field. Changes that fell on one clock stalled the queue (the underrun).
- The recorder lost `uio_in` bit 2 (entry bit 26), `ui_in` bit 3 (bit 35) and clock-number bit 4 (bit 44) on readback. So `uio_in fb (model ff)` at clock 0 is mostly a recording artefact: the chip did get `ff` there. In `s-edge_stamp` the chip really got a wrong `ui_in` at clock 0.
- A clock-by-clock copy of the player with those four bits cleared predicts the board's input CRC and its flags for 20 of 20 units. In the 20 records, no stored entry has any of the eight ninth-bits set.
- The simulation ran the RTL, not the mapped block RAM, so it could not see this. The chip's own memories do not use parity bits.

`sw/tests/test_rec_parity.py` now reproduces this in simulation. With the fault modelled on the first memory layout, `s-check_id`, `s-uart_rx` and `s-edge_stamp` give the same status words and the same stored entries as the records in this folder.

## What happens next

The declaration's Amendment 1 names the fix (both memories built from memories of 4,096 words of 8 bits), the new bitstream and a fresh run of all 247 units into a new output folder and a new witness folder. This folder stays.

## Files

- `run.log`: the tool's output, with home paths removed and nothing else changed.
- `board_ledger.json`: bitstream hash, tool commit, session.
- `units/<unit>/board_result.json`: the verdict and first divergence as written.
- `units/<unit>/board_record.json.gz`: the board's raw status and dumped entries.
- `units/<unit>/ref.json`, `prog.hex`: the model's counts and CRCs, and the player program that was sent.
- `pemu_basys3_rec.bit`, `.sha256`: the bitstream that ran.
- `SHA256SUMS`: hashes of every file above.
