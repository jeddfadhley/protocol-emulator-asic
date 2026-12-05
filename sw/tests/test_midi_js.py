"""The website's MIDI -> PEMU page (docs/midi/midi2pemu.js) converts MIDI
files exactly as sw/board/midi2pemu.py and sw/pemu/arrange.py do: the same
notes, music box words, conductor step, tick, and host writes. Needs node."""

import json
import os
import shutil
import subprocess
import sys

import pytest

from pemu import arrange, music

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
JS = os.path.abspath(os.path.join(ROOT, "docs", "midi", "midi2pemu.js"))
SONGS = os.path.join(ROOT, "sw", "board", "songs")
sys.path.insert(0, os.path.join(ROOT, "sw", "board"))

import midi2pemu  # noqa: E402

NODE = shutil.which("node")

SCRIPT = """
const M = require(process.argv[1]); const fs = require("fs");
const bars = process.argv[3] ? process.argv[3].split("-").map(Number) : null;
const song = M.readMidi(new Uint8Array(fs.readFileSync(process.argv[2])), bars, 4);
const out = { bpm: song.bpm, notes: song.notes };
for (const v of [1, 2, 3]) out["v" + v] = M.convert(song, v);
console.log(JSON.stringify(out));
"""


def python_conversion(song):
    song = dict(song, chords=[(s, n, (p,)) for s, n, p in song["notes"]])
    tk = arrange.song_tick_us(song)
    out = {}
    words, step_s, sub, _ = arrange.song_box(song)
    out[1] = {"tick_us": tk, "clkdiv": 50 * tk - 1, "words": words, "sub": sub,
              "conductor_crc": music.step_crc(step_s), "gap": 312 // tk}
    for v in (2, 3):
        events = arrange.song_events(song, v)
        out[v] = {"tick_us": tk, "clkdiv": 50 * tk - 1, "notes": [n for _, _, n in events],
                  "events": [[t, vv, music.word(n, 1, tk * 1e-6)] for t, vv, n in events],
                  "gaps": [g // tk for g in music.VOICE_GAPS[:v]]}
    return out


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.parametrize("name,bars", [("gut-genug.mid", "1-16"), ("levels.mid", None)])
def test_js_matches_python(name, bars):
    path = os.path.join(SONGS, name)
    args = [NODE, "-e", SCRIPT, JS, path] + ([bars] if bars else [])
    js = json.loads(subprocess.run(args, capture_output=True, text=True, check=True).stdout)
    py_song = midi2pemu.read_midi(path, tuple(map(int, bars.split("-"))) if bars else None, 4)
    assert js["bpm"] == py_song["bpm"]
    assert sorted(map(tuple, js["notes"])) == sorted(py_song["notes"])
    py = python_conversion(py_song)
    for v in (1, 2, 3):
        got = js["v%d" % v]
        for key, want in py[v].items():
            assert got[key] == want, (name, v, key)


def test_page_songs_are_the_repo_songs():
    """docs/midi/songs.js embeds the same MIDI files as sw/board/songs."""
    import base64
    import re
    text = open(os.path.join(ROOT, "docs", "midi", "songs.js")).read()
    found = dict(re.findall(r'"([a-z-]+)": \{ title: "[^"]*", bars: "[^"]*", midi: "([^"]+)" \}', text))
    assert set(found) == {"gut-genug", "levels"}
    for key, b64 in found.items():
        assert base64.b64decode(b64) == open(os.path.join(SONGS, key + ".mid"), "rb").read(), key


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_page_pins_play_the_notes():
    """The page's pin model: each voice's high half waves are tone's X + 4."""
    script = """
const M = require(process.argv[1]); const fs = require("fs");
const song = M.readMidi(new Uint8Array(fs.readFileSync(process.argv[2])), null, 4);
const conv = M.convert(song, 3);
const pins = M.pins(conv, song, 1000000);
const highs = pins.map(p => { const r = new Set(); let n = 0;
  for (let i = 0; i < p.length; i++) { if (p[i]) n++; else if (n) { r.add(n); n = 0; } } return [...r].sort((a, b) => a - b); });
console.log(JSON.stringify({ highs, events: conv.events }));
"""
    out = json.loads(subprocess.run([NODE, "-e", script, JS, os.path.join(SONGS, "levels.mid")],
                                    capture_output=True, text=True, check=True).stdout)
    for v in range(3):
        want = sorted({(w & 4095) + 4 for t, vv, w in out["events"] if vv == v and w and t < 1.9e6})
        assert out["highs"][v] == want, v
