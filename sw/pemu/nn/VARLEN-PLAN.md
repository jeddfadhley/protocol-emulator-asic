# Raising on-chip coverage: variable-length windows (Fable design memo, 2026-12-05)

Decision: adopt (a) partial windows + (d) variable-length training + (e) timeout close. Reject a 256-run window (needs a second RAM macro, +.05 only) and streaming features (not bit-exact in one pass, ~10x tighter edge spacing, at most +.06).

Evidence (VAL, current weights128.json, no retrain): the 29 unreachable VAL wires are short captures (8 at 112-127 runs, 6 at 64-75, 10 at 32-63, 5 at 20-31). Minimum 32 runs reaches 96/101 wires; 22 of the 24 newly reachable answer correctly. Negatives are the risk: 18/31 negative wires lacked a full window.

| Variant (no retrain) | AwA / coverage / negatives |
|---|---|
| 128 only, t=12 (today) | .960 / .495 / .87 |
| N>=96, t=8 | .954 / .644 / .81 |
| N>=32, t=12 | .972 / .713 / .68 |
| N>=32, t=12, short t=24 | .970 / .663 / .81 |
| up to 256 runs | 1.00 / .545 / .84 |
| up to 1,022 runs | 1.00 / .564 / .84 |

Stage 3.4 spec change: close a window at 128 runs, or at a 65,536-tick timeout if >=32 runs are stored (else keep capturing; abandon after 16 timeouts). Features = features.extract(ext,unit) for N in 32..128 via k=msb(N), R=(8192+m/2)//m with m=N>>(k-4) (serial divide), MULA R / MUL count / RES with S=k+1-s + CLAMP8; f[31]=N>>2. PARAMS threshold becomes two bytes (t, t_short); layout version 2. RAM map and vote unchanged.

Retrain plan (VAL only; FRESH stays locked under R3_FINAL): generalise onchip.extract/window_of to N 32..128; gap-cut windows in sigrok_dumps.recordings; generated windows with N uniform in 32..128; real partial tails and single IRDB-TRAIN frames; oversample short negatives. Declared variants before results: f[31] length vs constant; minimum 32 vs 48; one mining round on the best. Select with round 3's rule on chip-VAL over t x t_short. Expect coverage ~.68-.74 at AwA >=.96; .70 not guaranteed (VAL ceiling ~.72-.75).
