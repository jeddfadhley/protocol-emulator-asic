"""sw/board/drums2midi.py: a drum loop (audio) -> a GM drum part."""

import os
import sys
import wave

import mido
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "board"))
import drums2midi  # noqa: E402

RATE = 48_000


def _loop(path, bpm=95.0, bars=2):
    """A synthetic loop: kick on 1 and 3 (a falling sine), snare on 2 and 4
    (noise over a body), hats on the off-beat 8ths (high noise); beat 1 of
    bar 2 is a kick and a snare struck together (a click, then the body)."""
    rng = np.random.default_rng(1)
    six = 15 / bpm
    n = int(16 * bars * six * RATE)
    a = np.zeros(n)
    t = np.arange(int(0.12 * RATE)) / RATE

    def add(step, x, delay=0.0):
        i = int((step * six + delay) * RATE)
        a[i:i + len(x)] += x[:n - i]
    kick = 0.8 * np.sin(2 * np.pi * 55 * t) * np.exp(-t / 0.15)
    body = np.convolve(rng.standard_normal(len(t)), np.ones(8) / 8, "same")     # noise below about 6 kHz
    snare = 0.6 * body * np.exp(-t / 0.05) + 0.5 * np.sin(2 * np.pi * 100 * t) * np.exp(-t / 0.08)
    hat = np.diff(rng.standard_normal(len(t) + 1)) * 0.3 * np.exp(-t / 0.01)
    want = set()
    for bar in range(bars):
        for s in range(0, 16, 2):
            st = 16 * bar + s
            if bar == 1 and s == 0:
                continue                        # the layered hit, below
            if s in (0, 8):
                add(st, kick); want.add((st, 36))
            elif s in (4, 12):
                add(st, snare); want.add((st, 38))
            else:
                add(st, hat); want.add((st, 42))
    add(16, snare)                                                          # the snare's crack,
    add(16, kick, delay=0.07)                                               # then the kick's body
    want |= {(16, 36), (16, 38)}
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        x = (np.clip(a, -1, 1) * 32000).astype("<i2")
        w.writeframes(np.repeat(x, 2).tobytes())
    return want


def test_transcribes_a_loop(tmp_path):
    wav = str(tmp_path / "loop.wav")
    want = _loop(wav)
    tr = drums2midi.transcribe(wav)
    assert abs(tr["bpm"] - 95) < 0.5 and tr["bars"] == 2
    assert set(tr["hits"]) == want


def test_writes_the_loop_repeated(tmp_path):
    wav, mid = str(tmp_path / "loop.wav"), str(tmp_path / "d.mid")
    want = _loop(wav)
    drums2midi.main([wav, "--out", mid, "--tempo", "100", "--repeat", "3"])
    m = mido.MidiFile(mid)
    ons = [x for x in m.tracks[0] if x.type == "note_on" and x.velocity]
    assert len(ons) == 3 * len(want) and all(x.channel == 9 for x in ons)
    assert any(x.type == "set_tempo" and x.tempo == mido.bpm2tempo(100) for x in m.tracks[0])


SONG = os.path.join(os.path.dirname(__file__), "..", "board", "songs", "smooth-grooves-band")


def test_the_real_loop():
    """Smooth Grooves' drum loop (the recording, free to use): 4 bars at
    95 bpm, 30 hits, 7 of them a kick and a snare together, and the same
    pattern as the song's drums.mid (two loops)."""
    tr = drums2midi.transcribe(os.path.join(SONG, "drums.wav"))
    assert abs(tr["bpm"] - 95) < 1 and tr["bars"] == 4
    assert len(tr["raw"]) == 30 and tr["layered"] == 7
    count = {n: sum(1 for _, k in tr["hits"] if k == n) for n in (36, 38, 42)}
    assert count == {36: 19, 38: 10, 42: 8}
    m = mido.MidiFile(os.path.join(SONG, "drums.mid"))
    ons = [x for t in m.tracks for x in t if x.type == "note_on" and x.velocity]
    assert len(ons) == 2 * len(tr["hits"])
