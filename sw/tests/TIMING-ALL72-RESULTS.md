# A checked timing verdict for every shipped program: results

Rule: `sw/tests/TIMING-ALL72.md`, pushed in commit `eed09d3a` before the declared run.
Published whatever it shows. **These verdicts come from an enumeration on the model with a bounded
set of data values. They are tested, not proved.** No public count changes in this file. The
guarantee stays "17 of the 48 shipped programs that drive pins".

## Runs

The declared run used a private runner, so its run page is not public. The harness, rule and seed are in this repository: `python3 tests/timing_all72.py record OUT`, then `run OUT --jobs N`, `controls OUT` and `summary OUT` (from `sw/`, as the file header says) repeat it; the declared run took 1 h 17 min on 12 workers.

- Declared run: private home-PC runner, `jeddfadhley/pemu-builds` run 49037909268 (workflow
  `timing-all72.yaml`), harness at `eed09d3a`, seed 20261213, 12 workers. Wall time 1 h 17 min
  (record 45 s, controls 46 s). Peak memory 2.6 GB. No harness crash and no decoder assertion.
- Rerun of 6 programs after two harness bugs (Deviations 1 and 2): harness at `d5efbb85`, same
  seed, Mac, 2 workers, 27 min. The programs are `dshot`, `pdm_mic`, `prbs_tx`, `spi_fast`,
  `replay`, `replay_ir`. Their declared-run results are replaced. Nothing else was rerun.
- Rerun of 2 programs after a firmware change (fix-tools, 14 Dec): `spi_device` (pushes with
  `push iffull noblock`, no autopush) and `can_rx_line` (DLC capped at 8). Same harness and seed,
  Mac, 2 workers. Both keep their verdicts; `can_rx_line` now has 9 coverage targets, 7 not reached.
  Their earlier results are replaced. Nothing else was rerun.

## Positive controls (all seen)

| Control | Result |
|---|---|
| `i2c_stream` in E2 (open drain, 3-tick rise) | moves: largest shift 90 ticks, kinds 1, 2 |
| `ws2812_bridge` (trace environment) | moves: edge shift 17 ticks |
| `eth_tx` with its bit count treated as payload | moves: kinds 1, 2, 3 |
| `sw/tests/timing_ce` counterexamples | 29 of 29 seen (`r10_lc`, `r8_t1b` skipped, as declared) |

## Counts: predicted vs measured (73 configurations)

| Class | Predicted | Measured |
|---|---:|---:|
| N/A (no pin) | 25 | 25 (no OUT or OE write: no C4) |
| A, fixed | 17 | 16. Plus `vga_sync` not exercised, A on the code reached. No C1. |
| B, payload-blind | 10 | 9. `swd`: C2. |
| C, follows the line | 10 (2 as C?) | 6. `dali`: C2. `can_rx_line`, `usb_ls_dev`, `usb_ls_hid`: not exercised. |
| D, timing is the data | 8 | 5. `replay`: C5 as declared (see below). `drums`, `vga_car`: not exercised. |
| E, bounded | 3 | 2. `ws2812_bridge`: C3. |
| Not exercised | 0 (USB possible) | 6: `vga_sync`, `can_rx_line`, `usb_ls_dev`, `usb_ls_hid`, `drums`, `vga_car` |

`can_rx` is C but **vacuous**: it took no TX word in any run.

## Counterexamples (as found, then the rule's consequence)

- **C1 (class A): none.** All 17 tool-unflagged programs showed no kind 1-3 difference in any
  environment (992 data values × 6 environments each). `vga_sync`'s 8,000-tick window did not
  reach its vertical-blanking code, so it is "not exercised" by the gate. It showed no movement
  on the code it reached.
- **C2, `swd` (B):** payload moved the record in 4 of 8 environments (E0s1, E1s0, E1s1, E2s1).
  Kinds 1, 2, 3. First at tick 4808, data values 0 and 1 (first payload word 0x0000 vs 0xFFFF).
  Largest instruction-schedule shift 57 ticks. Words consumed differ, 240 to 264. There was no
  movement in E0s0 or E2s0, or in either scenario trace (`swd`, `swd_errors`). Under the rule the
  declared split was wrong. **`swd` is re-labelled E, measured: up to 57 ticks** in these
  environments. Cause not analysed here.
