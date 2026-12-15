# Human stranger round: harness

One person who has never seen Chronium writes one protocol from the manual
alone. The protocol is drawn from [human-shortlist.txt](../human-shortlist.txt).
The person gets the drawn protocol's Round 5 task sheet. The hand-in is
judged by that protocol's sealed Round 5 hidden test, with Round 5's tools.

This folder is the harness only. The rules, the prediction and the
schedule are in the round's pre-registration. That file is added to this
branch, and pushed, before the draw.

| file | what it does |
|---|---|
| [setup_kit.sh](setup_kit.sh) | builds the setup kit and the session kit from commit `dfb53c22`, the commit of every Round 5 programmer sandbox; checks the file list, runs the setup check and the runner, zips, writes a record |
| [VOLUNTEER-README.md](VOLUNTEER-README.md) | the volunteer's guide; copied into each kit as `README.md` |
| [kitfiles/](kitfiles/) | `blink.pasm` and `selfcheck.py`: the setup check, which toggles one pin |
| [human.py](human.py) | drand round for a time; the draw and seed beacons; copying the hand-in in with the Round 5 shim; the reviewer's sandbox |
| [prompt-reviewer.txt](prompt-reviewer.txt) | the host-help review of the one hand-in, before the seed |
| [run_session.sh](run_session.sh) | one isolated Claude Code session, as `run_round5.sh` runs one |

`judge.py` seeds `stranger/<decoder>-human/` with `beacon-human.txt`. Before
that file exists it uses "dry-run". A rehearsal folder,
`stranger/<decoder>-human-rehearsal/`, is seeded with "rehearsal" and is
never committed. Judge 4 runs with
`gh workflow run stranger-rtl.yaml --ref stranger-human -f set=round5 -f list=stranger/results-human/rtl-list.txt`.
Tests: `sw/tests/test_human_round.py`.

```sh
python3 stranger/human/human.py round 2027-01-09T11:30Z         # -> the draw round
python3 stranger/human/human.py beacon draw <round>             # -> stranger/beacon-human-draw.txt
python3 stranger/draw.py --round <round> --pool stranger/human-shortlist.txt --count 1 \
    $(cat stranger/beacon-human-draw.txt) > stranger/draw-human.txt
stranger/human/setup_kit.sh <drawn> --repo .                    # the session kit
python3 stranger/human/human.py back <drawn> <the zip they sent>
python3 stranger/human/human.py make reviewer <drawn> ~/stranger-human-review
stranger/human/run_session.sh ~/stranger-human-review ~/stranger-human-review-logs claude-opus-5-5
python3 stranger/human/human.py back reviewer <drawn> ~/stranger-human-review
python3 stranger/human/human.py beacon seed <round>             # -> stranger/beacon-human.txt
python3 stranger/judge.py <drawn>-human                         # judges 1 and 3
```
