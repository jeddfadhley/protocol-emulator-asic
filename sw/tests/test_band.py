"""The PEMU band (sw/pemu/band.py, sw/programs/edges.pasm, drums.pasm,
docs/band.md): the firmware assembles and fits, the pins play exactly the
planned notes, chords are true simultaneous notes (no arpeggio), the MIDI
converter maps tracks and channel 10 onto the band, and the preview is
deterministic."""

import asyncio
import os
import sys

import pytest

from pemu import band, songs
from pemu.bench import ModelBench
from pemu.host import EngineConfig
from pemu.scenarios import program

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "board"))

import midi2pemu  # noqa: E402

np = pytest.importorskip("numpy")
mido = pytest.importorskip("mido")


def test_firmware_fits():
    edges, drums = program("edges"), program("drums")
    assert len(edges.code) == 3                 # a word is played in 3 instructions
    assert len(drums.code) <= 512               # one engine's instruction memory
    # every page-local jump assembled, so each routine sits inside one 64-word page
    assert {drums.labels[k] // 64 for k in ("kick", "snare", "hat")} == {1, 2, 3}
    assert max(drums.labels[k] for k in ("go", "top")) < 64


def test_words_are_in_range():
    plan = band.build(songs.GUT_GENUG)
    for name in ("chord", "line"):
        words, states = plan[name]
        assert all(0 <= w < 1 << 16 for w in words)
        gaps = [b[0] - a[0] for a, b in zip(states, states[1:])]
        assert min(gaps) >= band.MIN_STRETCH
        assert words[-1] >> 12 == 0             # the last state is silence


def test_chords_are_simultaneous_not_arpeggiated():
    p, step = band.parts(songs.GUT_GENUG)
    chord = p["chord"]
    # the first chord of Gut Genug has four notes: they all sound together
    first = [n for slot in chord for n in slot if n[0] == 0]
    assert len(first) == 4
    assert len({(s, e) for s, e, _ in first}) == 1 or max(e for _, e, _ in first) - min(e for _, e, _ in first) < 1
    # no pin ever plays a note shorter than a step: nothing is swapped quickly
    assert min(e - s for slot in chord for s, e, _ in slot) >= step - 1
    assert min(e - s for s, e, _ in p["melody"]) >= step - 1
    # at any moment, as many pins sound as there are notes (up to 4)
    for t in range(0, int(step * 16), int(step)):
        sounding = sum(1 for slot in chord for s, e, _ in slot if s <= t + 1 < e)
        assert sounding == 4


async def _measure(kind):
    b = ModelBench()
    await b.setup(2, program("drums"), 0, band.configs()[2])
    await b.start(4)
    e = b.core.engines[2]
    await b.run(50)
    await b.push(2, kind << 14)
    first = None
    for i in range(400_000):
        await b.run(1)
        if e.pc != 0 and first is None:
            first = i
        if first is not None and e.pc == 0 and i > first:
            return i - first + 1
    raise AssertionError


@pytest.mark.parametrize("kind", [0, 1, 2, 3])
def test_drum_hit_lengths(kind):
    assert asyncio.run(_measure(kind)) == band.DRUM_TICKS[kind]


def test_drum_gap_unit():
    async def go(gap):
        b = ModelBench()
        await b.setup(2, program("drums"), 0, band.configs()[2])
        await b.start(4)
        e = b.core.engines[2]
        await b.run(50)
        await b.push(2, gap)
        first = None
        for i in range(10_000):
            await b.run(1)
            if e.pc != 0 and first is None:
                first = i
            if first is not None and e.pc == 0 and i > first:
                return i - first + 1
    one, two = asyncio.run(go(1)), asyncio.run(go(2))
    assert two - one == band.GAP_UNIT


def _short(song_ms=400):
    return band.build(songs.GUT_GENUG), song_ms * 1000


def test_pins_play_the_plan_exactly():
    plan, end = _short()
    log, t0 = asyncio.run(band.play(plan, end))
    for name, pins in (("chord", band.CHORD_PINS), ("line", band.LINE_PINS)):
        want, last = [], 0
        for t, m in plan[name][1]:
            if m != last:
                want.append((t, m))
                last = m
        n = sum(1 for t, _ in want if t < end - 50_000)
        assert n > 100
        got = band.group_edges(log, pins, t0)[:n]
        assert [m for _, m in got] == [m for _, m in want[:n]]
        assert {g - w for (g, _), (w, _) in zip(got, want[:n])} == {1}   # one constant tick
    # the first hit is a kick: its pin starts moving when planned (+36 ticks of set-up)
    kick = [t for t, w in log.edges if t >= t0 and w >> band.KICK_PIN & 1]
    assert kick and abs((kick[0] - t0) - 36) <= 3


def test_preview_is_deterministic(tmp_path):
    plan, _ = _short()
    outs = []
    for i in range(2):
        log, t0 = asyncio.run(band.play(plan, 250_000))
        sig = band.signal(log, 250_000)
        path = str(tmp_path / f"{i}.wav")
        midi2pemu.write_wav(path, sig, 1)
        outs.append(open(path, "rb").read())
    assert outs[0] == outs[1] and len(outs[0]) > 20_000


def _midi(tmp_path):
    mid = mido.MidiFile(ticks_per_beat=480)
    tr = []

    def track(events):
        t = mido.MidiTrack()
        last = 0
        for tick, typ, ch, note in sorted(events):
            t.append(mido.Message(typ, channel=ch, note=note, velocity=90 if typ == "note_on" else 0,
                                  time=tick - last))
            last = tick
        mid.tracks.append(t)
    beat = 480
    track([(0, "note_on", 0, 76), (beat, "note_off", 0, 76), (beat, "note_on", 0, 79), (2 * beat, "note_off", 0, 79)])
    track([(0, "note_on", 1, 36), (2 * beat, "note_off", 1, 36)])
    track([(i, t, 2, n) for n in (60, 64, 67) for i, t in ((0, "note_on"), (2 * beat, "note_off"))])
    track([(0, "note_on", 9, 36), (0, "note_off", 9, 36), (beat, "note_on", 9, 38), (beat, "note_off", 9, 38),
           (beat // 2, "note_on", 9, 42), (beat // 2, "note_off", 9, 42), (beat, "note_on", 9, 60),
           (beat, "note_off", 9, 60)])
    path = str(tmp_path / "band.mid")
    mid.save(path)
    return path


def test_midi_maps_onto_the_band(tmp_path):
    song = midi2pemu.read_midi_band(_midi(tmp_path))
    assert [k for _, k in song["drums"]] == [1, 3, 2]          # kick, hat, snare; channel 10's note 60 ignored
    assert len(song["notes"]) == 6                              # no drum note among the notes
    plan, how = midi2pemu.band_plan(song)
    assert "3 tracks" in how and "channel 10" in how
    step = 60e6 / song["bpm"] / song["steps_per_beat"]
    parts = band.parts  # noqa: F841
    # the plan's pins: the chord engine has the three chord notes at once
    states = plan["chord"][1]
    assert max(bin(m).count("1") for _, m in states) == 3
    assert plan["drums"][1] and len(plan["drums"][1]) == 3 and step > 0


def test_old_midi_modes_still_work(tmp_path):
    song = midi2pemu.read_midi(_midi(tmp_path))
    assert song["notes"] and "bpm" in song