- **C2, `dali` (C):** payload moved the record only in the open-drain environments: E2s0 (first
  at tick 4430, shift up to 4,502 ticks) and E2s1 (tick 1163, up to 8,954). Kinds 1, 2. No
  movement in E0, E1 or either scenario trace. The plan predicted the tool's feedback flag would
  be conservative here: in the open-drain model it is not. **`dali` is re-labelled E, measured:
  up to 8,954 ticks (E2 only).**
- **C3, `ws2812_bridge` (E):** above the declared bound in 1 of 7 environments. In E1s0 the
  192nd data-pin edge moves 914 ticks at tick 2115, where the bound t / 10 + 3 allows 214. The
  edge count also differs (576 vs 672) and words consumed differ (84 to 98), so the frame
  structure changes, not just the cell lengths. The other 6 environments are within the bound
  (largest 43 ticks). **`ws2812_bridge` keeps class E with the measured bound: up to 2,340 ticks
  of edge shift in E1s0, 43 elsewhere.**
- **C5, `replay` (D):** under the declared formula check, 26 of 48 random word streams had an
  interval off. Post-hoc analysis (not a verdict change): in all 48 streams the output's change
  intervals are exactly the declared intervals, in order. 22 match the declared alignment
  (from word 2). In the 26, the first measured interval is word 1's, because the starting-level
  write (`mov pins, isr`, word 0) is itself an edge when the pin starts at 0. So the miss is the
  check's alignment, not the firmware against its header. Under the rule it stays "C5 as
  declared" and is reported here.
- **C4: none.**

## Not exercised (coverage gate: every flagged line and write site must run)

| Program | Reached | Uncovered program counters | Result on the code reached |
|---|---|---|---|
| `vga_sync` (A) | 8 of 20 | 34, 35, 38, 39, 42, 43, 46, 47, 50, 51, 57, 58 (vertical blanking: the window is under one frame) | A, no movement |
| `can_rx_line` (C) | 2 of 9 | 12, 18, 26, 28, 31, 38, 40 | C, vacuous (no TX taken) |
| `usb_ls_dev` (C?) | 38 of 39 | 221 | the payload moved edges in the `usb_device_enum` trace (up to 1,952 ticks of instruction schedule; kinds 1, 2); no movement elsewhere |
| `usb_ls_hid` (C?) | 39 of 40 | 221 | the same in the `usb_hid_keyboard` trace (up to 1,354 ticks) |
| `drums` (D) | 11 of 22 | 92, 93, 95, 96, 102, 200, 202, 203, 209, 211, 219 | D (moves, as expected) |
| `vga_car` (D) | 14 of 21 | 18, 34, 35, 52, 53, 59, 66 | no movement (it takes no TX word: the car comes from the packet RAM, which was not varied). The source loaded a build that differs from the shipped file (reported as "variant"). |

## Full table

Max shift = the largest instruction-schedule envelope Δ over the environments. For
`ws2812_bridge` and `hdlc_tx` it is the largest edge envelope Δ of the side-set pin.

