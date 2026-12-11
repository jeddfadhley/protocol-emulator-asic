# Round 7b: the Round 6 attempts on a 1 ms host link (pre-registration)

Written and pushed **before any board run of this round**, on branch `round7-board`. The commit that adds this file, and its push time, are the pre-registration. They are recorded in [round7b/PREREG](round7b/PREREG) by the next commit, which changes nothing else. Nothing below changes after that push. What happens goes in ROUND7B-BOARD-RESULTS.md.

## Why Round 7b

Round 7 ([ROUND7-BOARD.md](ROUND7-BOARD.md), pre-registered at `a8853688`) declared one change: a 1 ms host link through pyftdi. That link was not 1 ms once the runner had set it up.

pyftdi's serial port turns on its own "dynamic latency" every time it reconfigures the port, and it reconfigures on every change of the port's timeout. That setting puts the FTDI latency timer at 12 ms, and the timer can double up to 200 ms after 50 empty reads. The runner's `Board()` calls `SerialLink.clock_hz()`, which changes the timeout twice. Round 7 read the timer back as 1 ms just before that call, so its record would have said 1 ms.

Round 7's own gate caught it. On 11 Dec the pre-registered `round7.py check-link` measured a read round trip of **12.005 ms**, above the 2 ms gate, so the round would have stopped before any attempt. **No attempt of Round 7 was run.** Round 7 is superseded, not deleted. Its commits `a8853688` and `e1596924` are unchanged, and [round7/SUPERSEDED.md](round7/SUPERSEDED.md) says so.

Round 7b asks Round 7's question: do the same attempts decode when the link's read latency is 1 ms?

## What changes from Round 7

These are harness changes only. None of them changes an attempt, a seed, a capture, a decode, a verdict rule or the prediction.

1. **The latency timer is pinned at 1 ms.** `round7.pin_latency()` turns pyftdi's dynamic latency off and sets the timer to 1 ms. It does this on open and again after every reconfigure of the port, including the timeout changes in `clock_hz()`. After setup, `Board()` reads the timer back as `latency_timer_after_setup_ms` and refuses to go on if it is not 1.
2. **The link is checked before every try.** Before each try, the runner reads the timer back and times 20 `identify()` round trips. If the timer is not 1 ms or the median is above 2 ms, the runner stops before that try. That stop is not a try and uses no try number. Both values go in `run.log`.
3. **New folders.** The PREREG goes in `stranger/round7b/PREREG`, and the output goes to `stranger/round7b/board/`. `round7_judge.sh` and `round7-judge.yaml` point at that folder.

On 11 Dec, with change 1, `round7.py check-link` measured a read round trip of 1.0 ms, an `identify()` median of 1.001 ms and a timer of 1 ms after setup.

A correction to Round 7's "The link" section: the overnight soak's `identify()` figures (median ~1.00 ms) came from a command that never called `clock_hz()`. The soak's other commands ran at 12 ms. Round 7b's link evidence is the 11 Dec measurement above, and the measurement the runner makes at the start of the run and before each try.

## What stays the same

Everything else is Round 7's, as written in [ROUND7-BOARD.md](ROUND7-BOARD.md):

- **The one change** against Round 6: pyftdi 0.57.2, pyusb 1.3.1, `ftdi://0x0403:0x6010/2`, latency timer 1 ms, 1,000,000 Bd.
- **"What stays the same"**: the 37 attempts (`stranger/round7/attempts.txt`), the programs, the seeds, the capture plan (`stranger/round7/plan.json`), the bitstream, the analyser, the capture tool, the judges, `judge.py` and `round6.py`. The hashes are as listed there.
- **Harness fixes** 1 to 4.
- **The gate** at the start: stop before any attempt if the read round trip is above 2 ms. A stop at the gate is not a run.
- **The rules**, which are Round 6's, and Round 7's two clarifications.
- **The headline**, with "Round 7b" in place of "Round 7". The wiring groups.
- **The prediction:** 31 PASS, 6 FAIL, 0 harness faults. Range 26 to 31 PASS. The per-attempt table and reasons are unchanged.
- **The limits.** Also: Round 7b was set up after Round 7's link fault was found. Round 7 had produced no results at that point.

The runner refuses to start if any of Round 7's frozen files differ from Round 7b's pre-registration commit. They are `round7.py`, `round7_start.sh`, `round7_judge.sh`, `round6.py`, `round7-judge.yaml`, `plan.json`, `attempts.txt`, `judge.py`, `sigrok.py`, `sigrok_cli.py`, `witness.py`, `fpga.py` and `pemu_board.py`. It also refuses if the two copied files differ from Round 6's.

## Runner and tests

| file | SHA-256 |
|---|---|
| `sw/board/round7.py` | `40f81692289bee0d09767747a6821c2e88f0ab0dfbdc43e7bc670809b56fee29` |
| `sw/board/round7_start.sh` | `6bccc3d1d363c7906018458c8f1cfa0ad2ea46006ad8b27067c3373f8f7b6325` |
| `sw/board/round7_judge.sh` | `43c9bbb27da2a57b5610a00f65d2a8de9bbae70be65608906cbf01fc129a7560` |
| `.github/workflows/round7-judge.yaml` | `da98daee817de6ae7511b14ac9d6396bd0b009f62fcd8adc23f063afc216c975` |
| `sw/board/test_round7.py` | `4cbcbfdbc42270fc79ca13142c085c9f608c14c92a44c3cdf153ca115ea97d01` |

**Tested without the board** on 11 Dec, before this commit: `python3 -m unittest sw/board/test_round7.py` ran 18 tests, all passed. These are Round 7's 16 tests plus two new ones:

- The latency timer stays at 1 ms after a timeout change, as `clock_hz()` makes. This test fails on Round 7's runner (12 != 1).
- A link outside the gate stops the runner before a try, and no try is used.

The board was used only for `check-link`, which measures the link. No attempt was run on the board.

## Commands

These are Round 7's commands, from the repo root on branch `round7-board`, one per group:

```
ROUND6_TOOLS=<folder with pemu_basys3.bit and sigrok-prefix/> sw/board/round7_start.sh --group 1
ROUND6_TOOLS=<folder> sw/board/round7_start.sh --group 2
ROUND6_TOOLS=<folder> sw/board/round7_start.sh --group 3
sw/board/round7_judge.sh
```

The output goes to `stranger/round7b/board/`.
