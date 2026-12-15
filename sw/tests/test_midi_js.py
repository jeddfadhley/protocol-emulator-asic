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
for (const v of [2, 3]) out["a" + v] = M.convert(song, v, 20000, true);
console.log(JSON.stringify(out));
"""


# A small made-up song (not from a MIDI file): (start, length) in 16th
# notes, and the notes. Its F2 bass needs 2 us ticks (CLKDIV 99), and it is
# short enough for the music box to interleave its melody and chords.
LOW_CHORDS = [(0, 2, (41, 48, 60)), (2, 2, (41, 48, 64)), (4, 2, (43, 50, 59)),
              (6, 2, (45, 52, 62)), (8, 4, (48, 55, 67)), (14, 2, (41, 48, 69))]


@pytest.fixture
def low_mid(tmp_path):
    """LOW_CHORDS as a MIDI file (128 bpm, 480 ticks a beat)."""
    import mido
    events = sorted([(s * 120, 1, p) for s, _, ps in LOW_CHORDS for p in ps]
                    + [((s + n) * 120, 0, p) for s, n, ps in LOW_CHORDS for p in ps])
    track, now = mido.MidiTrack(), 0
    track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(128)))
    for t, on, p in events:
        track.append(mido.Message("note_on", note=p, velocity=100 if on else 0, time=t - now))
        now = t
    mid = mido.MidiFile(ticks_per_beat=480)
    mid.tracks.append(track)
    path = str(tmp_path / "low.mid")
    mid.save(path)
    return path


def python_conversion(song, arp=False):
    song = dict(song, chords=[(s, n, (p,)) for s, n, p in song["notes"]])
    tk = arrange.song_tick_us(song)
    out = {}
    words, step_s, sub, _ = arrange.song_box(song)
    out[1] = {"tick_us": tk, "clkdiv": 50 * tk - 1, "words": words, "sub": sub,
              "conductor_crc": music.step_crc(step_s), "gap": 312 // tk}
    for v in (2, 3):
        events = arrange.song_events(song, v, arp=arp)
        out[v] = {"tick_us": tk, "clkdiv": 50 * tk - 1, "notes": [n for _, _, n in events],
                  "events": [[t, vv, music.word(n, 1, tk * 1e-6)] for t, vv, n in events],
                  "gaps": [g // tk for g in music.VOICE_GAPS[:v]]}
    return out


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.parametrize("name,bars", [("gut-genug.mid", "1-16"), ("low", None),
                                       ("smooth-grooves.mid", None)])
def test_js_matches_python(name, bars, request):
    path = request.getfixturevalue("low_mid") if name == "low" else os.path.join(SONGS, name)
    args = [NODE, "-e", SCRIPT, JS, path] + ([bars] if bars else [])
    js = json.loads(subprocess.run(args, capture_output=True, text=True, check=True).stdout)
    py_song = midi2pemu.read_midi(path, tuple(map(int, bars.split("-"))) if bars else None, 4)
    assert js["bpm"] == py_song["bpm"]
    assert sorted(map(tuple, js["notes"])) == sorted(py_song["notes"])
    py = python_conversion(py_song)
    if name == "low":                 # the 2 us tick and the interleaved music box
        assert py[1]["tick_us"] == 2 and py[1]["sub"] == 2
    for v in (1, 2, 3):
        got = js["v%d" % v]
        for key, want in py[v].items():
            assert got[key] == want, (name, v, key)
    arp = python_conversion(py_song, arp=True)      # --arp: the older way, still the same
    for v in (2, 3):
        for key, want in arp[v].items():
            assert js["a%d" % v][key] == want, (name, "arp", v, key)
    assert py[2]["events"] != arp[2]["events"]


def test_page_songs_are_the_repo_songs():
    """docs/midi/songs.js embeds the same MIDI files as sw/board/songs."""
    import base64
    import re
    text = open(os.path.join(ROOT, "docs", "midi", "songs.js")).read()
    found = dict(re.findall(r'"([a-z-]+)": \{ title: "[^"]*", bars: "[^"]*", midi: "([^"]+)" \}', text))
    assert set(found) == {"gut-genug", "smooth-grooves"}
    for key, b64 in found.items():
        assert base64.b64decode(b64) == open(os.path.join(SONGS, key + ".mid"), "rb").read(), key


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_page_pins_play_the_notes(low_mid):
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
    out = json.loads(subprocess.run([NODE, "-e", script, JS, low_mid],
                                    capture_output=True, text=True, check=True).stdout)
    for v in range(3):
        want = sorted({(w & 4095) + 4 for t, vv, w in out["events"] if vv == v and w and t < 1.9e6})
        assert out["highs"][v] == want, v


def test_page_ode_is_the_repo_arrangement():
    """docs/midi/songs.js carries Ode to Joy's three-part arrangement as notes."""
    import re
    from pemu import songs
    text = open(os.path.join(ROOT, "docs", "midi", "songs.js")).read()
    m = re.search(r'"ode-to-joy-3": \{ title: "[^"]*", bpm: (\d+), steps_per_beat: (\d+),\s*chords: (\[.*?\]) \}',
                  text, re.S)
    assert m
    ode = songs.ODE_TO_JOY_3
    assert (int(m.group(1)), int(m.group(2))) == (ode["bpm"], ode["steps_per_beat"])
    assert json.loads(m.group(3)) == [[a, n, list(ps)] for a, n, ps in ode["chords"]]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_page_sound_card_matches_python():
    """The page's sound card (renderDac) makes a stream as good as the
    host's: Python's own mix of the same notes, compared with the page's
    bits through the RC filter, is within -55 dB in 20 Hz-10 kHz."""
    pytest.importorskip("numpy")
    from pemu import dac
    perf = [[0.0, 0.4, 48, 100], [0.05, 0.4, 60, 90], [0.1, 0.4, 64, 80], [0.15, 0.4, 67, 70]]
    script = """
const M = require(process.argv[1]);
const r = M.renderDac(JSON.parse(process.argv[2]));
process.stdout.write(Buffer.from(r.bits).toString("base64"));
"""
    out = subprocess.run([NODE, "-e", script, JS, json.dumps(perf)], capture_output=True,
                         text=True, check=True).stdout
    import base64
    bits = base64.b64decode(out)
    words, x, _ = dac.render([tuple(p) for p in perf])
    assert len(bits) == len(x)
    assert dac.snr_db(dac.pack(bits), x) > 55


