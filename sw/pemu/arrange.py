"""Arranging a polyphonic song for PEMU's square-wave voices.

A song is a list of notes (start, length, MIDI note), with times in grid
steps (sw/board/midi2pemu.py makes one from a MIDI file; a step is usually
a 16th note). PEMU plays one note per voice, so the song is cut into
segments (a new segment wherever any note starts or stops) and each
segment's notes are shared out between the voices:

By default (`voice()`, no arpeggio) every voice holds one steady note:

- voice 0 plays the melody: the highest note;
- voice 1 plays the bass: the lowest note;
- voices 2.. take the most important of the other chord notes (the root
  is found from the accompaniment, without the melody, when there are at
  least three other notes): the 3rd
  and the 7th of the chord first, then colour notes (9th, 11th, 6th), then
  the root (when the bass is not the root), then the 5th, and last any note
  whose pitch class is already playing (an octave double). Ties go to the
  note closest to what the inner voices played before (smooth voice
  leading: no jumps), then to the higher note. The rest are dropped.

With `arp=True` (`allocate()`, the older 8-bit console way), voice 0 plays
the melody and the rest of the chord is shared out with a fast arpeggio on
the last voice (the notes in turn, lowest first, about 50 times a second).
The arpeggio's switching rate is audible as a buzz, which is why it is no
longer the default.

`actions()` turns the segments into what each voice must do at each
segment's start; `schedule()` turns those into timed host writes (the
host-driven players), and `melody()` into a one-voice song for the music
box, which plays from the packet RAM with no host.
"""

from . import music


def segments(notes):
    """[(start, length, note)] -> [(start, length, sounding notes (sorted
    tuple), notes that start here (frozenset))], covering the whole song
    from step 0 (silent segments have no notes)."""
    cuts = {0}
    for s, n, _ in notes:
        cuts.update((s, s + n))
    cuts = sorted(cuts)
    out = []
    for a, b in zip(cuts, cuts[1:]):
        sounding = tuple(sorted({p for s, n, p in notes if s <= a < s + n}))
        onsets = frozenset(p for s, _, p in notes if s == a)
        if out and not sounding and not out[-1][2]:
            out[-1] = (out[-1][0], b - out[-1][0], (), frozenset())   # merge rests
        else:
            out.append((a, b - a, sounding, onsets))
    return out


def _octave_dup(note, others):
    return any(o != note and (o - note) % 12 == 0 for o in others)


def allocate(sounding, voices):
    """The notes of one segment shared out between `voices` voices: a list
    with one tuple per voice: () silent, (n,) one note, (a, b, ...) an
    arpeggio (lowest first)."""
    notes = sorted(sounding, reverse=True)
    out = [() for _ in range(voices)]
    if not notes:
        return out
    out[0] = (notes[0],)
    rest = notes[1:]
    if voices == 1 or not rest:
        return out
    if voices == 2:
        out[1] = tuple(sorted(rest))
        return out
    while len(rest) > voices - 1:
        dups = [n for n in rest if _octave_dup(n, notes)]
        if not dups:
            break
        drop = max(dups)                 # keep the bass, drop the highest doubling
        rest.remove(drop)
        notes.remove(drop)
    for v in range(1, voices - 1):
        if rest:
            out[v] = (rest.pop(0),)
    out[voices - 1] = tuple(sorted(rest))
    return out


# importance of a chord note by its interval above the chord's root
_IMPORTANCE = {3: 3, 4: 3, 10: 3, 11: 3,            # 3rd, 7th
               1: 2, 2: 2, 5: 2, 6: 2, 8: 2, 9: 2,  # 9th, 11th, b5, 6th/13th
               0: 1.5,                              # the root (if not in the bass)
               7: 1}                                # the 5th


def chord_root(notes):
    """The root of a chord (MIDI notes): the pitch class with the best
    stack of a 3rd (3 points), a 5th (2) and a 7th (1) above it; the bass
    wins ties (half a point), then the lowest pitch class."""
    pcs = {n % 12 for n in notes}
    bass = min(notes) % 12

    def score(r):
        return (3 * ((r + 3) % 12 in pcs or (r + 4) % 12 in pcs) + 2 * ((r + 7) % 12 in pcs)
                + ((r + 10) % 12 in pcs or (r + 11) % 12 in pcs) + 0.5 * (r == bass))
    return max(sorted(pcs), key=lambda r: (score(r), -r))


