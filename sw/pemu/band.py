"""The PEMU band: three engines playing together (v5).

    engine 0  `edges`   the chord: up to 4 notes at once, one pin each
    engine 1  `edges`   the bass and the melody (a pin each, doubled)
    engine 2  `drums`   a kick (a falling pitch) and snare/hat noise

`edges` is a pin player: each word is a stretch of a pattern of 4 pin
levels. The host merges every voice's square-wave edges into such words
(`edge_words`), so every pin holds its own steady note and there is no
arpeggio: the pins are mixed by resistors, as in docs/fpga.md. The per-voice
pulse width gives the volume envelope (attack and decay); the melody gets a
vibrato. `drums` runs by itself from one word per hit. All data comes from
the packet RAM by DMA (`play`). See docs/band.md.
"""

import math
import os

from . import arrange, music
from .bench import ModelBench
from .host import EngineConfig
from .model import A_DMA0_COUNT, A_PIN_OE
from .scenarios import program

CHORD_PINS, LINE_PINS = (0, 1, 2, 3), (4, 5, 6, 7)   # engine 0 / engine 1 (melody 4 and 7, bass 5, counter-melody 6)
KICK_PIN, NOISE_PIN = 8, 9                           # uo_out[0], uo_out[1]: always driven
ALL_PINS = tuple(range(10))
MIN_STRETCH, MAX_STRETCH = 3, 4095 + 3               # ticks a word can last
GAP_UNIT = 1027                                      # drums: ticks per gap unit
# ticks from a drums word's pull to the next pull (measured on the model,
# checked by sw/tests/test_band.py): rest, kick, snare, hat
DRUM_TICKS = {0: 5, 1: 147_443, 2: 131_939, 3: 34_760}
KICK, SNARE, HAT = 1, 2, 3
RELEASE_US = 3_000                                   # silence at the end of a note (repeated notes stay apart)

# envelope: pulse width (duty) as a share of the period. Full volume is 50%.
# The loudness of a pulse's fundamental goes as sin(pi * duty): 50% is full,
# 25% is -3 dB, 14% is -8 dB. So the chord decays like a plucked string
# (about 8 dB over a second), the bass and melody less (5 and 4 dB). A
# narrower pulse is also brighter; the 5 kHz low-pass of the mix (MIX_RC)
# keeps that from turning into buzz.
ENVELOPES = {            # (attack ms, start duty, decay tau ms, end duty)
    "chord": (6, 0.50, 380, 0.14),
    "bass": (4, 0.50, 500, 0.20),
    "melody": (8, 0.50, 800, 0.24),
    "counter": (8, 0.50, 800, 0.24),
}
VIBRATO = (5.5, 17.5, 160)    # melody notes: Hz, depth in cents, start delay in ms


# ----- one voice: notes -> edges -----

def duty_at(kind, t_ms):
    attack, d0, tau, d1 = ENVELOPES[kind]
    if t_ms < attack:
        return 0.10 + (d0 - 0.10) * t_ms / attack
    return d1 + (d0 - d1) * math.exp(-(t_ms - attack) / tau)


def voice_edges(notes, kind):
    """[(start us, end us, MIDI note)] -> [(time us, level)]: square waves
    with the envelope's pulse width, a vibrato on the melody."""
    out = []
    for s, e, n in notes:
        end = e - RELEASE_US
        if end <= s:
            end = s + (e - s) // 2
        f0 = music.frequency(n)
        t = float(s)
        while t < end:
            ms = (t - s) / 1000
            f = f0
            if kind == "melody" and ms > VIBRATO[2]:
                f *= 2 ** (VIBRATO[1] / 1200 * math.sin(2 * math.pi * VIBRATO[0] * (ms - VIBRATO[2]) / 1000))
            period = 1e6 / f
            high = duty_at(kind, ms) * period
            out.append((round(t), 1))
            t += high
            out.append((round(t), 0))
            t += period - high
        if not out or out[-1][1]:
            out.append((round(end), 0))
    return out