| Program | Predicted | Verdict | Tool (shipped config) | Envs | Runs | Kinds seen | Max shift (ticks) | Uncovered pcs | CPU s |
|---|---|---|---|---:|---:|---|---:|---|---:|
| `autobaud` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `bert_rx` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `can_rx` | C | C (vacuous: no TX payload taken) | flagged | 8 | 2240 | - | 0 | - | 309.9 |
| `can_rx_line` | C | not exercised (C (vacuous: no TX payload taken) on the code reached) | flagged | 8 | 2240 | - | 0 | 7 | 232.0 |
| `can_tx` | C | C | flagged | 8 | 2240 | - | 0 | - | 279.4 |
| `conductor` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.5 |
| `dac` | A | A | not flagged | 6 | 5952 | - | 0 | - | 1221.8 |
| `dali` | C | C2: payload moved an edge (now E, measured) | flagged | 8 | 2240 | [1, 2] | 8954 | - | 2345.9 |
| `dht22` | C | C | flagged | 8 | 2240 | - | 0 | - | 1874.9 |
| `dmx_bridge_rx` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.5 |
| `dmx_rx` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `drums` | D | not exercised (D on the code reached) | flagged | 7 | 1960 | [1, 2] | 7719 | 11 | 320.3 |
| `dshot` | A | A | not flagged | 6 | 5952 | - | 0 | - | 390.1 |
| `edge_stamp` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `edge_stamp_any_min` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `edge_stamp_min` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `edges` | D | D | flagged | 7 | 1960 | [1, 2] | 0 | - | 869.9 |
| `eth_rx` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `eth_rx_fcs` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `eth_rx_line` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `eth_trigger` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `eth_tx` | B | B | flagged | 8 | 2240 | - | 0 | - | 520.7 |
| `eth_tx_fcs` | B | B | flagged | 8 | 2240 | - | 0 | - | 503.9 |
| `hdlc_rx` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `hdlc_tx` | E | E | flagged | 8 | 2240 | [2, 3] | 0 | - | 997.4 |
| `i2c_master` | B | B | flagged | 8 | 2240 | - | 0 | - | 340.7 |
| `i2c_stream` | E | E | flagged | 8 | 2240 | [1, 2] | 195 | - | 483.6 |
| `i2s` | A | A | not flagged | 6 | 5952 | - | 0 | - | 1573.6 |
| `irda_rx` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.3 |
| `irda_tx` | A | A | not flagged | 6 | 5952 | - | 0 | - | 899.9 |
| `irda_tx_min` | A | A | not flagged | 6 | 5952 | - | 0 | - | 895.6 |
| `jtag` | B | B | flagged | 8 | 2240 | - | 0 | - | 444.2 |
| `lin` | C | C | flagged | 8 | 2240 | - | 0 | - | 2001.9 |
| `mdio` | B | B | flagged | 8 | 2240 | - | 0 | - | 358.3 |
| `nec_ir` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `onewire` | B | B | flagged | 8 | 2240 | - | 0 | - | 1972.9 |
| `pdm_mic` | A | A | not flagged | 6 | 5952 | - | 0 | - | 419.9 |
| `prbs_tx` | A | A | not flagged | 6 | 5952 | - | 0 | - | 454.6 |
| `ps2_host` | C | C | flagged | 8 | 2240 | - | 0 | - | 2097.2 |
| `pulse_bits (autopush at 16)` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `pulse_bits (autopush at 8)` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `qspi_read` | B | B | flagged | 8 | 2240 | - | 0 | - | 399.8 |
| `quadrature` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `record` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `reflex` | A | A | not flagged | 6 | 5952 | - | 0 | - | 911.9 |
| `replay` | D | C5: an edge off the header's formula | flagged | 8 | 2240 | [1, 2] | 0 | - | 193.4 |
| `replay_ir` | D | D | flagged | 7 | 1960 | [3] | 0 | - | 222.6 |
| `sbus_rx` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `sd_cmd` | A | A | not flagged | 6 | 5952 | - | 0 | - | 1261.0 |
| `sent_rx` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `smbus_pec` | B | B | flagged | 8 | 2240 | - | 0 | - | 346.7 |
| `spi_device` | C | C | flagged | 8 | 2240 | - | 0 | - | 192.9 |
| `spi_fast` | A | A | not flagged | 6 | 5952 | - | 0 | - | 804.0 |
| `spi_master` | A | A | not flagged | 6 | 5952 | - | 0 | - | 1295.2 |
| `swd` | B | C2: payload moved an edge (now E, measured) | flagged | 8 | 2240 | [1, 2, 3] | 57 | - | 498.6 |
| `synth` | D | D | flagged | 7 | 1960 | [1, 2, 3] | 1004 | - | 737.5 |
| `tone` | D | D | flagged | 8 | 2240 | [1, 2, 3] | 1636 | - | 805.0 |
| `uart_rx` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.3 |
| `uart_tx` | A | A | not flagged | 6 | 5952 | - | 0 | - | 899.6 |
| `uart_tx_min` | A | A | not flagged | 6 | 5952 | - | 0 | - | 863.8 |
| `usb_fs_rx` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `usb_ls_dev` | C? | not exercised (C2: payload moved an edge (now E, measured) on the code reached) | flagged | 8 | 2240 | [1, 2] | 1952 | 1 | 2284.6 |
| `usb_ls_hid` | C? | not exercised (C2: payload moved an edge (now E, measured) on the code reached) | flagged | 7 | 1960 | [1, 2] | 1354 | 1 | 2047.9 |
| `usb_ls_rx` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `usb_ls_tx` | B | B | flagged | 8 | 2240 | - | 0 | - | 336.4 |
| `vga_car` | D | not exercised (D on the code reached) | flagged | 7 | 1960 | - | 0 | 7 | 323.6 |
| `vga_pixels` | A | A | not flagged | 6 | 5952 | - | 0 | - | 789.9 |
| `vga_plasma` | A | A | not flagged | 6 | 5952 | - | 0 | - | 874.0 |
| `vga_scene` | D | D | flagged | 7 | 1960 | [1, 2] | 4968 | - | 685.8 |
| `vga_sync` | A | not exercised (A on the code reached) | not flagged | 6 | 5952 | - | 0 | 12 | 726.0 |
| `wiegand` | N/A | N/A | no pins | 0 | 0 | - | 0 | - | 0.4 |
| `ws2812` | A | A | not flagged | 6 | 5952 | - | 0 | - | 812.2 |
| `ws2812_bridge` | E | C3: above the declared bound (E, measured) | flagged | 7 | 1960 | [1, 2, 3] | 2340 | - | 479.4 |

