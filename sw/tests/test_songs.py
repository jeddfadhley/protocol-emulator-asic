"""Songs from MIDI (sw/pemu/arrange.py, sw/board/midi2pemu.py): voice
allocation, and the notes the model actually plays, pin by pin."""

import asyncio
import os
import sys

import pytest

from pemu import arrange, music, songs
from pemu.bench import ModelBench
from pemu.scenarios import program

BOARD = os.path.join(os.path.dirname(__file__), "..", "board")
sys.path.insert(0, BOARD)

import midi2pemu  # noqa: E402
import pemu_board  # noqa: E402
from pemu_demos import SONGS2  # noqa: E402

GUT = songs.GUT_GENUG
NOTES = arrange.song_notes(GUT)
# A small made-up song (not from a MIDI file) with a bass below tone's range
# at 1 us ticks (F2, 87 Hz) and up to 3 notes at once, short enough that the
# music box interleaves its melody and chords.
LOW = {
    "title": "Low test",
    "bpm": 128,
    "steps_per_beat": 4,
    "chords": [
        (0, 2, (41, 48, 60)),
        (2, 2, (41, 48, 64)),
        (4, 2, (43, 50, 59)),
        (6, 2, (45, 52, 62)),
        (8, 4, (48, 55, 67)),
        (14, 2, (41, 48, 69)),
    ],
}


def test_allocation():
    c_major = (48, 55, 60, 64)
    assert arrange.allocate(c_major, 1) == [(64,)]
    assert arrange.allocate(c_major, 2) == [(64,), (48, 55, 60)]       # arpeggio, lowest first
    assert arrange.allocate(c_major, 3) == [(64,), (55,), (48,)]       # C4 doubles C3: dropped
    assert arrange.allocate((55, 62, 69, 74), 3) == [(74,), (69,), (55,)]   # D4 doubles D5
    assert arrange.allocate((55, 62, 69, 72), 3) == [(72,), (69,), (55, 62)]  # no doubling: arp
    assert arrange.allocate((), 2) == [(), ()]
    assert arrange.allocate((60,), 3) == [(60,), (), ()]


def test_voicing_melody_bass_and_the_important_notes():
    """No arpeggio: melody (highest) on voice 0, bass (lowest) on voice 1,
    then 3rds and 7ths before colour notes, the root, the 5th, and octave
    doubles; the rest are dropped."""
    v = arrange.voice
    c_major = (48, 55, 60, 64)
    assert v(c_major, 1) == [(64,)]
    assert v(c_major, 2) == [(64,), (48,)]
    assert v(c_major, 3) == [(64,), (48,), (55,)]           # G (5th) before C4 (an octave double)
    assert v((48, 52, 55, 59, 72), 3) == [(72,), (48,), (59,)]   # Cmaj7: E or B (3rd, 7th) ...
    assert v((48, 52, 55, 59, 72), 4) == [(72,), (48,), (59,), (52,)]   # ... both, never the 5th
    assert v((52, 55, 60, 67), 3) == [(67,), (52,), (60,)]  # C/E: the root (not in the bass)
    assert v((50, 57, 62, 66), 3) == [(66,), (50,), (57,)]  # D: A (5th), not D4 (a double)
    assert v((60,), 3) == [(60,), (), ()]
    assert v((), 2) == [(), ()]
    assert v((48, 64), 3) == [(64,), (48,), ()]
    assert arrange.dropped(c_major, 3) == [60]
    assert arrange.dropped(c_major, 2) == [55, 60]


def test_voicing_root_and_ties():
    """The root comes from the accompaniment (the melody may be a passing
    note); between equally important notes the one nearest to the inner
    voice's last note wins (no jumps), then the higher."""
    assert arrange.chord_root((46, 50, 53, 57)) == 10        # B-flat maj7
    assert arrange.chord_root((50, 53, 55, 58)) == 7         # G minor 7 over D
    assert arrange.chord_root((48, 52, 57)) == 9             # A minor over C
    chord = (48, 51, 53, 57, 74)                             # F7 over C, melody D
    assert arrange.voice(chord, 3, [None, None, 55]) == [(74,), (48,), (57,)]   # A: 2 away
    assert arrange.voice(chord, 3, [None, None, 50]) == [(74,), (48,), (51,)]   # E-flat: 1 away
    assert arrange.voice(chord, 3) == [(74,), (48,), (57,)]                     # no history: higher