def edge_words(voices):
    """voices: one edge list [(time us, level)] per pin. -> (words, states):
    the `edges` words, and [(time, mask)] where the pins change. An edge
    less than MIN_STRETCH after the last change is moved later; edges at the
    same time share one change."""
    ev = sorted((t, i, lv) for i, edges in enumerate(voices) for t, lv in edges)
    states, mask = [], 0
    for t, i, lv in ev:
        new = mask | 1 << i if lv else mask & ~(1 << i)
        if states and t < states[-1][0] + MIN_STRETCH and t != states[-1][0]:
            t = states[-1][0] + MIN_STRETCH
        if states and t == states[-1][0]:
            states[-1] = (t, new)
        elif new != mask:
            states.append((t, new))
        mask = new
    if not states or states[0][0] > 0:
        states.insert(0, (0, 0))
    words = []
    for k, (t, m) in enumerate(states):
        span = states[k + 1][0] - t if k + 1 < len(states) else MIN_STRETCH
        while span > 0:
            n = min(span, MAX_STRETCH)
            if span - n and span - n < MIN_STRETCH:
                n = span - MIN_STRETCH
            words.append(m << 12 | (n - MIN_STRETCH))
            span -= n
    return words, states


# ----- a song's notes -> the three parts -----

def slots(prev, notes, n):
    """Pin slot for each note: a note that goes on keeps its pin."""
    cur, free = {}, [i for i in range(n)]
    for p in notes:
        if p in prev:
            cur[p] = prev[p]
            free.remove(prev[p])
    for p in notes:
        if p not in cur and free:
            cur[p] = free.pop(0)
    return cur


def parts(song, bars=None):
    """A song (sw/pemu/songs.py) -> {"chord": [[(s, e, note)] x 4], "bass": [...],
    "melody": [...]} in us, plus the step length (us). Notes tie across
    segments when they go on without a new start."""
    step = arrange.step_us(song["bpm"], song["steps_per_beat"])
    segs = arrange.segments(arrange.song_notes(song))
    chord = [[] for _ in range(4)]
    bass, melody = [], []
    open_ = {}   # (role, slot) -> [start, pitch]
    prev_slots = {}
    prev_sound = ()

    def note_on(key, t, pitch, onset):
        cur = open_.get(key)
        if cur and cur[1] == pitch and not onset:
            return
        if cur:
            close(key, t)
        open_[key] = [t, pitch]

    def close(key, t):
        s, p = open_.pop(key)
        role, slot = key
        target = {"bass": bass, "melody": melody}.get(role)
        (target if target is not None else chord[slot]).append((s * 1.0, t * 1.0, p))

    for start, length, sounding, onsets in segs:
        t = start * step
        if not sounding:
            for key in list(open_):
                close(key, t)
            prev_slots = {}
            continue
        mel, low = max(sounding), min(sounding)
        want = {("melody", 0): mel}
        if low != mel:
            want[("bass", 0)] = low
        notes = sorted(sounding)
        if len(notes) > 4:
            notes = sorted(p[0] for p in arrange.voice(notes, 4) if p)
        prev_slots = slots(prev_slots, notes, 4)
        for p, k in prev_slots.items():
            want[("chord", k)] = p
        for key in list(open_):
            if key not in want:
                close(key, t)
        for key, p in want.items():
            note_on(key, t, p, p in onsets)
    end = (segs[-1][0] + segs[-1][1]) * step
    for key in list(open_):
        close(key, end)
    return {"chord": chord, "bass": bass, "melody": melody}, step


def pattern_drums(bars, bpm, beats=4):
    """A plain backbeat (mine): kick on beats 1 and 3, snare on 2 and 4, the
    hat on every off-beat 8th. [(time us, kind)]."""
    beat = 60e6 / bpm
    out = []
    for b in range(bars * beats):
        t = b * beat
        out.append((t, KICK if b % 4 in (0, 2) else SNARE))
        out.append((t + beat / 2, HAT))
    return out


def drum_words(hits):
    """[(time us, kind)] -> (words, [(start us, kind)] as the chip will play
    them, dropped hits). A hit that arrives while the last one is still
    playing is dropped (the kick takes 148 ms, the snare 132 ms)."""
    words, played, dropped, cur = [], [], [], 0.0
    for t, kind in sorted(hits):
        if t < cur - GAP_UNIT / 2:
            dropped.append((t, kind))
            continue
        units = max(0, round((t - cur) / GAP_UNIT))
        while units > 0x3FFF:
            words.append(0 << 14 | 0x3FFF)
            cur += 0x3FFF * GAP_UNIT + DRUM_TICKS[0]
            units -= 0x3FFF
        words.append(kind << 14 | units)
        cur += units * GAP_UNIT
        played.append((cur, kind))
        cur += DRUM_TICKS[kind]
    return words, played, dropped


