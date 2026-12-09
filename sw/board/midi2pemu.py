#!/usr/bin/env python3
"""MIDI file -> PEMU music: note words, voice parts, and preview WAVs.

    # what PEMU would play (words and host writes), from a MIDI file:
    python3 sw/board/midi2pemu.py song.mid --bars 1-16 --voices 2
    # the song as a Python entry for sw/pemu/songs.py:
    python3 sw/board/midi2pemu.py song.mid --bars 1-16 --module GUT_GENUG --title "Gut Genug"
    # preview WAVs of a song in sw/pemu/songs.py, rendered from the model's pins:
    python3 sw/board/midi2pemu.py --render GUT_GENUG --voices 2 --wav out.wav

Notes are quantised to a grid (--grid steps per beat, default 4: 16th
notes); a note shorter than a step lasts one step. Voices are shared out
by sw/pemu/arrange.py, one steady note per voice: the melody (the highest
note) on voice 0, the bass on voice 1, then the chord's most important
other notes (3rd and 7th first); the rest are dropped. --arp brings back
the older way: the rest of each chord as a fast arpeggio on the last voice.

    # the "sound card": every note, mixed by the host and played as a 1-bit
    # stream (sw/programs/dac.pasm, sw/pemu/dac.py):
    python3 sw/board/midi2pemu.py song.mid --dac --wav out.wav
    # the band (v5, three engines): chords on engine 0, bass and melody on
    # engine 1, drums on engine 2 (sw/pemu/band.py, docs/band.md). A
    # multi-track file maps channel 10 (GM drums) to the drums, the lowest
    # track to the bass, the highest to the melody and the rest to the chord;
    # a one-track file is split by pitch. Chords are always true simultaneous
    # notes on their own pins, never an arpeggio.
    python3 sw/board/midi2pemu.py song.mid --band --wav out.wav
    python3 sw/board/midi2pemu.py --render GUT_GENUG --band --wav out.wav
Every note must be in `tone`'s range at 1 us ticks (MIDI 47, B2, upward).

Rendering runs the reference model with 1-clock ticks (CLKDIV 0) and
counts a clock as 1 us, which is tick for tick what the chip does at
50 MHz with CLKDIV 49 (`tone`) and 499 (`conductor`). Several voices are
mixed as if each pin drove one speaker input through its own resistor
(the input sees the average of the pins). Reading a MIDI file needs the
`mido` package; rendering needs `numpy`.
"""

import argparse
import asyncio
import os
import sys
import wave

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pemu import arrange, music, songs  # noqa: E402

RATE = 44_100


# ----- reading MIDI -----

def read_midi(path, bars=None, grid=4):
    """-> dict(bpm, steps_per_beat, notes=[(start, length, note)] in grid
    steps, raw=[(start s, end s, note)]). Bar 1 is the bar of the first
    note (DAWs often put the song after a pre-roll)."""
    import mido
    mid = mido.MidiFile(path)
    tpb = mid.ticks_per_beat
    tempo, num, den = 500_000, 4, 4
    events, on, t = [], {}, 0
    for msg in mido.merge_tracks(mid.tracks):
        t += msg.time
        if msg.type == "set_tempo":
            tempo = msg.tempo
        elif msg.type == "time_signature":
            num, den = msg.numerator, msg.denominator
        elif msg.type == "note_on" and msg.velocity:
            on.setdefault((msg.channel, msg.note), []).append(t)
        elif msg.type in ("note_on", "note_off"):
            starts = on.get((msg.channel, msg.note))
            if starts:
                events.append((starts.pop(0), t, msg.note))
    if not events:
        raise ValueError("no notes in " + path)
    bar = tpb * num * 4 // den
    origin = min(s for s, _, _ in events) // bar * bar
    lo, hi = (bars or (1, 10 ** 6))
    first, last = origin + (lo - 1) * bar, origin + hi * bar
    step = tpb // grid
    notes, raw = [], []
    for s, e, n in sorted(events):
        if not first <= s < last:
            continue
        e = min(e, last)
        a = round((s - first) / step)
        b = max(round((e - first) / step), a + 1)
        notes.append((a, b - a, n))
        sec = tempo / 1e6 / tpb
        raw.append(((s - first) * sec, (e - first) * sec, n))
    bpm = round(60e6 / tempo, 3)
    return {"bpm": int(bpm) if bpm == int(bpm) else bpm, "steps_per_beat": grid,
            "notes": notes, "raw": raw}


