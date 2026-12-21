# Decoder decisions

## Both protocols

- The template asks for every error and each spec says to stop at the first violation. I used each spec's rule. Any failure discards all messages and returns one problem string. The specs give no error vocabulary or priority for overlapping failures. I report the first failed check, which can describe the observed symptom when several faults would look alike.
- The template describes integer samples. I accept Python integers in the specified wire range, including booleans as 0 and 1. I reject floats even if integral, and reject out-of-range values without masking off bits.
- I applied the inclusive local timing tests independently. The stated rate and jitter explain the bounds. Neither spec calls for a further global consistency test.
- A change that produces another fully legal signal decodes as that signal. There is no external frame count or expected payload against which to detect such a change.

## g07 · Crosshatch

- The first zero bit can have just one visible sample of leading low. The instruction to split off the entire initial zero run and apply no other leading time test takes precedence over the nominal 50-sample cell margin.
- I split at 1956 zero samples before applying either 49-sample addition. I charge the left frame's trailing margin at the gap and the next frame's leading margin when its first visible run arrives. For a legal frame that starts with zero, this run has value 1. At capture end only the left frame can contribute. A shorter zero run inside a block must match a run in the reconstructed waveform.
- If just one map is empty, there are no visits. Recomputing both maps then rejects the nonempty map. If both are empty there are still eight flags and one parity bit. A pixel forced by both conditions occupies one position and contributes nothing to transmitted parity.

## g08 · Trailheads

- The first low run may contain two halves. I consume only its first half as part of the preamble because the next half can begin a Manchester 1.
- The cut index belongs to the stretch on its left. Consecutive cuts create singleton stretches, each advancing the anchor alternation. The cut distance is checked on adjacent reconstructed readings because either anchor may be at the far end of its stretch.
- A transmitted stop of 0 ends low. Its last half can merge into the required gap and leave an odd number of halves in the frame. I reject this as an incomplete pair or missing stop, since the gap rule removes that whole low run. I also check the explicit stop value for complete pairs.

## Reproducing the checks

Run these from the workspace root for each of `g07` and `g08`, substituting the directory name for `ID`.

```sh
python3 -B kit/dec_check.py stranger/w4/ID
python3 -B stranger/w4/ID/test_sender.py
```

Each sender checks its output against the example edges and exercises timing boundaries, malformed captures and rejection of an entire capture after a bad frame. The Crosshatch test sends all 65,536 tiles. The Trailheads test sends a valid path for every five-code sequence and 2,048 seeded random messages.