def build(song, hits=None):
    """A song (sw/pemu/songs.py) -> the plan `play` runs (see build_parts)."""
    p, step = parts(song)
    end = max(max((e for _, e, _ in n), default=0) for n in (*p["chord"], p["bass"], p["melody"]))
    if hits is None:
        bar = step * song["steps_per_beat"] * 4
        hits = [h for h in pattern_drums(math.ceil(end / bar), song["bpm"]) if h[0] < end]
    return build_parts(p, hits)


def build_parts(p, hits):
    """parts {"chord": [4 note lists], "bass", "melody"} (us) and drum hits
    [(us, kind)] -> {"chord": (words, states), "line": (words, states),
    "drums": (words, played, dropped), "end_us"}."""
    chord_edges = [voice_edges(c, "chord") for c in p["chord"]]
    mel, bas = voice_edges(p["melody"], "melody"), voice_edges(p["bass"], "bass")
    w0, s0 = edge_words(chord_edges)
    # pins 4 and 7: the melody (two pins: louder); 5: the bass; 6: the
    # counter-melody, or the bass again when there is none
    cnt = voice_edges(p["counter"], "counter") if p.get("counter") else bas
    w1, s1 = edge_words([mel, bas, cnt, mel])
    w2, played, dropped = drum_words(hits)
    end = max(max((e for _, e, _ in n), default=0) for n in (*p["chord"], p["bass"], p["melody"], p.get("counter", [])))
    end = max([end] + [t + DRUM_TICKS[k] for t, k in played])
    return {"chord": (w0, s0), "line": (w1, s1), "drums": (w2, played, dropped),
            "end_us": int(end) + 100_000}


# ----- running it on the model -----

RAM_WINDOWS = {0: (0, 256), 1: (256, 256), 2: (512, 512)}   # (start, size) in the packet RAM
HALF = 128


def configs(clkdiv=0):
    kw = dict(clkdiv=clkdiv, autopull=True, pull_thresh=16)
    return [EngineConfig(out_base=0, out_count=4, **kw),
            EngineConfig(out_base=4, out_count=4, **kw),
            EngineConfig(clkdiv=clkdiv, set_base=KICK_PIN, set_count=1, out_base=NOISE_PIN,
                         out_count=1, crc_in=True, crc_poly=0x8005)]


class PinLog:
    """(clock, pins) whenever any band pin changes."""

    def __init__(self, mask=(1 << 10) - 1):
        self.mask, self.t, self.last, self.edges = mask, 0, 0, [(0, 0)]

    def step(self, wires):
        w = wires & self.mask
        if w != self.last:
            self.edges.append((self.t, w))
            self.last = w
        self.t += 1


async def _arm(b, e, addr, n):
    await b.dma_wide(e, addr, n)


async def play(plan, end_us, clkdiv=0, poll=40):
    """Run the band on the model for `end_us` ticks. Engines 0 and 1 are fed
    from two 128-word buffers each, the host topping the next one up;
    engine 2's words sit in the packet RAM from the start. -> (PinLog,
    clock the engines started)."""
    b = ModelBench()
    log = b.monitor(PinLog())
    await b.write(A_PIN_OE, 0xFF)
    for e, name in enumerate(("edges", "edges", "drums")):
        await b.setup(e, program(name), 0, configs(clkdiv)[e])
    streams = {0: plan["chord"][0], 1: plan["line"][0]}
    pos, buf = {}, {}
    for e, words in streams.items():
        base, _ = RAM_WINDOWS[e]
        await b.ram_write(base, words[:2 * HALF])
        pos[e], buf[e] = min(len(words), 2 * HALF), 0
        await _arm(b, e, base, min(len(words), HALF))
    dw = plan["drums"][0]
    assert len(dw) <= RAM_WINDOWS[2][1]
    await b.ram_write(RAM_WINDOWS[2][0], dw)
    await _arm(b, 2, RAM_WINDOWS[2][0], len(dw))
    await b.start(7)
    t0 = b.cycles
    left = {0: len(streams[0]) - min(len(streams[0]), HALF), 1: len(streams[1]) - min(len(streams[1]), HALF)}
    while b.cycles - t0 < end_us:
        for e in (0, 1):
            if left[e] > 0:
                n = await b.read(A_DMA0_COUNT + 2 * e, pop=False) & 0x7FF
                if n == 0:
                    base, _ = RAM_WINDOWS[e]
                    buf[e] ^= 1
                    chunk = min(left[e], HALF)
                    await _arm(b, e, base + buf[e] * HALF, chunk)
                    left[e] -= chunk
                    # refill the half the DMA just finished
                    words = streams[e]
                    nxt = words[pos[e]:pos[e] + HALF]
                    if nxt:
                        await b.ram_write(base + (buf[e] ^ 1) * HALF, nxt)
                        pos[e] += len(nxt)
        await b.run(poll)
    return log, t0


