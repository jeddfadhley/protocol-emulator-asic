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
from .model import A_DMA0_COUNT, A_PIN_OE, A_RAM_ADDR, A_RAM_DATA
from .scenarios import program

CHORD_PINS, LINE_PINS = (0, 1, 2, 3), (4, 5, 6, 7)   # engine 0 / engine 1 (melody 4 and 7, bass 5, counter-melody 6)
KICK_PIN, NOISE_PIN = 8, 9                           # uo_out[0], uo_out[1]: always driven
ALL_PINS = tuple(range(10))
MIN_STRETCH, MAX_STRETCH = 3, 4095 + 3               # ticks a word can last
GAP_UNIT = 1027                                      # drums: ticks per gap unit
# ticks from a drums word's pull to the next pull (measured on the model,
# checked by sw/tests/test_band.py): rest, kick, snare, hat
DRUM_TICKS = {0: 5, 1: 150_722, 2: 131_939, 3: 34_760}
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

# Master volume for the tonal parts (chord, bass, melody, counter), 0 to 1.
# 1 leaves the envelope as written. Below 1 each pulse is narrowed so its
# fundamental drops by that factor: duty d becomes asin(VOLUME * sin(pi d)) / pi.
# The drums are fixed programs on engine 2 and do not change.
VOLUME = 1.0


def duty_at(kind, t_ms):
    attack, d0, tau, d1 = ENVELOPES[kind]
    if t_ms < attack:
        d = 0.10 + (d0 - 0.10) * t_ms / attack
    else:
        d = d1 + (d0 - d1) * math.exp(-(t_ms - attack) / tau)
    if VOLUME >= 1:
        return d
    return math.asin(max(VOLUME, 0.0) * math.sin(math.pi * d)) / math.pi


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
    playing is dropped (the kick takes 151 ms, the snare 132 ms)."""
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
    w0, w1 = lockstep(w0, w1)
    w2, played, dropped = drum_words(hits)
    end = max(max((e for _, e, _ in n), default=0) for n in (*p["chord"], p["bass"], p["melody"], p.get("counter", [])))
    end = max([end] + [t + DRUM_TICKS[k] for t, k in played])
    return {"chord": (w0, s0), "line": (w1, s1), "drums": (w2, played, dropped),
            "end_us": int(end) + 100_000, "parts": p}


# ----- streaming: two rings in one packet RAM -----
#
# Engines 0 and 1 both read the whole 1,024-word packet RAM as a ring
# (DMAn_ADDR + DMAn_COUNT 0x7FF: the channel never stops, ADDR wraps at
# 1,024). Channel 0 starts at word 0 and channel 1 at word 512, so the two
# read heads stay half a ring apart. That only holds if both streams use
# words at the same rate, so `lockstep` splits stretches (one word of X + 3
# ticks becomes two words with the same pins, so the pins do not change) in
# whichever stream falls behind. Then every RAM word is read in turn by one
# channel and, about 512 words later, by the other, and the host refills it
# in between: it has about 512 words of play time (110 ms or more for Smooth
# Grooves) to do it, instead of the 4-word FIFO's 0.3 ms. The drums need no
# RAM: their words go straight into engine 2's TX FIFO (4 words of at least
# 35 ms each). See docs/band.md.

RING, HALF_RING = 1024, 512
LOCK_SLACK = 32              # the streams' word counts never differ by more than this (+ a few)
SILENCE = MAX_STRETCH - MIN_STRETCH   # the word after a stream's end: all pins low, 4,098 ticks
LINK_US_PER_WORD = 20        # the Basys 3 bridge: 1 Mbaud, 2 bytes a word


def _times(words):
    """word start times (ticks), and the end of the last word."""
    out, t = [], 0
    for w in words:
        out.append(t)
        t += (w & 0xFFF) + MIN_STRETCH
    return out, t


def lockstep(w0, w1, slack=LOCK_SLACK):
    """Split stretches so that at every moment the two streams have played
    the same number of words, within `slack` (+ a few where a stretch is too
    short to split). Both streams end at the same time with silence. The pins
    play exactly as before; only the word boundaries move."""
    ws = [list(w0), list(w1)]
    ends = [_times(w)[1] for w in ws]
    end = max(ends)
    for k in (0, 1):                 # pad the shorter one with silence to the same end
        gap = end - ends[k]
        while gap > 0:
            n = min(gap, MAX_STRETCH)
            if gap - n and gap - n < MIN_STRETCH:
                n = gap - MIN_STRETCH
            ws[k].append(n - MIN_STRETCH)
            gap -= n
    # each stream: [start, mask, ticks]
    src = []
    for w in ws:
        t, lst = 0, []
        for x in w:
            n = (x & 0xFFF) + MIN_STRETCH
            lst.append([t, x >> 12, n])
            t += n
        src.append(lst)
    out = [[], []]
    idx = [0, 0]
    while idx[0] < len(src[0]) or idx[1] < len(src[1]):
        if idx[1] >= len(src[1]) or (idx[0] < len(src[0]) and src[0][idx[0]][0] <= src[1][idx[1]][0]):
            s = 0
        else:
            s = 1
        word = src[s][idx[s]]
        out[s].append(word)
        idx[s] += 1
        o, t = 1 - s, word[0]
        if len(out[s]) - len(out[o]) > slack and out[o]:
            # split the other stream's current word at (about) t
            cur = out[o][-1]
            lo, hi = cur[0] + MIN_STRETCH, cur[0] + cur[2] - MIN_STRETCH
            if lo <= hi:
                at = min(max(t, lo), hi)
                cur[2], rest = at - cur[0], cur[0] + cur[2] - at
                out[o].append([at, cur[1], rest])
    return tuple([m << 12 | (n - MIN_STRETCH) for _, m, n in o_] for o_ in out)


def lock_drift(w0, w1):
    """The largest difference of the two streams' word counts at any moment."""
    t0, t1 = _times(w0)[0], _times(w1)[0]
    ev = sorted([(t, 0) for t in t0] + [(t, 1) for t in t1])
    c, worst = [0, 0], 0
    for t, s in ev:
        c[s] += 1
        worst = max(worst, abs(c[0] - c[1]))
    return worst