def test_no_arpeggio_anywhere():
    """By default every action is one note (or a rest): nothing switches
    faster than the song's own notes; inner voices move by small steps."""
    for song in (GUT, songs.SMOOTH_GROOVES, songs.ODE_TO_JOY_3):
        for voices in (2, 3):
            acts = arrange.actions(arrange.segments(arrange.song_notes(song)), voices)
            assert all(a is None or len(a) == 1 for _, per in acts for a in per)
            events = arrange.song_events(song, voices)
            steps = arrange.step_us(song["bpm"], song["steps_per_beat"])
            times = sorted({t for t, v, _ in events})
            assert all(abs(t / steps - round(t / steps)) < 0.001 for t in times)   # on the grid
    inner = [a[0] for _, per in arrange.actions(arrange.segments(arrange.song_notes(
        songs.SMOOTH_GROOVES)), 3) for a in per[2:] if a and a[0] is not None]
    jumps = [abs(b - a) for a, b in zip(inner, inner[1:])]
    assert max(jumps) <= 12 and sum(jumps) / len(jumps) < 5


def test_arp_option_keeps_the_old_way():
    acts = arrange.actions(arrange.segments(NOTES), 2, arp=True)
    assert acts[0][1] == [(64,), (48, 55, 60)]


def test_segments_and_held_notes():
    # a long bass under two melody notes: the bass is not struck again
    notes = [(0, 4, 48), (0, 2, 64), (2, 2, 67), (6, 2, 60)]
    segs = arrange.segments(notes)
    assert [(s, n, p) for s, n, p, _ in segs] == [
        (0, 2, (48, 64)), (2, 2, (48, 67)), (4, 2, ()), (6, 2, (60,))]
    acts = arrange.actions(segs, 2)
    assert acts == [(2, [(64,), (48,)]), (2, [(67,), None]), (2, [(None,), (None,)]),
                    (2, [(60,), None]), (0, [(None,), None])]
    assert arrange.melody(arrange.actions(segs, 1)) == [(64, 2), (67, 2), (None, 2), (60, 2)]


def test_gut_genug_fits():
    """In tone's range at 1 us ticks; the music box's melody fits the packet
    RAM (with the chords interleaved it would need 257 words)."""
    assert arrange.song_tick_us(GUT) == 1
    for n in {p for _, _, p in NOTES}:
        assert 1 <= music.half_period_x(n) <= music.X_MAX
    words, _, sub, _ = arrange.song_box(GUT)
    assert sub == 1 and len(words) == 65 and words[-1] == 0   # 64 8th notes and the end
    assert sum(1 + (w >> 12) for w in words[:-1]) == 8 * 16   # 8 bars of 16th steps
    assert len(arrange.interleaved(arrange.segments(NOTES))) + 1 > 128


def test_low_song_fits():
    """F2 needs 2 us ticks (CLKDIV 99); on one voice a short song's melody
    and chords interleave in 32nd notes; 3 voices play it exactly."""
    notes = arrange.song_notes(LOW)
    assert min(p for _, _, p in notes) == 41
    try:
        music.half_period_x(41)
        assert False, "F2 fits at 1 us ticks?"
    except ValueError:
        pass
    assert arrange.song_tick_us(LOW) == 2
    for n in {p for _, _, p in notes}:
        assert 1 <= music.half_period_x(n, 2e-6) <= music.X_MAX
    words, _, sub, _ = arrange.song_box(LOW)
    assert sub == 2 and len(words) == 30              # 14 steps x 2 notes, a rest, 2 steps x 2, the end
    assert [w & music.X_MAX for w in words[:4]] == [
        music.half_period_x(n, 2e-6) for n in (60, 41, 60, 48)]   # melody, low, melody, next
    for _, _, sounding, _ in arrange.segments(notes):    # no arpeggio, nothing dropped
        parts = arrange.allocate(sounding, 3)
        assert all(len(p) <= 1 for p in parts)
        assert sorted(p[0] for p in parts if p) == list(sounding)