def voice(sounding, voices, prev=None):
    """The notes of one segment for `voices` voices, one steady note each
    (no arpeggio): [(note,) or ()] per voice. voice 0 the melody (highest),
    voice 1 the bass (lowest), voices 2.. the most important inner notes
    (see the module notes); `prev` is the note each voice played before
    (None: silent), for smooth voice leading."""
    notes = sorted(set(sounding))
    out = [() for _ in range(voices)]
    if not notes:
        return out
    out[0] = (notes[-1],)
    if voices == 1 or len(notes) == 1:
        return out
    out[1] = (notes[0],)
    inner, k = notes[1:-1], voices - 2
    if k <= 0 or not inner:
        return out
    root = chord_root(notes[:-1] if len(notes) > 3 else notes)   # the melody may pass
    taken = {notes[0] % 12, notes[-1] % 12}
    before = [p for p in (prev or [])[2:] if p is not None]
    pick = []
    while len(pick) < k and inner:
        def key(n):
            imp = 0 if n % 12 in taken else _IMPORTANCE[(n - root) % 12]
            dist = min(abs(n - p) for p in before) if before else 0
            return (-imp, dist, -n)
        best = min(inner, key=key)
        pick.append(best)
        inner.remove(best)
        taken.add(best % 12)
    for i, n in enumerate(sorted(pick, reverse=True)):
        out[2 + i] = (n,)
    return out


def dropped(sounding, voices, prev=None):
    """The notes `voice()` leaves out of a segment."""
    kept = {p[0] for p in voice(sounding, voices, prev) if p}
    return sorted(set(sounding) - kept)


def actions(segs, voices, arp=False):
    """Per segment: (length in steps, [action per voice]). An action is None
    (keep playing what it plays), a 1-tuple of notes (play this note; None
    in it is a rest), or a longer tuple (an arpeggio, restarted at its
    first note at the segment's start)."""
    out, now = [], [None] * voices
    for _, length, sounding, onsets in segs:
        acts = []
        if arp:
            parts = allocate(sounding, voices)
        else:
            parts = voice(sounding, voices, [n[0] if n and len(n) == 1 else None for n in now])
        for v, part in enumerate(parts):
            if len(part) > 1:
                acts.append(part)
                now[v] = part
            elif not part:
                acts.append(None if now[v] in (None, (None,)) else (None,))
                now[v] = (None,)
            elif part == now[v] and part[0] not in onsets:
                acts.append(None)           # held on from the last segment
            else:
                acts.append(part)
                now[v] = part
        out.append((length, acts))
    out.append((0, [None if n in (None, (None,)) else (None,) for n in now]))   # silence
    return out


def timed(acts, step_us):
    """Actions -> [(start us, end us, [action per voice])], whole
    microseconds (the board driver gets these ready-made)."""
    out, t = [], 0
    for length, per_voice in acts:
        out.append((round(t * step_us), round((t + length) * step_us), per_voice))
        t += length
    return out