def refill_deadline_us(plan):
    """How long the host may leave the RAM alone at the busiest moment: the
    shortest play time of the words a channel has buffered right after a
    refill (half a ring, less the lockstep drift and the FIFO)."""
    w0, w1 = plan["chord"][0], plan["line"][0]
    ahead = HALF_RING - lock_drift(w0, w1) - 5
    best = float("inf")
    for w in (w0, w1):
        t, _ = _times(w)
        for k in range(len(t) - ahead):
            best = min(best, t[k + ahead] - t[k])
    return best


# ----- running it on the model -----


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


# The host's latency model: it acts once every HOST_PERIOD us, each time a
# random 0 to HOST_JITTER us late (a PC behind a USB serial adapter: 1 ms USB
# frames plus the operating system's jitter), and every RAM word it writes
# takes LINK_US_PER_WORD on the link.
HOST_PERIOD, HOST_JITTER, HOST_SEED = 2_000, 3_000, 1


async def play(plan, end_us, clkdiv=0, period=HOST_PERIOD, jitter=HOST_JITTER, seed=HOST_SEED, stats=None):
    """Run the band on the model for `end_us` ticks, the host acting only
    every `period` us plus up to `jitter` us (seeded, so a render is
    repeatable). Engines 0 and 1 read two rings in the packet RAM (above);
    the host reads where each channel is and refills the words both channels
    have finished with. Engine 2's words go into its TX FIFO, topped up at
    each visit. `stats`, if a dict, gets the smallest number of words a
    channel had left (written but not yet read) at any visit. -> (PinLog,
    clock the engines started)."""
    import random
    from .model import A_DMA0_ADDR
    rng = random.Random(seed)
    b = ModelBench()
    log = b.monitor(PinLog())
    await b.write(A_PIN_OE, 0xFF)
    for e, name in enumerate(("edges", "edges", "drums")):
        await b.setup(e, program(name), 0, configs(clkdiv)[e])
    streams = (plan["chord"][0], plan["line"][0])
    base = (0, HALF_RING)

    def word(e, k):
        return streams[e][k] if k < len(streams[e]) else SILENCE
    written = [HALF_RING, HALF_RING]       # words of each stream in the RAM so far
    for e in (0, 1):
        await b.ram_write(base[e], [word(e, k) for k in range(HALF_RING)])
        await b.dma_wide(e, base[e], 0x7FF)
    dw = plan["drums"][0]
    sent = 0
    while sent < min(4, len(dw)):
        await b.push(2, dw[sent])
        sent += 1
    await b.start(7)
    t0 = b.cycles
    done = [0, 0]                          # words each channel has read from the RAM
    low = [HALF_RING, HALF_RING]
    stopped = False
    nxt = t0
    while b.cycles - t0 < end_us:
        nxt += period
        wake = nxt + rng.randrange(jitter + 1) if jitter else nxt
        if wake > b.cycles:
            await b.run(min(wake, t0 + end_us) - b.cycles)
        if b.cycles - t0 >= end_us:
            break
        if stopped:
            continue
        for e in (0, 1):
            a = await b.read(A_DMA0_ADDR + 2 * e, pop=False) & (RING - 1)
            done[e] += (a - base[e] - done[e]) % RING
            low[e] = min(low[e], written[e] - done[e])
        if min(done[e] - len(streams[e]) for e in (0, 1)) > 8:
            for e in (0, 1):              # both streams are into their silence: stop the rings
                await b.write(A_DMA0_COUNT + 2 * e, 0)
            stopped = True
            continue
        for e in (0, 1):
            # word k of stream e lives at base + k (mod 1024); the word there
            # before it is the other stream's word k - 512, which must be read
            limit = done[1 - e] + HALF_RING
            if written[e] < limit:
                k0 = written[e]
                await b.write(A_RAM_ADDR, (base[e] + k0) % RING)
                for k in range(k0, limit):      # (RAM_ADDR wraps at 1,024 by itself)
                    await b.write(A_RAM_DATA, word(e, k))
                    await b.run(LINK_US_PER_WORD - 1)
                written[e] = limit
        if sent < len(dw):
            level = (await b.status(2)) >> 5 & 7
            while level < 4 and sent < len(dw):
                await b.push(2, dw[sent])
                sent += 1
                level += 1
    if stats is not None:
        stats["min_words_left"] = low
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