@pytest.mark.parametrize("name", ["GUT_GENUG", "SMOOTH_GROOVES"])
def test_board_driver_writes_match_the_schedule(name):
    """Pemu.music2's loop (MicroPython) makes the same writes as arrange.schedule."""
    sent = []
    arp, parts = SONGS2[name]
    pemu_board.Pemu(None).play_parts(parts, arp, send=lambda *e: sent.append(e))
    want = [(t, v, music.word(n, 1, 2e-6))
            for t, v, n in arrange.song_events(getattr(songs, name), 2, arp)]
    assert sent == want
    assert len(want) > 50


def _expected(events, voice):
    return [music.half_period_x(n) for _, v, n in events if v == voice and n is not None]


def test_music_box_plays_the_melody():
    """The model plays the melody's notes, in order, from the packet RAM
    (a fast conductor: 4,000-clock steps)."""
    words = arrange.song_box(GUT)[0]

    async def go():
        b = ModelBench()
        log = b.monitor(midi2pemu.EdgeLog(1 << music.SPEAKER_PIN))
        await music.music_box(b, words, program("tone"), program("conductor"),
                              tone_cfg=music.tone_config(clkdiv=0, gap=15),
                              conductor_cfg=music.conductor_config(clkdiv=0, step=3997))
        await b.run(sum(1 + (w >> 12) for w in words) * 4000 + 20_000)
        return log
    log = asyncio.run(go())
    assert midi2pemu.decode(log, music.SPEAKER_PIN) == [w & music.X_MAX for w in words if w]


def test_two_voices_play_the_schedule():
    """Host-driven, real timing, with --arp: the first two 8th notes (melody
    on uio[7], the chord's arpeggio on uio[6]) are exactly the notes
    scheduled."""
    events = [e for e in arrange.song_events(GUT, 2, arp=True) if e[0] < 491_803]
    assert _expected(events, 1)[:3] == [music.half_period_x(n) for n in (48, 55, 60)]
    log = asyncio.run(midi2pemu._host_voices(events, [0, 1], music.VOICE_PINS[:2], [0, 1],
                                             music.VOICE_GAPS[:2], 495_000))
    for v in (0, 1):
        assert midi2pemu.decode(log, music.VOICE_PINS[v]) == _expected(events, v), v


def test_low_song_three_voices_play_exactly():
    """v5's three voices (here: two models), 2 us ticks, the first half bar:
    each voice plays exactly its scheduled notes."""
    events = [e for e in arrange.song_events(LOW, 3) if e[0] < 937_500]
    end = 940_000 // 2
    a = asyncio.run(midi2pemu._host_voices(events, [0, 1], music.VOICE_PINS[:2], [0, 1],
                                           music.VOICE_GAPS[:2], end, 2))
    b = asyncio.run(midi2pemu._host_voices(events, [2], music.VOICE_PINS[2:], [2],
                                           music.VOICE_GAPS[2:], end, 2))
    for v, log in ((0, a), (1, a), (2, b)):
        want = [music.half_period_x(n, 2e-6) for _, vv, n in events if vv == v and n]
        assert want and midi2pemu.decode(log, music.VOICE_PINS[v]) == want, v


@pytest.mark.parametrize("name", ["GUT_GENUG"])
def test_board_music_loads_the_song(name):
    from test_board_driver import ModelLink
    link = ModelLink(idle_clocks=0)
    pemu_board.Pemu(link).music(name)
    words = arrange.song_box(getattr(songs, name))[0]
    assert link.core.ram[:len(words)] == words
    assert link.core.ctrl & 3 == 3
