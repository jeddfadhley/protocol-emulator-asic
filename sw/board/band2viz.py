"""Smooth Grooves' band plan -> docs/midi/band-smooth-grooves.js, the data
for the listen page's piano roll and pin scope (docs/midi/band-viz.js).

    python3 sw/board/band2viz.py [--check]

The notes are the band's own parts (sw/pemu/band.py build_parts), the ones
the edges are made from, so the picture shows what the pins play: each
note's pin, its start and its end (less the release gap). The drum hits are
the ones the drum engine plays, and the ones it drops. --check fails if the
file is out of date (sw/tests/test_band.py runs it)."""

import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

from pemu import band  # noqa: E402
import midi2pemu  # noqa: E402

SONG = os.path.join(HERE, "songs", "smooth-grooves-band")
OUT = os.path.join(HERE, "..", "..", "docs", "midi", "band-smooth-grooves.js")


def plan():
    f = lambda n: os.path.join(SONG, n)
    return midi2pemu.band_plan_parts(bass=f("bass.mid"), chords=f("chords.mid"), drums=f("drums.mid"),
                                     melody=f("trumpet.mid"), counter=f("sax.mid"))[0]


def drum_frames(kind):
    """One hit's frames (band.drum_frames), compactly: runs of [tone, v,
    frames] (tone 2 high, 1 mid, 0 low) and the noise bits as hex."""
    segs, bits = [], 0
    fr = band.drum_frames(kind)
    for i, (tone, v, bit) in enumerate(fr):
        code = {"H": 2, "M": 1, "L": 0}[tone]
        if segs and segs[-1][0] == code and segs[-1][1] == v:
            segs[-1][2] += 1
        else:
            segs.append([code, v, 1])
        bits |= bit << i
    return {"seg": segs, "bits": format(bits, "x")}


def data():
    p = plan()
    parts = p["parts"]
    ms = lambda us: round(us / 1000, 1)

    def notes(lst):
        out = []
        for s, e, n in lst:
            end = e - band.RELEASE_US if e - band.RELEASE_US > s else s + (e - s) / 2
            out.append([ms(s), ms(end), int(n)])
        return out
    voices = [{"part": "chord", "engine": 0, "pin": i, "notes": notes(c)} for i, c in enumerate(parts["chord"])]
    voices.append({"part": "melody", "engine": 1, "pin": 4, "pins": [4, 7], "notes": notes(parts["melody"])})
    voices.append({"part": "bass", "engine": 1, "pin": 5, "notes": notes(parts["bass"])})
    if parts.get("counter"):
        voices.append({"part": "counter", "engine": 1, "pin": 6, "notes": notes(parts["counter"])})
    # the audio's time 0 is the model's clock 0; the engines start at t0
    _, t0 = asyncio.run(band.play(p, 1))
    return {
        "title": "Smooth Grooves", "offset_s": t0 / 1e6, "length_s": round(p["end_us"] / 1e6, 2),
        "voices": voices,
        "drums": [[ms(t), k] for t, k in p["drums"][1]],
        "dropped": [[ms(t), k] for t, k in p["drums"][2]],
        "drum_us": {str(k): band.DRUM_TICKS[k] for k in (1, 2, 3, 4)},
        "frame_us": 34,
        "drum_frames": {str(k): drum_frames(k) for k in (1, 2, 3, 4)},
        "envelopes": {k: list(v) for k, v in band.ENVELOPES.items()},
        "vibrato": list(band.VIBRATO),
    }


def text():
    return ("// Smooth Grooves as the PEMU band plays it: made by sw/board/band2viz.py\n"
            "// from the band's plan (do not edit by hand). Times in ms.\n"
            "window.PEMU_BAND = " + json.dumps(data(), separators=(",", ":")) + ";\n")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    t = text()
    if "--check" in argv:
        ok = os.path.exists(OUT) and open(OUT).read() == t
        print(f"{OUT}: {'up to date' if ok else 'OUT OF DATE'}")
        return 0 if ok else 1
    with open(OUT, "w") as f:
        f.write(t)
    print(f"{OUT}: {len(t)} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