def module_entry(name, title, song, source=""):
    """A sw/pemu/songs.py entry: chords (notes with the same start and
    length) on one line each."""
    chords = {}
    for s, n, p in song["notes"]:
        chords.setdefault((s, n), []).append(p)
    lines = [f"{name} = {{",
             f"    \"title\": {title!r},",
             f"    \"bpm\": {song['bpm']!r},",
             f"    \"steps_per_beat\": {song['steps_per_beat']},",
             f"    \"tick_us\": {song['tick_us']},     # tone's tick: CLKDIV {50 * song['tick_us'] - 1}",
             "    # (start step, length in steps, MIDI notes)" + (f"; from {source}" if source else ""),
             "    \"chords\": ["]
    for (s, n), ps in sorted(chords.items()):
        lines.append(f"        ({s}, {n}, {tuple(sorted(ps))}),")
    lines += ["    ],", "}"]
    return "\n".join(lines)


# ----- rendering on the model -----

class EdgeLog:
    """Records (clock, pins) whenever the speaker pins change."""

    def __init__(self, mask):
        self.mask, self.t, self.last, self.edges = mask, 0, 0, [(0, 0)]

    def step(self, wires):
        w = wires & self.mask
        if w != self.last:
            self.edges.append((self.t, w))
            self.last = w
        self.t += 1


