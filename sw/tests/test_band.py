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


def test_kick_and_snare_together():
    """One sound at a time: on beats 2 and 4 the snare stays, elsewhere the kick."""
    beat = 600_000
    hits = [(0, band.KICK), (0, band.SNARE), (beat, band.KICK), (beat, band.SNARE),
            (2.5 * beat, band.KICK), (2.5 * beat, band.SNARE), (3 * beat, band.SNARE), (3 * beat, band.KICK)]
    _, played, dropped = band.drum_words(hits, beat)
    assert [k for _, k in played] == [band.KICK, band.SNARE, band.KICK, band.SNARE]
    assert dropped == [(0, band.SNARE), (beat, band.KICK), (2.5 * beat, band.SNARE), (3 * beat, band.KICK)]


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


SG = os.path.join(os.path.dirname(__file__), "..", "board", "songs", "smooth-grooves-band")


def _smooth_grooves():
    f = lambda n: os.path.join(SG, n)
    plan, _ = midi2pemu.band_plan_parts(bass=f("bass.mid"), chords=f("chords.mid"), drums=f("drums.mid"),
                                        melody=f("trumpet.mid"), counter=f("sax.mid"))
    return plan


def test_streams_stay_in_lockstep():
    """The two rings share the packet RAM half a ring apart: the streams'
    word counts stay within LOCK_SLACK (+1), the pins are unchanged, and the
    host may leave the RAM alone for over 90 ms even at Smooth Grooves'
    busiest moment (96 ms, with the melody's detuned double on pin 7)."""
    plan = _smooth_grooves()
    w0, w1 = plan["chord"][0], plan["line"][0]
    assert band.lock_drift(w0, w1) <= band.LOCK_SLACK + 1
    for name, w in (("chord", w0), ("line", w1)):
        t, end = band._times(w)
        changes = [(a, x >> 12) for a, x in zip(t, w)]
        got, last = [], 0
        for a, m in changes:
            if m != last:
                got.append((a, m))
                last = m
        want, last = [], 0
        for a, m in plan[name][1]:
            if m != last:
                want.append((a, m))
                last = m
        assert got == want
    assert band.refill_deadline_us(plan) > 90_000


def _excerpt(plan, a, b):
    """The plan's pins and drums from a to b us, as a plan of its own."""
    out = {}
    for name in ("chord", "line"):
        voices = [[] for _ in range(4)]
        last = 0
        for t, m in plan[name][1]:
            if t < a:
                last = m
                continue
            if t >= b:
                break
            for i in range(4):
                if (m ^ last) >> i & 1:
                    voices[i].append((t - a, m >> i & 1))
            last = m
        for i in range(4):
            voices[i].append((b - a, 0))
        out[name] = band.edge_words(voices)
    w0, w1 = band.lockstep(out["chord"][0], out["line"][0])
    out["chord"], out["line"] = (w0, out["chord"][1]), (w1, out["line"][1])
    out["drums"] = band.drum_words([(t - a, k) for t, k in plan["drums"][1] if a <= t < b])
    return out


@pytest.mark.parametrize("period,jitter,seed", [(2_000, 3_000, 1), (20_000, 30_000, 2)])
def test_slow_host_plays_exactly(period, jitter, seed):
    """The host latency model: the host only acts every `period` us, each
    time up to `jitter` us late, and a RAM word takes 20 us on the link.
    Smooth Grooves' busiest 2 s (16.5 to 18.5 s) still play every pin change
    exactly on time, with words to spare."""
    plan = _excerpt(_smooth_grooves(), 16_500_000, 18_500_000)
    end = 2_000_000
    st = {}
    log, t0 = asyncio.run(band.play(plan, end, period=period, jitter=jitter, seed=seed, stats=st))
    for name, pins in (("chord", band.CHORD_PINS), ("line", band.LINE_PINS)):
        want, last = [], 0
        for t, m in plan[name][1]:
            if m != last:
                want.append((t, m))
                last = m
        n = sum(1 for t, _ in want if t < end - 50_000)
        got = band.group_edges(log, pins, t0)[:n]
        assert n > 1000 and [m for _, m in got] == [m for _, m in want[:n]]
        assert {g - w for (g, _), (w, _) in zip(got, want[:n])} == {1}
    assert min(st["min_words_left"]) > 100