# ----- live on a board, over the Basys 3's serial link (python3 -m pemu.fpga band) -----
#
# The same two rings as `play`, but the host is a real PC behind a USB
# serial link: it wakes every `poll_s`, reads where both channels are (one
# 3-word read: DMA0_ADDR, DMA0_COUNT, DMA1_ADDR), writes what both have
# finished with as one RAM_ADDR write plus RAM_DATA bursts, and tops up the
# drum FIFO (one STATUS read). Writes are posted (no waiting for the reply),
# so a visit costs two USB round trips. The words are timed by the chip; the
# host only has to come back within the refill deadline (refill_deadline_us,
# 168 ms for Smooth Grooves' busiest moment).

LINK_BURST = 256             # RAM_DATA words per SPI transaction (513 bytes, under fpga.MAX_CHUNK)


def link_budget(plan, baud=1_000_000, window_us=50_000):
    """What streaming the plan costs on the link: -> dict(avg, peak bytes a
    second (payload: 2 bytes a word, both rings), share of the link at the
    peak, the refill deadline in us)."""
    w0, w1 = plan["chord"][0], plan["line"][0]
    t0, end0 = _times(w0)
    t1, _ = _times(w1)
    times = sorted(t0 + t1)
    peak, j = 0, 0
    for i, t in enumerate(times):
        while times[j] < t - window_us:
            j += 1
        peak = max(peak, i - j + 1)
    avg = 2 * len(times) / (end0 / 1e6)
    peak = 2 * peak / (window_us / 1e6)
    line = baud / 10
    return {"avg": avg, "peak": peak, "peak_share": peak / line,
            "deadline_us": refill_deadline_us(plan)}


def wiring_text():
    return "\n".join([
        "Wiring (Basys 3; every pin through its own resistor, 1-10 kOhm, never two pins joined directly):",
        "  chord  : Chronium pins 0 1 2 3 -> Pmod JA1 JA2 JA3 JA4",
        "  melody : pins 4 and 7          -> JA7 and JA10",
        "  bass   : pin 5                 -> JA8",
        "  counter: pin 6                 -> JA9",
        "  kick   : pin 8                 -> JB1",
        "  noise  : pin 9 (snare, hat)    -> JB2",
        "  the ten resistors' far ends join; join -> aux tip (and ring); GND (JA5 or JA11) -> aux sleeve",
        "  amp volume at zero to start; Ctrl-C stops (all pins low)",
    ])