async def _music_box(words, step_s, end, tick_us=1):
    """The music box on the model, one clock per `tone` tick (`conductor`'s
    10 us tick is 10 / tick_us clocks); runs to clock `end`."""
    from pemu.bench import ModelBench
    from pemu.scenarios import program
    b = ModelBench()
    log = b.monitor(EdgeLog(1 << music.SPEAKER_PIN))
    await music.music_box(b, words, program("tone"), program("conductor"),
                          tone_cfg=music.tone_config(clkdiv=0, gap=312 // tick_us),
                          conductor_cfg=music.conductor_config(clkdiv=10 // tick_us - 1,
                                                               step=music.step_crc(step_s)))
    await b.run(end - b.cycles)
    return log


async def _host_voices(events, voices, pins, flags, gaps, end, tick_us=1):
    """Engines 0.. play `voices` (voice numbers) on one model, one clock
    per tick; event times are in us."""
    from pemu.bench import ModelBench
    b = ModelBench()
    mask = 0
    for p in pins:
        mask |= 1 << p
    log = b.monitor(EdgeLog(mask))
    await music.voices_start(b, len(voices), clkdiv=0, pins=pins,
                             gaps=[g // tick_us for g in gaps], flags=flags)
    engine = {v: i for i, v in enumerate(voices)}
    for t, v, note in events:
        if v not in engine:
            continue
        t //= tick_us
        if t > b.cycles:
            await b.run(t - b.cycles)
        while not await music.voice_play(b, engine[v], note, flags[engine[v]],
                                         tick_s=tick_us * 1e-6):
            await b.run(20)
    await b.run(end - b.cycles)
    return log


song_notes, song_tick_us, song_events = arrange.song_notes, arrange.song_tick_us, arrange.song_events


def music_box_words(song):
    """-> (words, conductor step in s, sub) for the music box."""
    return arrange.song_box(song)[:3]


def model_logs(song, voices, arp_us=20_000, arp=False):
    """Run the model; -> (list of (EdgeLog, pins), length in clocks, us per clock)."""
    tk = song_tick_us(song)
    if voices == 1:
        words, step_s, _ = music_box_words(song)
        steps = sum(1 + (w >> 12) for w in words[:-1])
        end = (round(steps * step_s * 1e6) + 50_000) // tk
        return [(asyncio.run(_music_box(words, step_s, end, tk)), [music.SPEAKER_PIN])], end, tk
    events = song_events(song, voices, arp_us, arp)
    end = (events[-1][0] + 50_000) // tk
    pins = music.VOICE_PINS[:voices]
    gaps = music.VOICE_GAPS
    if voices <= 2:
        return [(asyncio.run(_host_voices(events, list(range(voices)), pins,
                                          list(range(voices)), gaps[:voices], end, tk)),
                 pins)], end, tk
    # Three voices (v5's third engine): the v4 model has two engines, so the
    # third voice runs on a second model. Each voice is its own engine and
    # its own flag either way; nothing is shared between them.
    a = asyncio.run(_host_voices(events, [0, 1], pins[:2], [0, 1], gaps[:2], end, tk))
    b = asyncio.run(_host_voices(events, [2], pins[2:], [2], gaps[2:], end, tk))
    return [(a, pins[:2]), (b, pins[2:])], end, tk


def decode(log, pin):
    """The notes a pin played: [x] (`tone`'s half period - 4), one per note
    started (a gap of silence, or a change of pitch, starts a new note)."""
    bit = 1 << pin
    runs, level, since = [], 0, 0
    for t, w in log.edges[1:]:
        v = 1 if w & bit else 0
        if v != level:
            runs.append((level, t - since))
            level, since = v, t
    out, prev_high = [], None
    for i, (lv, n) in enumerate(runs):
        if lv != 1 or n < 5:      # (the pull-up before PIN_OE is written: not a note)
            continue
        low = runs[i - 1][1] if i else 10 ** 9
        if prev_high is None or n != prev_high or low > n + 8:
            out.append(n - 4)
        prev_high = n
    return out


def mix(logs, end_us):
    """Pin logs -> one signal, a sample per clock: the average of all the pins (each pin
    through its own equal resistor into a high-impedance input)."""
    import numpy as np
    total = np.zeros(end_us, dtype=np.float32)
    n = 0
    for log, pins in logs:
        for p in pins:
            sig = np.zeros(end_us + 1, dtype=np.float32)
            edges = [(t, 1.0 if w >> p & 1 else 0.0) for t, w in log.edges]
            lv_prev, t_prev = 0.0, 0
            for t, w in edges:
                if t >= end_us:
                    break
                sig[t_prev:t] = lv_prev
                lv_prev, t_prev = w, t
            sig[t_prev:end_us] = lv_prev
            total += sig[:end_us]
            n += 1
    return total / n


def write_wav(path, signal_1mhz, us_per_sample=1):
    """A signal sampled every `us_per_sample` us -> 44.1 kHz 16-bit WAV:
    averaged over each sample (a box filter, against aliasing), DC
    removed, peak at -3 dBFS."""
    import numpy as np
    c = np.concatenate([[0.0], np.cumsum(signal_1mhz, dtype=np.float64)])
    rate_in = 1e6 / us_per_sample
    n = int(len(signal_1mhz) * RATE / rate_in)
    edges = (np.arange(n + 1) * rate_in / RATE).astype(np.int64)
    edges[-1] = min(edges[-1], len(signal_1mhz))
    x = (c[edges[1:]] - c[edges[:-1]]) / np.maximum(edges[1:] - edges[:-1], 1)
    write_wav_44k(path, x)


def write_wav_44k(path, x):
    """A 44.1 kHz signal -> 16-bit WAV: DC removed, peak at -3 dBFS."""
    import numpy as np
    x = np.asarray(x, dtype=np.float64)
    # DC block: a one-pole high-pass at about 10 Hz
    a = 1 - 2 * np.pi * 10 / RATE
    y = np.empty_like(x)
    prev_x = prev_y = 0.0
    x = x - x[0]
    for i in range(len(x)):
        prev_y = a * (prev_y + x[i] - prev_x)
        prev_x = x[i]
        y[i] = prev_y
    y *= 0.708 / max(np.max(np.abs(y)), 1e-9)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((y * 32767).astype("<i2").tobytes())


def reference_signal(raw, end_s):
    """The original notes as ideal square waves (exact pitch, unquantised
    times), averaged over the most notes that sound at once."""
    import numpy as np
    n = int(end_s * 1e6)
    t = np.arange(n) / 1e6
    total = np.zeros(n, dtype=np.float32)
    for s, e, note in raw:
        a, b = int(s * 1e6), min(int(e * 1e6), n)
        f = music.frequency(note)
        total[a:b] += (np.floor(2 * f * (t[a:b] - s)) % 2 == 0).astype(np.float32)
    most = max(sum(1 for s, e, _ in raw if s <= x < e) for x, _, _ in raw)
    return total / most


# ----- the band: a MIDI file -> chord / bass / melody / drums -----

GM_DRUMS = {35: 1, 36: 1,                       # kick
            37: 2, 38: 2, 39: 2, 40: 2,         # side stick, snare, clap, electric snare
            42: 3, 44: 3, 46: 3, 49: 3, 51: 3, 52: 3, 53: 3, 55: 3, 57: 3, 59: 3}   # hats and cymbals


def read_midi_band(path, bars=None, grid=4, origin=None, drum_part=False):
    """-> dict(bpm, steps_per_beat, notes=[(start step, length, note, track)],
    drums=[(step, kind)], tracks=[(track, mean pitch)]). Channel 10 (index 9)
    is the drum kit; its notes become kick/snare/hat hits (GM_DRUMS), other
    drum notes are ignored (with `drum_part`, every channel is read as the
    kit: a drums file exported on another channel). Bar 1 is the bar of the
    first note, or starts at tick `origin` when given (0 for part files
    exported from one project, so the parts stay aligned)."""
    import mido
    mid = mido.MidiFile(path)
    tpb = mid.ticks_per_beat
    tempo, num, den = 500_000, 4, 4
    on, notes, drums = {}, [], []
    for ti, track in enumerate(mid.tracks):
        t = 0
        for msg in track:
            t += msg.time
            if msg.type == "set_tempo":
                tempo = msg.tempo
            elif msg.type == "time_signature":
                num, den = msg.numerator, msg.denominator
            elif msg.type == "note_on" and msg.velocity:
                if msg.channel == 9 or drum_part:
                    if msg.note in GM_DRUMS:
                        drums.append((t, GM_DRUMS[msg.note]))
                else:
                    on.setdefault((ti, msg.channel, msg.note), []).append(t)
            elif msg.type in ("note_on", "note_off") and msg.channel != 9 and not drum_part:
                starts = on.get((ti, msg.channel, msg.note))
                if starts:
                    notes.append((starts.pop(0), t, msg.note, ti))
    if not notes and not drums:
        raise ValueError("no notes in " + path)
    bar = tpb * num * 4 // den
    if origin is None:
        origin = min([s for s, _, _, _ in notes] or [d[0] for d in drums]) // bar * bar
    lo, hi = (bars or (1, 10 ** 6))
    first, last = origin + (lo - 1) * bar, origin + hi * bar
    step = tpb // grid
    out, per = [], {}
    for s, e, n, ti in sorted(notes):
        if first <= s < last:
            a = round((s - first) / step)
            b = max(round((min(e, last) - first) / step), a + 1)
            out.append((a, b - a, n, ti))
            per.setdefault(ti, []).append(n)
    hits = [(round((s - first) / step), k) for s, k in sorted(drums) if first <= s < last]
    bpm = round(60e6 / tempo, 3)
    return {"bpm": int(bpm) if bpm == int(bpm) else bpm, "steps_per_beat": grid, "notes": out,
            "drums": hits, "tracks": sorted((ti, sum(v) / len(v)) for ti, v in per.items())}


def band_plan(song, drums="auto"):
    """A band song (read_midi_band, or a sw/pemu/songs.py entry) -> the
    plan `band.play` runs, and a description. Roles:
      - 3 or more tracks: the lowest track (by average pitch) is the bass
        (its lowest note), the highest the melody (its highest note), all
        the other tracks make the chord;
      - 2 tracks: the lower is the bass, the higher the melody, and the
        chord is the notes of both (up to 4 at once);
      - 1 track (or a song entry): by pitch, at every moment the highest note
        is the melody, the lowest the bass and the chord is all of them.
    Drums: `drums` = "auto" (channel 10 if the file has it, else the plain
    backbeat of band.pattern_drums), "pattern", or "none"."""
    from pemu import band, arrange
    step = arrange.step_us(song["bpm"], song["steps_per_beat"])
    tracks = [t for t, _ in song.get("tracks", [])]
    notes = song["notes"] if "notes" in song else arrange.song_notes(song)
    if "chords" in song:
        notes = [(s, n, p, 0) for s, n, p in notes]
    note_tracks = {n[3] for n in notes}
    tracks = sorted(note_tracks, key=lambda t: sum(n[2] for n in notes if n[3] == t) / max(1, sum(1 for n in notes if n[3] == t)))
    base = {"title": song.get("title", ""), "bpm": song["bpm"], "steps_per_beat": song["steps_per_beat"]}

    def chords_of(sel):
        base2 = dict(base, chords=[(s, n, (p,)) for s, n, p, t in sel])
        return band.parts(base2)[0]["chord"]

    if not notes:
        p = {"chord": [[] for _ in range(4)], "bass": [], "melody": []}
        how = "no notes, drums only"
    elif len(tracks) <= 1:
        p, _ = band.parts(dict(base, chords=[(s, n, (p,)) for s, n, p, _ in notes]))
        how = "one track, split by pitch"
    else:
        lo, hi = tracks[0], tracks[-1]
        bass = [(s * step, (s + n) * step, p) for s, n, p, t in notes if t == lo]
        mel = [(s * step, (s + n) * step, p) for s, n, p, t in notes if t == hi]
        rest = [x for x in notes if x[3] not in (lo, hi)] or [x for x in notes]
        p = {"chord": chords_of(rest), "bass": _lowest(bass), "melody": _highest(mel)}
        how = f"{len(tracks)} tracks: bass = track {lo}, melody = track {hi}, chord = {'the other tracks' if len(tracks) > 2 else 'both tracks'}"
    drum_steps = song.get("drums") or []
    if drums == "none":
        hits, dh = [], "no drums"
    elif drums == "pattern" or (drums == "auto" and not drum_steps):
        end = max(max((e for _, e, _ in n), default=0) for n in (*p["chord"], p["bass"], p["melody"]))
        bar = step * song["steps_per_beat"] * 4
        hits = [h for h in band.pattern_drums(int(end // bar) + 1, song["bpm"]) if h[0] < end]
        dh = "the plain backbeat (kick 1 and 3, snare 2 and 4, off-beat hats)"
    else:
        hits, dh = [(s * step, k) for s, k in drum_steps], "channel 10 (kick, snare, hat)"
    return band.build_parts(p, hits, 60e6 / song["bpm"]), f"{how}; drums: {dh}"


def _first_bar_tick(path):
    """The tick of the bar of a MIDI file's first note (4/4 assumed if the
    file says nothing before it)."""
    import mido
    mid = mido.MidiFile(path)
    num, den, first = 4, 4, None
    for track in mid.tracks:
        t = 0
        for msg in track:
            t += msg.time
            if msg.type == "time_signature" and (first is None or t <= first):
                num, den = msg.numerator, msg.denominator
            elif msg.type == "note_on" and msg.velocity and (first is None or t < first):
                first = t
    bar = mid.ticks_per_beat * num * 4 // den
    return None if first is None else first // bar * bar


def band_plan_parts(bass=None, chords=None, drums=None, melody=None, counter=None, bars=None, grid=16):
    """The band from separate MIDI files, one per part, exported from one
    project. Bar 1 is the bar of the first note of any of the pitched parts
    (so a part that comes in late stays in place, and a project that starts
    at bar 33 works); the drums file starts at the bar of its own first hit.
    `chords`: every note goes to the chord engine (up to 4 at once); `bass`,
    `melody` and `counter` are single lines: a new note cuts the one
    before (legato playing overlaps them); without a melody
    file the chords' top note is also played as the melody on engine 1.
    `counter`: a second line (a counter-melody) on engine 1's fourth pin.
    `drums`: every note is a drum (GM numbers, any channel). The tempo is
    the first file's. -> (plan, description)."""
    from pemu import band
    files = [("bass", bass), ("chords", chords), ("melody", melody), ("counter", counter), ("drums", drums)]
    files = [(k, f) for k, f in files if f]
    if not files:
        raise ValueError("no part files")
    starts = [_first_bar_tick(f) for k, f in files if k != "drums"]
    origin = min((x for x in starts if x is not None), default=None)
    read = {k: read_midi_band(f, bars, grid, origin=None if k == "drums" else origin,
                              drum_part=(k == "drums")) for k, f in files}
    first = next(iter(read.values()))
    bpm, spb = first["bpm"], first["steps_per_beat"]
    step = arrange.step_us(bpm, spb)
    us = lambda song: [(s * step, (s + n) * step, p) for s, n, p, _ in song["notes"]]
    p = {"chord": [[] for _ in range(4)], "bass": [], "melody": [], "counter": []}
    how = []
    if read.get("chords", {}).get("notes"):
        cs = read["chords"]["notes"]
        split = band.parts({"bpm": bpm, "steps_per_beat": spb, "chords": [(s, n, (q,)) for s, n, q, _ in cs]})[0]
        p["chord"] = split["chord"]
        p["melody"] = split["melody"]
        how.append(f"chords: {len(cs)} notes, up to 4 at once")
    if "melody" in read:
        p["melody"] = _mono(us(read["melody"]), max)
        how.append(f"melody: {len(read['melody']['notes'])} notes")
    elif p["melody"]:
        how.append("melody = the chords' top note")
    if "counter" in read:
        p["counter"] = _mono(us(read["counter"]), max)
        how.append(f"counter-melody: {len(read['counter']['notes'])} notes")
    if "bass" in read:
        p["bass"] = _mono(us(read["bass"]), min)
        how.append(f"bass: {len(read['bass']['notes'])} notes")
    hits = [(s * step, k) for s, k in read["drums"]["drums"]] if "drums" in read else []
    how.append(f"drums from the drums file ({len(hits)} hits)" if "drums" in read else "no drums")
    for k, song in read.items():
        if song["bpm"] != bpm and k != "drums":
            how.append(f"warning: the {k} file's tempo {song['bpm']} differs, {bpm} used")
    return band.build_parts(p, hits, 60e6 / bpm), "; ".join(how)


def _mono(notes, pick):
    """One instrument's line, played legato by hand: a new note cuts the one
    before it (last-note priority), as a monophonic synth does; of notes that
    start together, `pick` (max or min) keeps one."""
    by = {}
    for s0, e, n in notes:
        by.setdefault(s0, []).append((e, n))
    starts = sorted(by)
    out = []
    for i, s0 in enumerate(starts):
        n = pick(x[1] for x in by[s0])
        e = max(x[0] for x in by[s0] if x[1] == n)
        if i + 1 < len(starts):
            e = min(e, starts[i + 1])
        out.append((s0, e, n))
    return out


def _highest(notes):
    """Cut overlapping notes so the line is one voice (the highest wins)."""
    return _line(notes, max)


def _lowest(notes):
    return _line(notes, min)


def _line(notes, pick):
    cuts = sorted({t for s, e, _ in notes for t in (s, e)})
    out = []
    for a, b in zip(cuts, cuts[1:]):
        sounding = [n for s, e, n in notes if s <= a < e]
        if not sounding:
            continue
        n = pick(sounding)
        if out and out[-1][2] == n and out[-1][1] == a and not any(s == a and nn == n for s, e, nn in notes):
            out[-1] = (out[-1][0], b, n)
        else:
            out.append((a, b, n))
    return out


def band_main(a, bars, mid_song=None):
    import asyncio as _asyncio
    from pemu import band
    if a.chord_part or a.bass_part or a.drum_part or a.melody_part or a.counter_part:
        plan, how = band_plan_parts(a.bass_part, a.chord_part, a.drum_part, a.melody_part, a.counter_part,
                                    bars, a.grid or 16)
        return band_run(a, plan, how, "the band parts")
    if a.midi and not a.render:
        song = read_midi_band(a.midi, bars, a.grid or 4)
        what = os.path.basename(a.midi)
    else:
        song = getattr(songs, a.render)
        what = song["title"]
    plan, how = band_plan(song, a.drums)
    return band_run(a, plan, how, what)


def band_run(a, plan, how, what):
    import asyncio as _asyncio
    from pemu import band
    w0, w1, w2 = plan["chord"][0], plan["line"][0], plan["drums"][0]
    secs = plan["end_us"] / 1e6
    print(f"{what}: {how}")
    print(f"engine 0 (chord): {len(w0)} words, engine 1 (bass + melody): {len(w1)} words, "
          f"engine 2 (drums): {len(w2)} words ({len(plan['drums'][1])} hits, {len(plan['drums'][2])} dropped); "
          f"{(len(w0) + len(w1)) * 2 / secs:.0f} bytes a second to stream, over {secs:.1f} s")
    print(f"the host must refill the packet RAM at least every {band.refill_deadline_us(plan) / 1000:.0f} ms")
    if a.wav:
        st = {}
        log, t0 = _asyncio.run(band.play(plan, plan["end_us"], stats=st))
        print(f"host model: acts every {band.HOST_PERIOD / 1000:g} ms + up to {band.HOST_JITTER / 1000:g} ms late; "
              f"fewest words left in a ring: {min(st['min_words_left'])}")
        ok, report = band.check(plan, log, t0)
        for line in report:
            print(line)
        write_wav(a.wav, band.signal(log, plan["end_us"]), 1)
        print(f"{a.wav}: {plan['end_us'] / 1e6:.1f} s from the model's pins (10 pins through the band's mixer, docs/band.md), as planned: {ok}")
        return 0 if ok else 1
    return 0



def dac_main(a):
    """--dac: the sound card's stream and its preview."""
    from pemu import dac
    if a.midi:
        perf, what = dac.performance(a.midi), os.path.basename(a.midi)
    else:
        song = getattr(songs, a.render)
        key = [k for k, v in songs.SONGS.items() if v is song]
        mid = os.path.join(os.path.dirname(os.path.abspath(__file__)), "songs",
                           (key[0] if key else "-") + ".mid")
        perf = dac.performance(mid) if os.path.exists(mid) else dac.song_performance(song)
        what = song["title"]
    clkdiv = dac.CLKDIV if a.clkdiv is None else a.clkdiv
    words, x, rate = dac.render(perf, clkdiv)
    print(f"{what}: {len(perf)} notes, all of them mixed; {len(words)} words "
          f"({len(words) * 2 / 1e6:.2f} MB) at {rate / 1e3:.2f} kbit/s (CLKDIV {clkdiv}), "
          f"{dac.bytes_per_second(clkdiv):.0f} bytes a second")
    if a.pdm:
        with open(a.pdm, "wb") as f:
            f.write(b"".join(w.to_bytes(2, "big") for w in words))
        print(f"{a.pdm}: the stream, for Pemu.dac_play")
    if a.wav:
        write_wav_44k(a.wav, dac.rc_preview(words, clkdiv))
        print(f"{a.wav}: the pin through R = {dac.R_OHM} Ohm, C = {dac.C_FARAD * 1e9:g} nF, "
              f"{dac.snr_db(words, x, clkdiv):.1f} dB signal to noise in 20 Hz-10 kHz")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("midi", nargs="?", help="a MIDI file")
    ap.add_argument("--bars", default=None, help="bar range, e.g. 1-16 (bar 1 = the first note's)")
    ap.add_argument("--grid", type=int, default=None, help="quantise to this many steps a beat (default 4; 16 for --band part files)")
    ap.add_argument("--voices", type=int, default=1, help="1 (music box), 2 (v4) or 3 (v5)")
    ap.add_argument("--arp", action="store_true",
                    help="arpeggiate the chord notes that do not get a voice of their own "
                         "(the default holds one steady note per voice and drops the rest)")
    ap.add_argument("--arp-ms", type=float, default=20, help="arpeggio step (ms), with --arp")
    ap.add_argument("--dac", action="store_true",
                    help="the sound card: mix every note on the host, play it as a 1-bit "
                         "stream (dac.pasm); with --wav, the preview after the RC filter")
    ap.add_argument("--pdm", help="with --dac: also write the stream words (big-endian 16-bit) "
                                  "to this file, for the demo board (Pemu.dac_play)")
    ap.add_argument("--clkdiv", type=int, default=None,
                    help="with --dac: dac.pasm's CLKDIV (default 63: 781.25 kbit/s at 50 MHz)")
    ap.add_argument("--band", action="store_true",
                    help="the band (v5, three engines): chord, bass + melody and drums; "
                         "with --wav, the preview rendered from the model's pins")
    ap.add_argument("--drums", choices=("auto", "pattern", "none"), default="auto",
                    help="with --band: drums from channel 10 (auto; a plain backbeat if the file has "
                         "none), always the backbeat, or none")
    for part in ("chord", "bass", "drum", "melody", "counter"):
        ap.add_argument(f"--{part}-part", metavar="FILE",
                        help=f"with --band: the {part} part as a MIDI file of its own (one file per part, "
                             "exported from one project); replaces the single MIDI file")
    ap.add_argument("--module", help="print a sw/pemu/songs.py entry with this name")
    ap.add_argument("--title", default="Untitled")
    ap.add_argument("--render", help="a song in sw/pemu/songs.py to render (e.g. GUT_GENUG), "
                    "ODE_TO_JOY (the music box demo), or - for the MIDI file given")
    ap.add_argument("--wav", help="where to write the rendered WAV")
    ap.add_argument("--reference", action="store_true",
                    help="render the MIDI file's notes as ideal square waves instead")
    a = ap.parse_args(argv)
    bars = tuple(int(x) for x in a.bars.split("-")) if a.bars else None
    arp_us = round(a.arp_ms * 1000)

    if a.reference:
        song = read_midi(a.midi, bars, a.grid or 4)
        end = max(e for _, e, _ in song["raw"]) + 0.05
        write_wav(a.wav, reference_signal(song["raw"], end))
        print(f"{a.wav}: {len(song['raw'])} notes, {end:.1f} s, ideal square waves")
        return 0
    if a.dac:
        return dac_main(a)
    if a.band:
        if not (a.midi or a.render or a.chord_part or a.bass_part or a.drum_part or a.melody_part
                or a.counter_part):
            ap.error("--band needs a MIDI file, part files (--chord-part ...) or --render")
        return band_main(a, bars)
    if a.render == "ODE_TO_JOY":                  # the original music box demo
        words = music.song_words(music.ODE_TO_JOY)
        end = sum(s for _, s in music.ODE_TO_JOY) * 250_000 + 50_000
        logs = [(asyncio.run(_music_box(words, 0.25, end)), [music.SPEAKER_PIN])]
        write_wav(a.wav, mix(logs, end))
        print(f"{a.wav}: {end / 1e6:.1f} s from the model's pins")
        return 0
    if a.render:
        if a.render == "-":                         # straight from the MIDI file
            song = read_midi(a.midi, bars, a.grid or 4)
            song["chords"] = [(s, n, (p,)) for s, n, p in song["notes"]]
        else:
            song = getattr(songs, a.render)
        logs, end, tk = model_logs(song, a.voices, arp_us, a.arp)
        ok = True
        if a.voices > 1:
            events = song_events(song, a.voices, arp_us, a.arp)
            for log, pins in logs:
                for p in pins:
                    v = music.VOICE_PINS.index(p)
                    want = [music.half_period_x(n, tk * 1e-6)
                            for _, vv, n in events if vv == v and n is not None]
                    got = decode(log, p)
                    ok &= got == want
                    print(f"voice {v} (pin {p}): {len(got)} notes, as scheduled: {got == want}")
        else:
            words, _, sub = music_box_words(song)
            got = decode(logs[0][0], music.SPEAKER_PIN)
            want = [w & music.X_MAX for w in words if w & music.X_MAX]
            ok = got == want
            print(f"music box: {len(words)} words ({'melody and chords' if sub > 1 else 'melody'}"
                  f"), {len(got)} notes played, as in the packet RAM: {ok}")
        write_wav(a.wav, mix(logs, end), tk)
        print(f"{a.wav}: {end * tk / 1e6:.1f} s from the model's pins, {tk} us ticks")
        return 0 if ok else 1
    if not a.midi:
        ap.error("give a MIDI file, or --render")
    song = read_midi(a.midi, bars, a.grid or 4)
    if a.module:
        song["tick_us"] = round(arrange.tick_for(song["notes"]) * 1e6)
        print(module_entry(a.module, a.title, song, os.path.basename(a.midi)))
        return 0
    song["chords"] = [(s, n, (p,)) for s, n, p in song["notes"]]
    tk = song_tick_us(song)
    print(f"# tone ticks: {tk} us (CLKDIV {50 * tk - 1})")
    if a.voices == 1:
        words, step_s, sub = music_box_words(song)
        print(f"# music box: {len(words)} packet RAM words (128 at most), "
              f"{'melody and chords interleaved' if sub > 1 else 'melody only'}; "
              f"conductor step CRC {music.step_crc(step_s)}")
        print(", ".join(f"{w:#06x}" for w in words))
        return 0
    events = song_events(song, a.voices, arp_us, a.arp)
    print(f"# {a.voices} voices, host-driven: {len(events)} writes (time us, voice, word)")
    for t, v, note in events:
        print(t, v, f"{music.word(note, 1, tk * 1e-6):#06x}",
              "rest" if note is None else music.note_name(note))
    return 0


if __name__ == "__main__":
    sys.exit(main())
