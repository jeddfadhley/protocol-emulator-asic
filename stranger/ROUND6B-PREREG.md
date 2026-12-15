# Round 8: the Round 6 attempts with the chip feeding its own queue (pre-registration)

**Name.** The owner named this round **Round 8** on 15 Dec 2026, before the push. Its files keep the working name `round6b` (this file, `stranger/round6b/`, `sw/board/round6b*.py`, `round6b_*.sh`). "Round 6b" below means Round 8.

The owner filled in the prediction below. The commit that holds the filled file is then pushed before any board run of this round. The next commit records that commit and its push time in `stranger/round6b/PREREG` and changes nothing else. Nothing below changes after that push. What happens goes in ROUND6B-RESULTS.md.

## Why

Round 6 ran 37 blind-written transmitters on the FPGA board. One judge decoded 19. The prediction was 31. Rounds 7c and 7d repeated the run with a faster host link and both judges.

| Round | Host read | `send()` carried | Judges | PASS | FAIL | Harness faults | Not run |
|---|---|---|---|---|---|---|---|
| [6](ROUND6-BOARD-RESULTS.md) | 16 ms | word by word over USB | stand-in only | 19 | 14 | 4 | 0 |
| [7c](../docs/lab-2026-12-14.md#round-7c) | 1 ms | word by word over USB | both | 21 | 13 | 3 | 0 |
| [7d](../docs/lab-2026-12-14.md#round-7d) | 1 ms | word by word over USB | both | 27 | 6 | 2 | 2 |

Six attempts still failed in 7d. Each one calls `send()` in its scenario. The bench carried `send()` as one queue write per word. It read the queue level over USB whenever its own count reached four. Chronium's transmit queue holds four words, and a USB read took 1 ms. Five of the six programs empty the queue in under 1 ms, so they ran out of data mid-frame.

A faster serial link does not fix this. On the reference model, a link five times faster with the same 1 ms read fails all six.

| Attempt | Queue empties in | 1 MBd, 1 ms read | 5 MBd, 1 ms read | 5 MBd, 0.125 ms read | Words from the chip's RAM |
|---|---|---|---|---|---|
| `usb_power_delivery` | 0.26 ms | FAIL | FAIL | FAIL | PASS 8/8 |
| `morse` | 0.11 ms | FAIL | FAIL | FAIL | PASS 18/18 |
| `rc_encode` | 0.21 ms | FAIL | FAIL | FAIL | PASS 10/10 |
| `miller` | 0.45 ms | FAIL | FAIL | FAIL | PASS 12/12 |
| `ook` | 0.04 ms | FAIL | FAIL | FAIL | PASS 272/272 |
| `dcf77` | 12 ms | FAIL | FAIL | FAIL | FAIL 2/177 |

*Reference model behind the bridge's byte protocol. "Queue empties in" is the shortest time the engine takes four words. The 0.125 ms read is one USB microframe, below what the board's FTDI chip offers.*

Round 6b asks one question. Do the same attempts decode from the board's pins when the chip's own packet RAM and DMA carry `send()`?

Round 6b is a new round, not a rerun. Round 6's count stays 19 of 37 by one judge. Round 7c's 21 of 37 stays the result of record for `send()` over USB. Every report of Round 6b's count states Round 6's 19 beside it, and 7c's 21 and 7d's 27, never instead of them.

## The changes

There are two: how `send()` is carried, and how the host batches its USB traffic. Both are in the harness, on the host side of the SPI pins.

| | Rounds 6, 7c, 7d | Round 6b |
|---|---|---|
| `send(engine, words)` | One queue write per word. A STATUS read over USB when the host's count of the queue reaches four | The words go into the packet RAM in one burst. The engine's transmit DMA channel then feeds the queue. `send()` returns when the channel's COUNT reads 0 |
| Posted register writes | One USB transfer each | Held in the host and sent together before the next read or wait. Same bytes, same order |
| Reply bytes | pyftdi's serial `read()`. It sleeps 10 ms whenever one USB poll finds no byte | Read from the FTDI device directly, one 1 ms poll at a time |
| Words per second into the queue, 100-word `send()` | 3,000 on the model. Longest wait between two words 1.12 ms | 31,400 on the model, RAM load included. Longest wait between two words 1 clock |

The packet RAM and the DMA channels are part of the chip ([isa.md, section 3a](../docs/isa.md#3a-packet-ram-and-dma)). Four of the 37 attempts already use them in their own scenarios.

The new `send()` follows one rule for every attempt. It applies to engines 0 and 1. A scenario that touches the packet RAM or a DMA channel itself keeps the old `send()` from that point on. No attempt is treated by name.

## What this round does not test

The chip sees different SPI traffic in the 27 attempts that call `send()`. Rounds 6, 7c and 7d tested each transmitter with the host feeding it as its scenario asked, over USB. Round 6b tests the same engine program and the same messages with the chip feeding itself. The harness chose that feed. The agents did not.

A Round 6b PASS therefore reads "decodes with `send()` carried by RAM and DMA". It is never added to a count from Rounds 6, 7c or 7d.

## What stays the same

| Item | Value |
|---|---|
| Lock RTL | `src/`, unchanged. The runner refuses if `src/` differs from the pre-registration commit |
| Bitstream | `pemu_basys3.bit` of Rounds 6 to 7d, SHA-256 `350824c426b26107e8bfeba8608a2a78b23e7fb39195bd9e5123b09ba91dff4f` |
| Attempts | The 37 of Round 6, from `stranger/round7/attempts.txt`, SHA-256 `caa4a2f5458d938e7133a6cc73810ecb2a69d6d525eb6e7a4e49a4b1dfd6b6c0` |
| Programs and scenarios | `stranger/<name>/`, byte-identical to source commits `05cb9175` and `0c807580`. The runner checks with `git diff --quiet` before each try |
| Seeds | The judge's generator, `random.Random(f"{name}:{judge.beacon_for(name)}")`. The messages are the ones Round 6 sent |
| Capture plan | `stranger/round7/plan.json`, SHA-256 `6a134bfd386cda764249f439b5cf5dc9a278f6ab2b501c6d3580d788ce9667de`. Burst windows are not widened |
| Chip clock | 50 MHz |
| Host link | pyftdi 0.57.2 and pyusb 1.3.1, `ftdi://0x0403:0x6010/2`, 1,000,000 Bd, latency timer 1 ms |
| Analyser | Seeed XIAO RP2040 with sigrok-pico, as Rounds 6 to 7d |
| Capture tool | sigrok-cli `0.8.0-git-f44dd91` with libsigrok `0bc24877` |
| Inputs | JC1 to JC4 wired to GND at JC5. The runner checks them before each group |
| Judges | Both. The stand-in on the Mac, and sigrok-cli 0.7.2 on GitHub |
| Runner | `sw/board/round7.py` and `sw/board/round6.py`, byte copies from commit `e477020f`. `round6b.py` imports them and replaces the bench's `send()`, the link's batching, the output folder and the gate |

No new device is needed. The second judge is a GitHub job. No second analyser and no bench instrument is added.

## Rules

Round 6's rules apply, with Round 7's two clarifications and Round 7d's inputs check. The texts of record are [ROUND6-BOARD.md](https://github.com/jeddfadhley/protocol-emulator-asic/blob/0212cd9b/stranger/ROUND6-BOARD.md) and [ROUND7-BOARD.md](https://github.com/jeddfadhley/protocol-emulator-asic/blob/a8853688/stranger/ROUND7-BOARD.md#rules).

- **PASS** needs all of these. The scenario runs to its end without raising. The capture is complete. Both judges give PASS. The decoded texts equal the scenario's list exactly, and no annotation names a warning or an error.
- **FAIL** is anything else, except a harness fault. A FAIL is never rerun.
- **A harness fault** is a link failure, a sigrok-cli failure, a missing start line, a scenario that outlasts its capture window, a failed wiring or inputs check, or a runner crash. It is rerun with the same seed at most twice. After three faulted tries the attempt stays in the 37 and is not a PASS.
- **All 37 run.** No verdict is carried over from an earlier round.
- **The gate.** The runner stops before any attempt if a read takes over 2 ms, or if the send check fails. A stop at the gate is not a run.

The send check is new and is not an attempt. An engine that only takes words receives 200 words through the new `send()`. The check passes when the DMA count reaches 0, the queue ends empty and the overflow flag stays clear.

## Controls

| Control | When | Expected |
|---|---|---|
| The 37 on the model with the old `send()` | Done, Round 6's dry run | 31 PASS, 6 FAIL |
| The 37 on the model with the new `send()`, through the runner | Done, 15 Dec | 36 PASS, 1 FAIL, 0 harness faults |
| `rc_encode` and `miller` on the board with the old `send()` and the new batching, same session, after group 1 | At the bench | Both FAIL, as in 7c and 7d. Not counted. Output in `stranger/round6b/control/` |
| Each try logs how its `send()` calls were carried | At the bench, `sends.jsonl` | The counts in the table below |
| Programs unchanged, `src/` unchanged, bitstream hash | Before each try or start | The runner refuses otherwise |
| Wiring check and inputs check | Before each group | As Round 7d |

The board control shows that the board still starves those two programs that day without the change. If either control passes, the results page says so, and the 6b count is reported with that warning.

## Headline

"**N of 37 capturable attempts decode from the board's pins with `send()` carried by the chip's packet RAM and DMA. With `send()` carried word by word over USB, 19 of 37 did in Round 6 by one judge, and 21 in Round 7c and 27 in Round 7d by both.**" N is the number that PASS both judges. The harness faults are reported by name beside it.

## Prediction

**Owner's prediction (15 Dec 2026, before the push): 34 PASS, range 30 to 36.** The owner accepted Claude's suggestion unchanged; the reasoning is Claude's.

The suggestion was **34 PASS, range 30 to 36.** The model gives 36 PASS and 1 FAIL. The suggestion takes two off for the 13 ms burst windows of `counter` and `stepper_motor`. The low end allows four more losses among the five B attempts and the attempts whose SPI traffic changes. **A count of 37 would need `dcf77` to pass, which the model does not predict.**

The reasons, by letter.

- **A.** Passed both judges in 7d, or in 7c for group 3. The model passes with the new `send()`.
- **B.** Failed in 7c and 7d because the queue ran dry. The model passes with the new `send()`.
- **C.** Fails on the model with either `send()`. The cause is not the feed.
- **D.** Harness fault in 7d. The scenario outlasted its 13 ms window. Batching cuts `stepper_motor` from 63 USB transfers to 1, and the direct read removes a 10 ms sleep.

| Group | Attempt | Round 6 | 7c | 7d | How 6b feeds it | Model, new `send()` | Suggested | Reason |
|---|---|---|---|---|---|---|---|---|
| 1 | `usb_power_delivery` | FAIL | FAIL | FAIL | RAM + DMA, 8 sends, 92 words | PASS 8/8 | PASS | B |
| 1 | `morse` | FAIL | FAIL | FAIL | RAM + DMA, 1 send, 80 words | PASS 18/18 | PASS | B |
| 1 | `rc_encode` | FAIL | FAIL | FAIL | RAM + DMA, 1 send, 20 words | PASS 10/10 | PASS | B |
| 1 | `em4305` | FAIL | PASS | PASS | RAM + DMA, 1 send, 40 words | PASS 34/34 | PASS | A |
| 1 | `ir_sirc` | FAIL | PASS | PASS | no send() | PASS 7/7 | PASS | A |
| 1 | `ir_rc6` | PASS | FAIL | PASS | no send() | PASS 8/8 | PASS | A |
| 1 | `t55xx` | PASS | PASS | PASS | no send() | PASS 8/8 | PASS | A |
| 1 | `dsi` | PASS | PASS | PASS | RAM + DMA, 8 sends, 8 words | PASS 16/16 | PASS | A |
| 1 | `caliper` | FAIL | PASS | PASS | RAM + DMA, 1 send, 32 words | PASS 16/16 | PASS | A |
| 1 | `counter` | fault | fault | fault | RAM + DMA, 1 send, 12 words | PASS 183/183 | PASS | D. Fault risk |
| 1 | `dcf77` | FAIL | FAIL | FAIL | RAM + DMA, 3 sends, 12 words | FAIL 2/177 | FAIL | C |
| 1 | `em4100` | FAIL | PASS | PASS | RAM + DMA, 1 send, 30 words | PASS 3/3 | PASS | A |
| 1 | `miller` | FAIL | FAIL | FAIL | RAM + DMA, 12 sends, 39 words | PASS 12/12 | PASS | B |
| 1 | `ook` | fault | FAIL | FAIL | RAM + DMA, 8 sends, 24 words | PASS 272/272 | PASS | B |
| 1 | `sae_j1850_vpw` | FAIL | FAIL | PASS | RAM + DMA, 6 sends, 42 words | PASS 42/42 | PASS | A |
| 1 | `sdq` | PASS | PASS | PASS | RAM + DMA, 1 send, 41 words | PASS 41/41 | PASS | A |
| 1 | `spdif` | PASS | fault | PASS | own RAM + DMA | PASS 31/31 | PASS | A. Fault risk |
| 1 | `stepper_motor` | PASS | fault | fault | own RAM + DMA | PASS 134/134 | PASS | D. Fault risk |
| 1 | `am230x` | PASS | PASS | PASS | RAM + DMA, 16 sends, 24 words | PASS 40/40 | PASS | A |
| 1 | `dali` | PASS | PASS | PASS | no send() | PASS 18/18 | PASS | A |
| 1 | `ir_nec` | PASS | PASS | PASS | RAM + DMA, 8 sends, 8 words | PASS 8/8 | PASS | A |
| 1 | `onewire_link` | PASS | PASS | PASS | RAM + DMA, 1 send, 14 words | PASS 88/88 | PASS | A |
| 1 | `ps2` | PASS | PASS | PASS | RAM + DMA, 1 send, 16 words | PASS 16/16 | PASS | A |
| 1 | `rgb_led_ws281x` | PASS | FAIL | PASS | own RAM + DMA | PASS 27/27 | PASS | A |
| 1 | `uart` | PASS | PASS | PASS | RAM + DMA, 1 send, 25 words | PASS 25/25 | PASS | A |
| 1 | `usb_signalling` | PASS | PASS | PASS | own RAM + DMA | PASS 488/488 | PASS | A |
| 1 | `pjdl-r4` | FAIL | FAIL | PASS | RAM + DMA, 5 sends, 33 words | PASS 5/5 | PASS | A |
| 1 | `qi-r4` | FAIL | PASS | PASS | no send() | PASS 6/6 | PASS | A |
| 1 | `ir_rc5-r4` | PASS | PASS | PASS | no send() | PASS 16/16 | PASS | A |
| 1 | `ir_irmp-r4` | FAIL | PASS | PASS | RAM + DMA, 1 send, 16 words | PASS 8/8 | PASS | A |
| 2 | `sda2506` | PASS | PASS | PASS | RAM + DMA, 1 send, 48 words | PASS 24/24 | PASS | A |
| 2 | `microwire` | fault | PASS | PASS | RAM + DMA, 1 send, 39 words | PASS 288/288 | PASS | A |
| 2 | `sle44xx` | PASS | FAIL | PASS | RAM + DMA, 1 send, 36 words | PASS 12/12 | PASS | A |
| 2 | `xy2-100` | fault | FAIL | PASS | RAM + DMA, 1 send, 24 words | PASS 24/24 | PASS | A |
| 2 | `graycode` | PASS | FAIL | PASS | RAM + DMA, 1 send, 64 words | PASS 64/64 | PASS | A |
| 3 | `i2c` | PASS | PASS | not run | RAM + DMA, 62 sends, 62 words | PASS 49/49 | PASS | A |
| 3 | `wiegand` | FAIL | PASS | not run | RAM + DMA, 8 sends, 40 words | PASS 8/8 | PASS | A |

Totals on the model: 36 PASS, 1 FAIL. By reason: 29 A, 5 B, 1 C, 2 D. The new `send()` carries data in 27 of the 37. "Round 6" is the stand-in's verdict. "fault" is a harness fault after three tries.

Three risks sit outside the model. The new `send()` has never run on the board. Batched writes and direct reads have never run over pyftdi on the board. The burst windows of `counter` and `stepper_motor` leave 2 to 4 ms on the estimate below.

| Burst attempt | Window | 7d, capture start to scenario end | USB transfers out, 7d | USB transfers out, 6b | Estimate for 6b |
|---|---|---|---|---|---|
| `counter` | 13.3 ms | 18 ms | 35 | 2 | 9 ms |
| `stepper_motor` | 13.3 ms | 22 ms | 63 | 1 | 11 ms |
| `xy2-100` | 20.0 ms | 19 ms | 55 | 1 | 10 ms |
| `spdif` | 26.7 ms | 26 to 30 ms | 112 | 1 | 13 ms |
| `microwire` | 26.7 ms | 20 ms | 67 | 1 | 10 ms |
| `rgb_led_ws281x` | 40.0 ms | 29 ms | 107 | 2 | 14 ms |
| `usb_signalling` | 40.0 ms | 34 ms | 158 | 1 | 16 ms |

*The estimate is the model's scenario time, plus the 3.9 ms start delay, plus 2 ms for two waits on the 1 ms USB timer. The 7d times of the four attempts with no reads fit 0.13 ms per USB write plus one 10 ms sleep.*

## Run card

Nothing new is plugged in. The board, the XIAO and the wires are Round 7d's. The Basys 3 must be free of other jobs.

Once, before the bench session. The owner fills the prediction, then the file is committed, pushed and recorded.

```
git worktree add ../pemu-round6b round6b
cd ../pemu-round6b
mkdir -p build/round7-lib && cp ../pemu-round7/build/round7-lib/libirmp.dylib build/round7-lib/
python3 -m unittest sw/board/test_round6b.py
git commit -am "Round 6b pre-registration (ROUND6B-PREREG.md, runner, tests) [skip ci]"
git push origin round6b
mkdir -p stranger/round6b
printf '%s\ncommitted %s, pushed to origin/round6b by %s (before any Round 6b board run)\n' \
  "$(git rev-parse HEAD)" "$(git log -1 --format=%cI)" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > stranger/round6b/PREREG
git add stranger/round6b/PREREG
git commit -m "Round 6b: record the pre-registration commit and push time [skip ci]"
git push origin round6b
```

At the bench, from the worktree, one command per wiring group. Wire JC1 to JC4 to GND at JC5 first.

```
ROUND6_TOOLS=<folder with pemu_basys3.bit and sigrok-prefix/> sw/board/round6b_start.sh --group 1
ROUND6_TOOLS=<folder> sw/board/round6b_start.sh --plain rc_encode miller
ROUND6_TOOLS=<folder> sw/board/round6b_start.sh --group 2
ROUND6_TOOLS=<folder> sw/board/round6b_start.sh --group 3
sw/board/round6b_judge.sh
```

| Group | XIAO pin (GPIO, sigrok channel) <- Basys 3 (Chronium pin) | Attempts |
|---|---|---|
| 1 | D6 (GP0, D2) <- JA1 (pin 0). D7 (GP1, D3) <- JB1 (pin 8). D8 (GP2, D4) <- JB2 (pin 9). D10 (GP3, D5) <- JB7 (pin 12) | 30 |
| 2 | D6 (GP0, D2) <- JB1 (pin 8). D7 (GP1, D3) <- JB2 (pin 9). D8 (GP2, D4) <- JB3 (pin 10). D10 (GP3, D5) <- JB4 (pin 11) | 5 |
| 3 | D6 (GP0, D2) <- JA1 (pin 0). D7 (GP1, D3) <- JA2 (pin 1) | 2 |

`round6b_start.sh` checks the bitstream hash and the Python packages. It proves the pinned `libirmp`, loads the bitstream, checks the link and the new `send()`, and finds the XIAO. The runner then asks for the group's wiring, checks it and the inputs, and runs the attempts. If it stops, the same command restarts it. `round6b_judge.sh` commits `stranger/round6b/board/`, pushes it, starts the GitHub judge and prints the table with both judges.

The bench session takes about one hour. Rounds 6 and 7d each took under 30 minutes of board time.

## Runner and tests

| File | SHA-256 |
|---|---|
| `sw/board/round6b.py` | `74c08e952854da895f7e8180de720f95e2f85f3fb28055a716f9f711412ed30d` |
| `sw/board/round6b_start.sh` | `b3aebe3fffb844328d19e95f46634554585306049d18850b2c0df5f35c9b6201` |
| `sw/board/round6b_judge.sh` | `092a22f6bc7f14dc6408cb2022d295bc541ec4013221823894dbda1f9a16594c` |
| `.github/workflows/round6b-judge.yaml` | `a96154f0f5a916e0bb3737875d4cb2ab26eaf0aa5797c65341c0eadc4eaf1a5b` |
| `sw/board/test_round6b.py` | `53e58bb7a7bc59a932a21b972f330c8b6c9e608886c332c04ad79077c006a43b` |
| `sw/pemu/fpga.py` | `01fb5bf28190ab9e2cccb6a7d893c2aa7daab464aad75a2d8bd081e03cba5965` |
| `sw/board/round7.py` | `6abd6d192267e8ddfea9014a0d2d7f9a50d69e8aca0fc7f828864c7f4c01e570` |
| `sw/board/round6.py` | `a31d1a6fd6d554186e5ada7ef00f780d12b835a8e15786be63c928bbd053affc` |

`python3 -m unittest sw/board/test_round6b.py` runs 10 tests on the model with no board. They check these.

- Batched writes put the same bytes on the wire in fewer USB transfers, and hold nothing across a wait.
- Replies over a pyftdi-shaped port are read without the serial layer's `read()`.
- The new `send()` delivers every word with no wait over 4 clocks. The old one waits over 1 ms.
- A scenario that uses the packet RAM itself keeps the old `send()`.
- `rc_encode` fails with the old `send()` and passes with the new one.
- A whole run on the fake board writes the verdict, the manifest and the `send()` log.
- The 37 attempts are byte-identical to their source commits.

No board was touched in writing this file.

## Limits

- **Designed after the results.** The change was chosen because Rounds 6, 7c and 7d failed these attempts. Round 6b cannot replace their counts.
- **The harness feeds the chip differently from the scenario's own `send()`.** See "What this round does not test".
- **Same seeds.** The messages are the ones Round 6 sent.
- **Gaps between `send()` calls remain.** Each call still costs one USB read of 1 ms or more. A protocol that cannot idle between two calls can still fail.
- **A `send()` of over 1,023 words is split.** The queue can run dry at the split. No attempt here sends that many.
- **The burst-window estimates are untested.** The 10 ms sleep is read from pyftdi's source and fitted to four times from 7d. No board run has confirmed it.
- **FPGA, not silicon. Transmit only. 37 of 68.** These are unchanged from Round 6.
- **Three attempts are judged time-scaled.** `ir_nec`, `ir_irmp-r4` and `dcf77` declare slower clocks than the board's, as in Rounds 6 to 7d.