def play_link(link, plan, clkdiv=49, poll_s=0.01, out=None, should_stop=None):
    """Play the plan on a board through an fpga.SerialLink (reset first).
    -> dict(min_words_left: [chord, line] fewest words a ring had left at a
    visit, underruns, visits, longest_gap_us between visits, interrupted)."""
    import sys
    import time
    from .host import setup_writes, start_writes
    from .model import A_BANK, A_CTRL, A_CTRL2, A_DMA0_ADDR, A_PIN_CLR, R_FIFO, R_STATUS, engine_base
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "board"))
    import pemu_board
    out = out or sys.stdout
    chip = pemu_board.Pemu(link)
    sleep = getattr(link.ser, "sleep", None) or time.sleep
    clock = link.clock
    drum_fifo = engine_base(2) + R_FIFO
    drum_status = engine_base(2) + R_STATUS

    def stop_all():
        chip.write(A_CTRL, 0)
        chip.write(A_CTRL2, 0)
        chip.write(A_BANK, 0)
        for e in (0, 1):
            chip.write(A_DMA0_COUNT + 2 * e, 0)
        chip.write(A_PIN_CLR, (1 << 10) - 1)      # engines stopped: the pins hold PIN_OUT, now 0

    low = [HALF_RING, HALF_RING]
    st = {"underruns": 0, "visits": 0, "longest_gap_us": 0, "interrupted": False}
    try:
        chip.write(A_CTRL, 0)
        chip.write(A_CTRL2, 0)
        chip.write(A_PIN_CLR, (1 << 10) - 1)
        chip.write(A_PIN_OE, 0xFF)
        for e, name in enumerate(("edges", "edges", "drums")):
            for a, v in setup_writes(e, program(name), 0, configs(clkdiv)[e]):
                chip.write(a, v)
        streams = (plan["chord"][0], plan["line"][0])
        base = (0, HALF_RING)

        def word(e, k):
            return streams[e][k] if k < len(streams[e]) else SILENCE

        def ram_put(e, k0, k1):
            """Words k0..k1-1 of stream e into their slots (RAM_ADDR wraps at 1,024)."""
            chip.write(A_RAM_ADDR, (base[e] + k0) % RING)
            for i in range(k0, k1, LINK_BURST):
                chip.write(A_RAM_DATA, *[word(e, k) for k in range(i, min(i + LINK_BURST, k1))])

        written = [HALF_RING, HALF_RING]
        for e in (0, 1):
            ram_put(e, 0, HALF_RING)
            chip.write(A_DMA0_ADDR + 2 * e, base[e])
            chip.write(A_DMA0_COUNT + 2 * e, 0x7FF)
        dw = plan["drums"][0]
        sent = min(4, len(dw))
        if sent:
            chip.write(A_BANK, 1)
            chip.write(drum_fifo, *dw[:sent])
            chip.write(A_BANK, 0)
        for a, v in start_writes(7):
            chip.write(a, v)
        start = clock()
        done = [0, 0]
        end_s = plan["end_us"] / 1e6
        last = start
        while True:
            sleep(poll_s)
            a0, _, a1 = chip.read(A_DMA0_ADDR, 3)
            now = clock()
            st["visits"] += 1
            st["longest_gap_us"] = max(st["longest_gap_us"], round((now - last) * 1e6))
            last = now
            for e, a in ((0, a0), (1, a1)):
                done[e] += ((a & (RING - 1)) - base[e] - done[e]) % RING
                left = written[e] - done[e]
                low[e] = min(low[e], left)
                if left <= 4 and done[e] < len(streams[e]):
                    st["underruns"] += 1
            for e in (0, 1):
                limit = done[1 - e] + HALF_RING
                if written[e] < limit:
                    ram_put(e, written[e], limit)
                    written[e] = limit
            if sent < len(dw):
                chip.write(A_BANK, 1)
                level = chip.read(drum_status) >> 5 & 7
                if level < 4:
                    chip.write(drum_fifo, *dw[sent:sent + 4 - level])
                    sent = min(len(dw), sent + 4 - level)
                chip.write(A_BANK, 0)
            rings_done = min(done[e] - len(streams[e]) for e in (0, 1)) > 8
            if (rings_done and sent >= len(dw) and now - start > end_s) or (should_stop and should_stop()):
                break
        stop_all()
        link._drain()
    except KeyboardInterrupt:
        st["interrupted"] = True
        # a write may have been cut off half way: get the bridge back, then
        # silence everything (reset, then drive pins 0-7 low)
        try:
            sleep(0.1)                  # let the replies in flight arrive
        except KeyboardInterrupt:
            pass
        link._pending, link._out = 0, bytearray()
        link._sync()
        link.reset()
        chip.write(A_PIN_CLR, (1 << 10) - 1)
        chip.write(A_PIN_OE, 0xFF)
        link._drain()
    st["min_words_left"] = low
    return st
