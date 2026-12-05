# On-chip recogniser, round 4: declarations (written 2026-12-05, committed before any round-4 training or evaluation)

Starting point: vl48_len (VARLEN.md), 83-16-7, N_MIN 48, t 16 / t_short 8: old VAL
AwA .985 / coverage .653 / negatives .81, sim (128 runs) .926. Gates: AwA >= .95,
coverage >= .70, negatives >= .80, sim >= .95, weights <= 1,536 B. Old VAL has been
looked at in every round since round 2, so it no longer chooses anything: round 4
chooses on a new set, **VAL4**. FRESH-TEST / FRESH-IR stay locked (`R3_FINAL` is never
set); the new **FRESH4** is sealed the same way (`R4_FINAL`, not set in this round).
Code: `round4.py` (catalogue, split, data, candidates, evaluation), `data.py` (aug 4),
`ci_search.py` (the GitHub runs), `model.py` (pruned inputs).

## Data
Sources (each file's source is in `round4.SOURCES4`; FRESH4 files in `round4_fresh4_files.txt`):

| source | commit | licence | use |
|---|---|---|---|
| sigrokproject/sigrok-dumps | `0ad1347` (2024-10-07; still upstream HEAD) | public domain (README) | every capture not used before, see below |
| danshev/VEVOR-TV-Lift-in-Apple-Home `captures/` | `5983a62` (2026-12-01) | MIT | 18 captures; D1 (handset TX) and D3 (box TX) are 9600 8N1 UART (`notes/CAPTURE_PLAN.md`): NRZ |
| flipperdevices/irdb (official) | `f7b1536` (unchanged) | MIT | IRDB-TRAIN brands: **every** raw entry per file (rounds 1-3 took the first 3) |
| generated (data.py) | - | - | aug 3 as before, plus the new **aug 4** (below) |

Searched and not used: UberGuidoZ/Flipper-IRDB (it is FRESH-IR: never read);
GitHub repositories with logic-analyser captures and a permissive licence
(searched by topic and keywords): luigidifraia/logic-analyzer-captures (MIT; Saleae
`.logicdata` of the Commodore serial bus: no reader here, and a three-wire bus with no
family), Benis29/enervent-ecc05 (MIT; CSV exports of decoded bytes, not edges);
perigoso/sigrok-rvswd, reflex-hs/baudhound, mtharrison/edgewise, DavidLiu0536/onfi-decoder,
enjoy-digital/slogic16u3 (no captures). No newer upstream commit of sigrok-dumps or the
official IRDB exists.

**Split.** Files keep the assignment they had: old VAL files stay old VAL (reported for
continuity only), round-3 OLD-TEST files stay OLD-TEST (not used), old TRAIN-REAL
directories give **all** their files to TRAIN, FRESH-TEST files and every file in a
FRESH-TEST directory stay locked. Files never used before, in directories that are new
or were OLD-TEST: crc32(source + ":" + path + "|r4") % 20 -> 0-13 TRAIN (70%),
14-16 VAL4 (15%), 17-19 FRESH4 (15%). Unseen files in old VAL directories are not used
(RESERVE: they would leak into old VAL). VAL4 and FRESH4 keep at most 6 files per
directory (evenly spaced, as rounds 1-3 took 4); TRAIN keeps all.

The hash is per file, as asked, not per directory. A per-directory split was tried
first (counts only, no recordings): the new files sit in 32 directories, so VAL4 would
have been 4 directories, 31 wires and no negatives - unusable for selection. Per file,
most VAL4 files have a sibling in TRAIN (same device, other traffic), so VAL4 flatters
retrained models against weights128 (which never saw those directories); old VAL, whose
unseen siblings are held back, is the directory-clean comparison and is reported beside.

New sigrok-dumps labels (directories no round could label; channels from each
directory's README probe table): I2C buses gigabyte_6vle-vxl (probes 1/4), melexis
mlx90614 (6/8), ltc2607 (0/1); SPI adxl345, ad7920, ltc2422, dac/ad5626 (clock 0, data 1);
sht7x (SCK/DATA), sle4442 (CLK/I-O), avr_pdi (PDI_CLK on RESET / DATA), st25r39xx SPI
(0_CLK / 2_MOSI): BUS; usb/cdc cp2102 TX and usb/hid/serial TX/RX: NRZ. Three captures
carry a wrong samplerate in their metadata; the README's rate is used (ad7920, ad5626
5 MHz; ltc2607 500 kHz). Left out: too fast for record.pasm (ac97, lpc, flexray, arm
trace, aud, quad SPI/SQI, USB full speed), no family (miller, fsk, nfc 15693, rfid
coil), no samplerate or analog only.

Counts (labelled wires, from metadata; a pair = one BUS wire + its clock):

| split | sigrok-dumps | VEVOR | IRDB |
|---|---|---|---|
| TRAIN (old TRAIN-REAL dirs + 70% of the new files) | 325 files: BUS 150, NRZ 273, PERIODIC 33, PULSE 12, ONEWIRE 5, MANCH 1, UNKNOWN 195 | 13 files: NRZ 26 | TRAIN brands, every raw entry |
| VAL4 | 31 files (12 directories): BUS 15, NRZ 28, PERIODIC 3, UNKNOWN 10 | 4 files: NRZ 8 | - (IRDB-VAL reported as before) |
| FRESH4 (sealed) | 39 files: BUS 26, NRZ 24, PERIODIC 6, PWMBIT 1, UNKNOWN 8 | 1 file: NRZ 2 | - |
| not used | old VAL 92, OLD-TEST 119, RESERVE 77 files | | |

Rounds 1-3 trained on TRAIN-REAL = 1,722 chip windows at N_MIN 48 (226 sigrok + 1,496
IRDB). Round 4 takes up to K_TRAIN = 20 windows per TRAIN wire (was 5). VAL4's
negatives all come from one directory (caliper) - stated, not fixed. VAL4 has no PULSE,
PWMBIT, ONEWIRE or MANCH wire: it chooses on NRZ, BUS/clock and negatives.

**Simulation, aug 4** (data.py AUG4; aug 3 output is unchanged, checked): aug 3 plus
documented bit rates (p .5: each protocol's shortest pulse drawn from its documented
range, on the 50 MHz clock / auto CLKDIV, at least 7 ticks), duty distortion (p .4,
+-25%), heavy jitter (p .3, gaussian sigma <= 10% plus 2% outliers to 30%), idle gaps
inside the traffic (p .3), clock drift (p .3, +-5%), more glitches (p .3, 1-8). Training
sets: g3 = round 3's (aug 3, R3_SEED, 500 x 65 per source, N uniform in 48..128, short
NEG3 negatives; the vl48_len set), g4 = the same with aug 4 and R4_SEED = 72,000,000,
g4b = aug 4 with R4_SEED + 500,000.