Notes on D and E rows: `edges`, `synth`, `tone` passed their formula checks 48 of 48.
`hdlc_tx`: clock-pin edges never moved (Δ 0, every displacement a multiple of 20), within the
bound. Its instruction schedule moves with the payload (kinds 2, 3), as declared for E.
`i2c_stream`: largest shift 195 ticks in E2, within the bound; no movement in E0, E1 or the
traces. Flagged programs whose record never moved under the declared split are reported as their
class (B or C). None is promoted to A.

## Deviations

1. **Harness bug: 4 sources recorded no segment.** The source table named scenarios `dshot`,
   `pdm_mic`, `prbs_tx`, `spi_fast`, which do not exist (they are program names). Those four
   class A programs ran in the declared run on a fallback configuration (the tool's timing
   fields, pin map 0). Fixed in `d5efbb85` to the scenarios that load them (`dshot300`,
   `pdm_sine`, `bert_loopback`, `spi_25mhz`), and those four rerun. They were A in both runs.
2. **Harness bug: coverage targets offset by the load origin.** The harness added the recorded
   origin to the tool's program counters. The engine PC it records counts from the origin, so
   `replay` and `replay_ir` (origin 32) were falsely "not exercised". Fixed in `d5efbb85`, both
   rerun: fully covered. Every other program has origin 0, so nothing else changes.
3. **The `replay` C5 check's alignment** (above) is a flaw in the declared check, found after the
   run. It is not one of the rule's harness-bug kinds, so the declared result stands and the
   analysis is reported beside it. The check was not changed.
4. Trace windows shorter than declared (the recorded segment ended), as the rule allows. Examples:
   `spi_master` 131 ticks, `qspi_read` (`qspi_too_slow`) 188, `ws2812` 462, `replay_min_gap`
   437 (from `record-log.json`; A programs use traces only for their configuration).
5. Class A programs without a source (`reflex`, `irda_tx_min`, `uart_tx_min`) used the declared
   header configuration. `dac` used its test.

## What this does and does not say

The 17 programs the timing tool passes stayed fixed under every data value tried. 16 were checked
on all their code; `vga_sync`'s window was too short to reach every line. For 31 flagged programs
the check gives a per-program verdict. Three hand-declared predictions were wrong (`swd`, `dali`,
`ws2812_bridge`), and the measured shifts are above. Six programs were not driven far enough to
judge. No public page is changed by this file.
