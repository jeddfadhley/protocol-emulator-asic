# Round 7d: Round 7c with the inputs grounded and checked (pre-registration)

Written and pushed **before any attempt of this round**, on branch `round7-board`, 14 Dec 2026. The commit that adds this file, and its push time, are the pre-registration; they are recorded in [round7d/PREREG](round7d/PREREG) by the next commit, which changes nothing else. Nothing below changes after that push. What happens goes in ROUND7D-BOARD-RESULTS.md.

## Why Round 7d

Round 7c ([ROUND7C-BOARD.md](ROUND7C-BOARD.md), pre-registered at `7f05142a`) ran all three groups on 14 Dec. Its results are in [round7c/board/](round7c/board/) and stay published as they are. Against the prediction (31 PASS, 6 FAIL) it had 7 surprise FAILs: ir_rc6, sae_j1850_vpw, rgb_led_ws281x, pjdl-r4 (group 1), sle44xx, xy2-100, graycode (group 2). sle44xx and graycode had passed on this board in Round 6. In each one the damage is at the start of the capture and the rest is clean.

**Cause, found after the run: a wiring mistake.** [ROUND7-BOARD.md](ROUND7-BOARD.md) says "JC1 to JC4 wired to GND at JC5" (Inputs, and in the groups section, "JC1 to JC4 stay wired to GND at JC5 throughout"). On 14 Dec the wiring steps given at the bench left this out, so JC1 to JC4 were open. On the Basys 3 build, JC4 is `ui_in[7]`, the reset strap, and it has a pull-up (`fpga/basys3/pemu_basys3.v:20`, `basys3.xdc:55-62`). Open, it reads 1, and a reset with the strap at 1 sets the output pins 8 to 14 high (`sw/pemu/model.py:1019`, `docs/isa.md:79`). So every Round 7c attempt started with those outputs high instead of low:

- every group 1 and group 2 capture's first sample shows them high (group 2 starts at `0x0f00`); Round 6's captures of the same programs start low;
- rgb_led_ws281x: the line idles high, so the first bit's rising edge is missing and every colour decodes shifted by one bit (`#032d55` read as `#065aab`), until the gap before the third colour;
- graycode: its 4 lines start at `1111`, so the first value decodes wrong (6 instead of 0) and the rest is right;
- group 3 (i2c, wiegand) uses pins 0 and 1, which the strap does not set: both passed.

The 7c harness change (posted-write replies at 2048 bytes) is not the cause: host writes per attempt are the same as Round 6's (for example sle44xx 59, graycode 114, rgb_led_ws281x 107).

Under the record rules, a FAIL whose cause is found and fixed may be rerun, labelled, with both kept. Round 7d is that rerun for groups 1 and 2.

## What changes from Round 7c

1. **Wiring:** JC1, JC2, JC3 and JC4 are wired to GND at JC5 for every group, as Round 7 said.
2. **A new check in the runner** (`sw/board/round7.py`, `inputs_grounded`). Before each group's attempts, after its XIAO wiring check, the runner resets the chip and reads the pins. It stops that group unless the four JC inputs (Chronium pins 9, 10, 11 and 15) read 0 and pins 8 to 14 are low after reset. A group stopped there is a harness fault (wiring), as a failed wiring check already is.
3. **New folders:** `stranger/round7d/PREREG`, output in `stranger/round7d/board/`. `round7.py`, `round7_judge.sh` and `round7-judge.yaml` point there, and the log line and manifest kind say `round7d`.
4. **A new test**, `test_inputs_check_refuses_an_open_strap`.

## What stays the same

Everything else is Round 7c's, and through it Round 7b's and Round 7's: the attempts, programs, seeds, capture plan, bitstream, analyser, judges, the 1 ms latency timer, the gate, the rules and the wiring groups.

**Scope: groups 1 and 2 only** (35 attempts). Group 3 (i2c, wiegand) is not rerun: the strap does not touch its pins and both passed in Round 7c.

**Prediction, for these 35 attempts:** Round 7's prediction restricted to groups 1 and 2, **29 PASS, 6 FAIL, 0 harness faults, range 24 to 29 PASS**. sae_j1850_vpw and pjdl-r4 also failed on this board in Round 6 (`sae_j1850_vpw` 10/42, `pjdl-r4` 0 in order), so they may fail for other reasons. That is stated here, before the run, and the prediction is not changed for it.

Limits, added: Round 7d was written after Round 7c's results were seen, and its cause was found by reading those results. Round 7c's 7 surprise FAILs stay in the record; Round 7d does not replace them.

## Runner and tests

| file | SHA-256 |
|---|---|
| `sw/board/round7.py` | `6abd6d192267e8ddfea9014a0d2d7f9a50d69e8aca0fc7f828864c7f4c01e570` |
| `sw/board/round7_start.sh` | `8ba29b653b772feaceb73fc9d16566f1ee7a5b0f47dbf4a57f3f27dc04a82d8f` |
| `sw/board/round7_judge.sh` | `2ededd7d633c699f0d164beae198c8bffe9af0c01711dc0a66ca77bce87ef6f4` |
| `.github/workflows/round7-judge.yaml` | `c5cd48b5711ffec12ab4e59ece0bf3cc8ec4698a623516112dcdd8bbb662351a` |
| `sw/board/test_round7.py` | `f6e1b0da7fb16b292b7da99719efdce9f0af9351b11e45da5f6f0fe09881ea90` |
| `sw/pemu/fpga.py` | `4b4f483fa4186d71ddd00edf396a3ab26abb1db482bb77555b259d5afac4698b` |

**Tested without the board** on 14 Dec, before this commit: `python3 -m unittest sw/board/test_round7.py` ran 20 tests, all passed (Round 7c's 19 and the new one), in 660 s.

## Commands

From the repo root on branch `round7-board`:

```
ROUND6_TOOLS=<folder with pemu_basys3.bit and sigrok-prefix/> sw/board/round7_start.sh --group 1
ROUND6_TOOLS=<folder> sw/board/round7_start.sh --group 2
sw/board/round7_judge.sh
```
