# Decoder decisions

## Both protocols

- The template asks for every named error, while both Errors sections say to reject the entire capture on the first violation. I implemented checks for all rules and return one diagnostic string for the first failed check, with no messages, even if earlier frames passed. Neither spec assigns diagnostic codes or specifies priority when several rules fail.
- I used the kit's integer sample convention. Python integer values in range are accepted, including boolean levels. I reject floats and other non-integer samples even if they compare equal to a wire value, since samples represent bit fields.
- I used the exact receiver tests for timing. The rate and edge jitter describe a sender, and both specs expressly allow intervals to vary independently. I imposed no additional rate, total duration or drift check.

## g09 · Even Halves

- When the first bit is zero the start of the first cell has no observable edge. I allow even one idle sample before the first CLK rise. The spec says to ignore leading idle length and only constrains separations between observed edges.
- I match the merged edge list as it arrives. With CLK low, a single optional DATA change determines the level that must be present on the rise and through the fall. This accounts for every change without inferring unobserved edges. The last bit fixes whether a DATA return is required. I retain the last edge time across frames because the gap is also a measured interval.
- I found no further ambiguities. In particular the final sample count includes the sample at the last edge, as specified by `N-t`.

## g10 · Patch Panel

- A cut before the first fall is indistinguishable from idle. I accept it as empty because the entirely high exception applies. After a fall, I require a complete frame including its final high.
- The last high can look like a longer run than the number of slots left. I use exactly the remaining slot count and apply only its minimum duration, since extra trailing high is unlimited. I never split off idle from an internal run.
- I found no further ambiguities. The first occurrence of each label fixes its output position, so closing a cable out of order does not move it.

## Reproducing the sender tests

Run from the workspace root with Python 3. The quick versions omit `--all`.

```sh
python3 -B stranger/w5/g09/test_g09.py --all
python3 -B stranger/w5/g10/test_g10.py --all
```

Both senders check the published example bits and edge times, timing boundaries, multiple frames and damaged captures. The full g09 run sends every 16-bit word. The full g10 run compares all eight-socket label sequences against the 105 pairings with a fixed vector of setting halves. Separate g10 cases vary the settings.