# The mixer (docs/band.md, wiring): one resistor per pin, all joined; the join
# goes to a high-impedance amplifier input and through MIX_C to ground. The
# resistors set the balance: the melody loudest, the bass a little under it,
# the four chord notes together about 6 dB under the melody (so a full chord
# does not drown the tune), and the drums up front. Values in kilohms; the
# levels were measured on Gut Genug's render (reasoning: chord 4 pins of
# 20k, together like one 10k pin since their notes are not in phase).
MIX_KOHM = {0: 20, 1: 20, 2: 20, 3: 20,       # chord
            4: 10, 7: 10,                     # melody (two pins)
            5: 6.8,                           # bass
            6: 12,                            # counter-melody (or the bass again)
            KICK_PIN: 4.7, NOISE_PIN: 3.9}    # kick, snare/hat noise
MIX_C_NF = 33                                  # join to ground: with the resistors in parallel (909 ohms), a 5.3 kHz low-pass


def mix_rc_hz():
    r = 1e3 / sum(1 / k for k in MIX_KOHM.values())
    return 1 / (2 * math.pi * r * MIX_C_NF * 1e-9)


def signal(log, end):
    """The pin log through the mixer above, a sample per clock (1 us): each
    pin weighted by its resistor's conductance, then the join's RC low-pass."""
    import numpy as np
    total = np.zeros(end, dtype=np.float32)
    g = {p: 1 / MIX_KOHM[p] for p in ALL_PINS}
    for p in ALL_PINS:
        sig = np.zeros(end + 1, dtype=np.float32)
        lv, t_prev = 0.0, 0
        for t, w in log.edges:
            if t >= end:
                break
            sig[t_prev:t] = lv
            lv, t_prev = float(w >> p & 1), t
        sig[t_prev:end] = lv
        total += g[p] * sig[:end]
    total /= sum(g.values())
    # the join's one-pole RC low-pass, exact for a 1 us step
    from scipy.signal import lfilter
    a = math.exp(-2 * math.pi * mix_rc_hz() * 1e-6)
    return lfilter([1 - a], [1, -a], total).astype(np.float32)


def group_edges(log, pins, t0):
    """[(clock - t0, mask)] of a pin group's changes."""
    out, last = [], 0
    for t, w in log.edges[1:]:
        if t < t0:
            continue        # (the pins floating high before the start)
        m = sum((w >> p & 1) << i for i, p in enumerate(pins))
        if m != last:
            out.append((t - t0, m))
            last = m
    return out


def check(plan, log, t0):
    """The pins played exactly what was planned: -> (ok, report)."""
    rep, ok = [], True
    for name, pins in (("chord", CHORD_PINS), ("line", LINE_PINS)):
        states = [s for s in plan[name][1] if True]
        want, last = [], 0
        for t, m in states:
            if m != last:
                want.append((t, m))
                last = m
        got = group_edges(log, pins, t0)
        offs = {g[0] - w[0] for g, w in zip(got, want)}
        same = len(got) == len(want) and all(g[1] == w[1] for g, w in zip(got, want)) and len(offs) == 1
        ok &= same
        rep.append(f"{name}: {len(want)} pin changes, as planned: {same}"
                   + (f" (constant offset {offs.pop()} ticks)" if same and offs else ""))
    played = plan["drums"][1]
    kick = [t - t0 for t, w in log.edges if w >> KICK_PIN & 1]
    rep.append(f"drums: {len(played)} hits planned, {len(plan['drums'][2])} dropped")
    return ok, rep