## Candidates (declared; nothing else is chosen from)
All: 83 inputs = base+pair+unit unless stated, N_MIN 48, f[31] = N >> 2, QAT, lr 3e-3,
class weights 1, epochs 40 + 30, batch 512, seed 1. Real windows repeated x real_repeat
(negative windows < 128 runs x 2 more, as VARLEN).

| name | what | data |
|---|---|---|
| `r4_len` | vl48_len retrained on the bigger data | g3 + g4 + TRAIN4-REAL x 20 |
| `r4_sim` | the same, sim-heavy mix | g3 + g4 + g4b + TRAIN4-REAL x 4 |
| `w128_min32` | weights128.json (no retrain) on N_MIN 32 windows | - |
| `w128_min48` | weights128.json (no retrain) on N_MIN 48 windows | - |
| `r4_cap` | capacity variant 64-20-7 (1,530 B): the 64 inputs with the largest sum of abs first-layer weights in the pre-round-4 vl48_len (fixed now, from weights_varlen.json) | as r4_len |

No mining, no seed or hyperparameter search. vl48_len itself is evaluated as the
incumbent (not a candidate). r4_cap needs a new RAM layout (64 inputs, 20 hidden) if it
won; the firmware artefacts would then not be regenerated in this round (stated in the
result).

## Selection (round 3's rule, on VAL4 only)
Chip-faithful windows (onchip.capture, CLKDIV auto, gap-cut, K = 5 windows per wire,
voted). Per candidate: over t x t_short in T_GRID3 x T_GRID3, the largest VAL4 coverage
with VAL4 AwA >= .95 and VAL4 negatives rejected >= .80; else the best AwA + negatives;
ties -> smaller t, then smaller t_short. Winner: the candidate (<= 1,536 B) with the
largest VAL4 coverage meeting AwA and negatives, else the best AwA + negatives. Reported
beside it, not used: old VAL at the same t / t_short, single window, IRDB-VAL, simulation
on 128-run and on 48..128-run windows. Old VAL is not used for any choice.

**Artefacts** (recogniser.hex/.bin/.json, vectors, weights_varlen.json) are regenerated
only if the winner beats vl48_len on VAL4: VAL4 AwA >= .95, negatives >= .80 and a larger
VAL4 coverage than vl48_len's at its own VAL4-chosen thresholds (when vl48_len meets
AwA and negatives there).

## Compute
Training on GitHub's runners (`nn-search.yaml`, CI.md): one config per candidate,
`{"r4": NAME, "name": NAME}`; `ci_search prepare` builds TRAIN4-REAL (TRAIN captures
only). Evaluation and selection locally (<= 4 processes): `python3 -m pemu.nn.round4 eval`.