def test_listen_page_data_is_up_to_date():
    """docs/midi/band-smooth-grooves.js (the listen page's piano roll) is
    what sw/board/band2viz.py makes from the plan today."""
    import band2viz
    assert band2viz.main(["--check"]) == 0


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


def _file(tmp_path, name, events):
    mid = mido.MidiFile(ticks_per_beat=480)
    t, last = mido.MidiTrack(), 0
    for tick, typ, ch, note in sorted(events):
        t.append(mido.Message(typ, channel=ch, note=note, velocity=90 if typ == "note_on" else 0,
                              time=tick - last))
        last = tick
    mid.tracks.append(t)
    path = str(tmp_path / name)
    mid.save(path)
    return path


_B = 480
_CHORD = [(i, t, 0, n) for n in (60, 64, 67, 72) for i, t in ((0, "note_on"), (2 * _B, "note_off"))]
_BASS = [(_B, "note_on", 0, 36), (2 * _B, "note_off", 0, 36)]
_DRUMS = [(0, "note_on", 0, 36), (10, "note_off", 0, 36), (_B, "note_on", 0, 38), (_B + 10, "note_off", 0, 38)]


def test_one_and_two_tracks_and_drums_only(tmp_path):
    one = midi2pemu.read_midi_band(_file(tmp_path, "one.mid", _CHORD + _BASS))
    plan, how = midi2pemu.band_plan(one)
    assert "one track" in how and max(bin(m).count("1") for _, m in plan["chord"][1]) == 4
    only = midi2pemu.read_midi_band(_file(tmp_path, "d.mid", [(t, y, 9, n) for t, y, _, n in _DRUMS]))
    plan, how = midi2pemu.band_plan(only)
    assert "drums only" in how and len(plan["drums"][1]) == 2
    assert plan["end_us"] > plan["drums"][1][-1][0]


def test_separate_part_files(tmp_path):
    plan, how = midi2pemu.band_plan_parts(bass=_file(tmp_path, "b.mid", _BASS),
                                          chords=_file(tmp_path, "c.mid", _CHORD),
                                          drums=_file(tmp_path, "d.mid", _DRUMS))   # drums on channel 1
    assert "drums from the drums file (2 hits)" in how
    assert max(bin(m).count("1") for _, m in plan["chord"][1]) == 4          # the whole chord at once
    # the bass file's note starts a beat in: bar 1 is tick 0 in every part file
    beat = 60e6 / 120
    first_bass = min(t for t, m in plan["line"][1] if m & 0b0010)   # pin 5: the bass
    assert abs(first_bass - beat) < 10
    assert [k for _, k in plan["drums"][1]] == [band.KICK, band.SNARE]


def test_part_files_counter_melody_legato_and_late_start(tmp_path):
    bar = 4 * _B
    late = lambda ev: [(t + 32 * bar, y, c, n) for t, y, c, n in ev]     # a project that starts at bar 33
    mel = late([(0, "note_on", 0, 76), (_B + 60, "note_off", 0, 76),      # legato: overlaps the next note
                (_B, "note_on", 0, 74), (2 * _B, "note_off", 0, 74)])
    sax = late([(_B // 2, "note_on", 0, 60), (2 * _B, "note_off", 0, 60)])
    plan, how = midi2pemu.band_plan_parts(chords=_file(tmp_path, "c.mid", late(_CHORD)),
                                          melody=_file(tmp_path, "m.mid", mel),
                                          counter=_file(tmp_path, "s.mid", sax),
                                          drums=_file(tmp_path, "d.mid", _DRUMS))
    assert "counter-melody: 1 notes" in how
    beat = 60e6 / 120
    states = plan["line"][1]
    assert abs(min(t for t, m in states if m & 0b0100) - beat / 2) < 10     # pin 6: the sax, half a beat in
    assert abs(min(t for t, m in states if m & 0b0001)) < 10                # pin 4: the melody, at once
    first = lambda bit: min(t for t, m in states if m & bit)
    assert abs(first(0b1000) - first(0b0001)) <= band.MIN_STRETCH          # pin 7 doubles pin 4
    # the drums file starts at its own first hit: the kick at 0
    assert plan["drums"][1][0][1] == band.KICK and plan["drums"][1][0][0] < 100
    # the first melody note was cut where the second starts (a beat in, minus the release gap)
    p = midi2pemu._mono([(0, beat + 50_000, 76), (beat, 2 * beat, 74)], max)
    assert p[0][1] == beat and p[1] == (beat, 2 * beat, 74)