VIZ_SMOKE = r"""
// A fake DOM, enough for viz.js: canvases record nothing, but every drawing call runs.
const ctx2d = new Proxy({}, { get: (t, k) => k in t ? t[k] : (k === "getImageData" ? () => ({}) : () => {}), set: (t, k, v) => { t[k] = v; return true; } });
function el(tag) {
  return { tag, style: {}, dataset: {}, children: [], classList: { add() {} }, clientWidth: 640, width: 0, height: 0,
    append(...c) { this.children.push(...c); }, appendChild(c) { this.children.push(c); }, addEventListener() {},
    getContext: () => ctx2d, set innerHTML(v) { this._h = v; }, get innerHTML() { return this._h || ""; } };
}
const audios = {}, divs = [];
global.document = { head: el("head"), createElement: el, getElementById: id => audios[id] || null,
  querySelectorAll: () => divs };
global.window = globalThis; global.devicePixelRatio = 2;
global.requestAnimationFrame = f => 0; global.cancelAnimationFrame = () => {};
global.addEventListener = () => {};
global.atob = b => Buffer.from(b, "base64").toString("binary");
const dir = process.argv[2];
global.Midi2Pemu = require(dir + "/midi2pemu.js"); require(dir + "/songs.js"); require(dir + "/viz.js");
for (const [song, mode] of [["smooth-grooves", "voices"], ["smooth-grooves", "dac"], ["gut-genug", "voices"], ["ode-to-joy-3", "voices"], ["ode-to-joy-3", "dac"]]) {
  const d = el("div"); d.dataset = { song, mode, voices: "3", audio: song + mode, offset: "0.05" };
  divs.push(d); audios[song + mode] = { currentTime: 0 };
}
PemuViz.attachAll();
const V = PemuViz.Viz;
// draw a few moments through fresh Viz objects
const M = Midi2Pemu;
for (const key of ["smooth-grooves", "gut-genug", "ode-to-joy-3"]) {
  const song = PemuViz.songFrom(PEMU_SONGS[key]);
  for (const mode of ["voices", "dac"]) {
    const v = new V(el("div"), { song, mode, voices: 3, conv: mode === "voices" ? M.convert(song, 3) : null });
    for (const t of [0, 1.3, 5.2, 12]) v.draw(t);
  }
  const v1 = new V(el("div"), { song, mode: "voices", voices: 1, conv: M.convert(song, 2) }); v1.draw(2);
}
console.log("viz ok");
"""


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_page_pictures_draw():
    """docs/midi/viz.js (the piano roll and the scope, on the MIDI page and
    the listen page) draws every song in every mode without an error, on a
    stand-in DOM whose canvases accept any drawing call."""
    out = subprocess.run([NODE, "-e", VIZ_SMOKE, "x", os.path.dirname(JS)], capture_output=True,
                         text=True)
    assert out.returncode == 0 and "viz ok" in out.stdout, out.stderr