## Results (2026-12-05; declarations committed in 64bea41 before any of these)

Training on GitHub (nn-search run 47564388404, 3 shards: r4_len 538 s, r4_cap 848 s,
r4_sim 1,288 s). TRAIN4-REAL (identical in CI and locally): 18,247 chip windows =
sigrok-dumps 2,637 (NRZ 962, PERIODIC 1,221, UNKNOWN 262, PULSE 155, MANCH 20, ONEWIRE 17),
VEVOR NRZ 29, IRDB-TRAIN frames 15,581 (PULSE 14,743, MANCH 838); rounds 1-3 had 1,722
(226 sigrok + 1,496 IRDB). Generated: 2.33M windows (g3 + g4), 3.50M for r4_sim.
VAL4 at N_MIN 48: 49 scored wires + 10 negative wires, 176 windows (55 of 128 runs, 30
shorter, 91 abandoned: bursty traffic with < 48 runs between gaps); at N_MIN 32: 26
abandoned.

Thresholds chosen on VAL4 per row; old VAL at the same t / t_short (continuity only).

| model | shape, B | N_MIN | t / t_short | **VAL4 AwA / cov / neg** | VAL4 1 window | old VAL AwA / cov / neg | IRDB-VAL AwA / cov | sim 128 | sim 48..128 |
|---|---|---|---|---|---|---|---|---|---|
| vl48_len (incumbent) | 83-16-7, 1534 | 48 | 8 / 4 | 1.00 / .551 / 1.00 | .918 / .562 / 1.00 | .959 / .723 / .65 | .992 / .732 | .926 | .912 |
| w128_min32 | 83-16-7, 1534 | 32 | 8 / 24 | 1.00 / .306 / .80 | 1.00 / .328 / .82 | .958 / .713 / .87 | .993 / .738 | .917 | .898 |
| w128_min48 | 83-16-7, 1534 | 48 | 8 / 4 | .950 / .408 / 1.00 | .944 / .415 / 1.00 | .961 / .762 / .65 | .982 / .733 | .917 | .906 |
| r4_len | 83-16-7, 1534 | 48 | 0 / 4 | .966 / .592 / 1.00 | .922 / .592 / 1.00 | .900 / .891 / .52 | .993 / .728 | .907 | .893 |
| r4_sim | 83-16-7, 1534 | 48 | 0 / 8 | .962 / .531 / 1.00 | .870 / .592 / 1.00 | .898 / .871 / .55 | .985 / .714 | .920 | .906 |
| **r4_cap (winner)** | **64-20-7, 1530** | 48 | **0 / 0** | **.971 / .694 / 1.00** | .906 / .654 / 1.00 | .945 / .901 / .48 | .992 / .738 | .916 | .911 |

Winner by the declared rule: **r4_cap** (t 0, t_short 0); per family (n, answered,
correct): BUS (11, 10, 10), NRZ (24, 12, 11), PERIODIC (14, 12, 12). It beats vl48_len on
VAL4 (coverage .694 vs .551, both AwA >= .95 and negatives >= .80).

Against the gates (on VAL4, not a gate set): AwA .971 pass; coverage .694 < .70 **fail**
(by .006, i.e. less than one wire of 49); negatives 1.00 pass; sim (128 runs) .916 < .95
**fail**; 1,530 B pass.

Stated plainly:
- VAL4 is small (59 wires) and narrow: its 10 negative wires all come from one capture
  directory (caliper), and it has no PULSE / PWMBIT / ONEWIRE / MANCH wire. Its
  negatives score says little.
- On old VAL (directory-clean, 31 negative wires) every retrained candidate rejects far
  fewer negatives (.48-.55) at its VAL4 thresholds; r4_cap's old-VAL coverage is high
  (.901) but AwA .945 and negatives .48 would fail there. The winner runs with no margin
  threshold at all (t = t_short = 0), which VAL4's easy negatives allow. This looks like
  VAL4 being too easy on negatives, not a better recogniser - and the per-file split
  (siblings of most VAL4 files are in TRAIN) favours the retrained models.
- More real data raised coverage on both sets but did not move simulation (.907-.920),
  and no candidate clears the gates.

**Artefacts: not changed.** The winner is 64-20-7, which needs a new RAM layout
(64-feature index map, 20 hidden neurons), so, as declared, the firmware artefacts
(recogniser.hex/.bin/.json, vectors, weights_varlen.json) are not regenerated in this
round; vl48_len stays on the chip. The winner's weights: `weights_r4_cap.json` (inputs
in its `cols`). Full table: build/nn/round4/round4.json; rerun:
`python3 -m pemu.nn.round4 eval DUMPS IRDB VEVOR --weights DIR`. FRESH4 stays sealed.
