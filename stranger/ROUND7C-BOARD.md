# Round 7c: Round 7b with one harness fix (pre-registration)

Written and pushed **before any attempt of this round**, on branch `round7-board`, 14 Dec 2026. The commit that adds this file, and its push time, are the pre-registration; they are recorded in [round7c/PREREG](round7c/PREREG) by the next commit, which changes nothing else. Nothing below changes after that push. What happens goes in ROUND7C-BOARD-RESULTS.md.

## Why Round 7c

Round 7b ([ROUND7B-BOARD.md](ROUND7B-BOARD.md), pre-registered at `b1a070fb`) **ran no attempt**. Every start stopped at the runner's opening link measurement, before the wiring check and before any try:

- 11 Dec, 19:21: the log has the start line only. 19:22: the measurement passed (2000 posted writes, read round trip 1.0 ms); the runner then waited at the wiring prompt and was stopped there. 19:25: the log has the start line only; no console output was kept.
- 14 Dec, 09:32 and 09:33: the measurement stopped with `pemu.fpga.LinkError: timeout: expected 4098 bytes from the FPGA, got 4097` (console output kept).

The logs and console output are in [round7b/board-stops/](round7b/board-stops/), unchanged.

The cause is in the harness, not the chip. `pemu.fpga.SerialLink` posts register writes without waiting for their replies and collects the replies once more than **4096** are pending. Over the macOS serial driver (Rounds 1 to 6) the driver reads the USB device all the time, so that was safe. Over pyftdi (Round 7's one change) nothing reads the Basys 3's FT2232HQ until the runner asks, and its host-bound buffer holds about 4 KB: at 4098 pending bytes one was lost. Measured off the record on 14 Dec on the same board, cable and bitstream, with writes in batches between collections: 500 and 1000 writes (1500 and 3000 bytes) never lost a byte; 1500 and 2000 writes (4500 and 6000 bytes) lost one each time. Whether it overflows depends on how fast the bytes leave the FPGA, which would explain why the 11 Dec measurement passed.

Round 7c asks Round 7b's question: do the same attempts decode when the link's read latency is 1 ms?

## What changes from Round 7b

Harness changes only. None of them changes an attempt, a seed, a capture, a decode, a verdict rule, the gate or the prediction.

1. **`sw/pemu/fpga.py`: the replies of posted writes are collected at 2048 pending bytes instead of 4096** (one comparison, one comment). Half the FT2232HQ buffer, so no byte can be lost while the runner is not reading.
2. **New folders.** The PREREG goes in `stranger/round7c/PREREG`; the output goes to `stranger/round7c/board/`. `round7.py`, `round7_judge.sh` and `round7-judge.yaml` point there, and the runner's log line and manifest kind say `round7c`.
3. **A new test**, `test_posted_writes_never_overflow_the_ftdi_buffer`: 2000 posted writes over a fake FT2232HQ that loses bytes past 4096 unread. It passes with change 1 and fails on Round 7b's `fpga.py`.

## What stays the same

Everything else is Round 7b's, as written in [ROUND7B-BOARD.md](ROUND7B-BOARD.md), and through it Round 7's ([ROUND7-BOARD.md](ROUND7-BOARD.md)): the 37 attempts, programs, seeds, capture plan, bitstream, analyser, judges, the 1 ms latency timer pinned and checked before every try, the gate, the rules, the wiring groups, and **the prediction: 31 PASS, 6 FAIL, 0 harness faults, range 26 to 31 PASS**. The runner refuses to start if any frozen file differs from Round 7c's pre-registration commit (the same list as Round 7b).

Limits, added: Round 7c was set up after Round 7b's link fault was found. Round 7b had produced no attempt at that point. The 14 Dec lab session (other rows) ran on the same board while Round 7c was being written.

## Runner and tests

| file | SHA-256 |
|---|---|
| `sw/board/round7.py` | `0afa7c01e7594ef2cb16c98d64de7d63105caa7d1431f473cc9eb9bde173d560` |
| `sw/board/round7_start.sh` | `af4b1d4164abbb1c15c64f698f6e4adae4baa9293c96cdfeea514fef77e62aa6` |
| `sw/board/round7_judge.sh` | `0493eebc6efb44b3e6e1d5faf70b3e62d2986f3c791be12201a265470a496153` |
| `.github/workflows/round7-judge.yaml` | `956c76f19508439c937e3ccdae1b0d364a3c5b0d3dcb6a221a55d60662bce085` |
| `sw/board/test_round7.py` | `3c9ddba9022dac528756097ca3fa273bda514b4fc2c2595adb7ad2dd16c8a6e5` |
| `sw/pemu/fpga.py` | `4b4f483fa4186d71ddd00edf396a3ab26abb1db482bb77555b259d5afac4698b` |

**Tested without the board** on 14 Dec, before this commit: `python3 -m unittest sw/board/test_round7.py` ran 19 tests, all passed (Round 7b's 18 and the new one). With Round 7b's `fpga.py` the new test fails.

## Commands

As Round 7b's, from the repo root on branch `round7-board`, one per group:

```
ROUND6_TOOLS=<folder with pemu_basys3.bit and sigrok-prefix/> sw/board/round7_start.sh --group 1
ROUND6_TOOLS=<folder> sw/board/round7_start.sh --group 2
ROUND6_TOOLS=<folder> sw/board/round7_start.sh --group 3
sw/board/round7_judge.sh
```

The output goes to `stranger/round7c/board/`.