def schedule(parts, arp_us=20_000):
    """Timed actions -> [(time in us, voice, note or None)]: one host write
    each, in order. pemu_board.Pemu.play_parts makes the same writes."""
    out = []
    for t0, t1, per_voice in parts:
        for v, act in enumerate(per_voice):
            if act is None:
                continue
            if len(act) == 1:
                out.append((t0, v, act[0]))
                continue
            k, t = 0, t0
            while t < t1 and (k == 0 or t1 - t >= arp_us // 2):   # no stub at the end
                out.append((t, v, act[k % len(act)]))
                k, t = k + 1, t + arp_us
    out.sort(key=lambda e: (e[0], e[1]))
    return out


def melody(acts, max_steps=16):
    """Voice 0 of 1-voice actions -> [(note or None, steps)] for
    music.song_words (notes longer than 16 steps are split)."""
    out = []
    for length, per_voice in acts:
        if not length:
            continue
        act = per_voice[0]
        if act is None and out:
            note, steps = out.pop()
            length += steps
        else:
            note = None if act is None else act[0]
        while length > max_steps:
            out.append((note, max_steps))
            length -= max_steps
        out.append((note, length))
    return out


def interleaved(segs, sub=2):
    """One voice for the whole chord, for the music box: each step split
    into `sub` notes, alternating the melody with the other chord notes in
    turn (lowest first): melody, low, melody, next... A slow arpeggio,
    since every note costs a packet RAM word. -> [(note or None, substeps)]."""
    out = []
    for _, length, sounding, _ in segs:
        if not sounding:
            if out and out[-1][0] is None:
                out[-1] = (None, out[-1][1] + length * sub)
            else:
                out.append((None, length * sub))
            continue
        top, others = sounding[-1], list(sounding[:-1])
        for i in range(length * sub):
            out.append((top if i % 2 == 0 or not others else others[(i // 2) % len(others)], 1))
    return [(n, s) for n, s0 in out for s in _split(s0)]


def _split(steps, most=16):
    while steps > most:
        yield most
        steps -= most
    yield steps


def music_box(notes, tick_s=1e-6, sub=2):
    """The music box's packet RAM words for `notes` [(start, length, note)]:
    the melody interleaved with the chords (`interleaved`) if that fits in
    the packet RAM, else the melody alone. -> (words, sub): a conductor
    step is 1/sub of a grid step (sub is 1 for the melody alone)."""
    segs = segments(notes)
    if sub > 1:
        tune = interleaved(segs, sub)
        if len(tune) + 1 <= 128:
            return _words(tune, tick_s), sub
    return _words(melody(actions(segs, 1)), tick_s), 1


def _words(tune, tick_s):
    words = [music.word(n, s, tick_s) for n, s in tune] + [0]
    if len(words) > 128:
        raise ValueError("a song is at most 127 notes")
    return words


def song_words(notes, tick_s=1e-6):
    """The melody alone, as music box words."""
    return _words(melody(actions(segments(notes), 1)), tick_s)


def step_us(bpm, steps_per_beat):
    return 60e6 / (bpm * steps_per_beat)


def voice_words(events, tick_s=1e-6):
    """Host writes as `tone` words: [(time us, voice, word)]."""
    return [(t, v, music.word(n, 1, tick_s)) for t, v, n in events]


def tick_for(notes):
    """`tone`'s tick for a song: 1 us (CLKDIV 49, notes from B2) when its
    lowest note allows, else 2 us (CLKDIV 99, notes from B1, still within
    2 cents up to A5)."""
    low = min(p for _, _, p in notes)
    return 1e-6 if music.frequency(low) * 2 * 1e-6 * (music.X_MAX + 4) >= 1 else 2e-6


# ----- songs as stored in sw/pemu/songs.py -----

def song_notes(song):
    """[(start, length, note)] from a song's chords."""
    return [(s, n, p) for s, n, ps in song["chords"] for p in ps]


def song_tick_us(song):
    """`tone`'s tick for the song, in us (CLKDIV = 50 * tick - 1 at 50 MHz)."""
    return round(song.get("tick_us", tick_for(song_notes(song)) * 1e6))


def song_box(song):
    """The music box for a song: (packet RAM words, conductor step in s,
    sub (2: melody and chords interleaved; 1: melody only), tick in us)."""
    tk = song_tick_us(song)
    words, sub = music_box(song_notes(song), tk * 1e-6)
    return words, step_us(song["bpm"], song["steps_per_beat"] * sub) / 1e6, sub, tk


def song_parts(song, voices, arp=False):
    """Timed actions for `voices` host-driven voices (see timed())."""
    acts = actions(segments(song_notes(song)), voices, arp)
    return timed(acts, step_us(song["bpm"], song["steps_per_beat"]))


def song_events(song, voices, arp_us=20_000, arp=False):
    """Host writes for `voices` voices: [(time us, voice, note or None)]."""
    return schedule(song_parts(song, voices, arp), arp_us)
