"""Transcribe a drum loop (a WAV recording) into a General MIDI drum part
for the PEMU band (kick 36, snare 38, hat 42 on channel 10).

    python3 sw/board/drums2midi.py loop.wav --out drums.mid [--bpm 95] [--repeat 2]

How it works:
  1. Onsets: the rise of the short-time level (256-sample hops), at least
     60 ms apart. A hit often shows as two onsets about 70 ms apart (the
     click, then the body); onsets closer than MERGE_S to the one before (and
     within SPAN_S of the first) are one hit, timed by the first. When the click sounds like a snare and the body like a kick,
     both were struck together: the hit is written as a kick and a snare.
  2. Kind, from the spectrum of the 2,048 samples after the hit: a hat has
     almost no energy below 150 Hz, a kick's sound is mostly below 150 Hz
     with a low centroid, and everything in between is a snare or clap.
  3. Grid: the tempo is the one (unless given) that makes the loop a whole
     number of bars and puts the hits closest to 16th notes, with the first
     hit on beat 1. The hits are then quantised to 16ths.
The MIDI file plays the quantised pattern at `--tempo` (default: the
loop's own), `--repeat` times. Only the pattern is kept: the recording's
timing and sounds are not, so the band's drum engine plays it in time
with the song.
"""

import argparse
import os
import wave

import numpy as np

KICK, SNARE, HAT = 36, 38, 42
MERGE_S = 0.10      # onsets this close to the one before are the same hit
SPAN_S = 0.15       # ... as long as the hit is not longer than this (a 16th at 95 bpm is 0.158 s)
NAMES = {KICK: "kick", SNARE: "snare", HAT: "hat"}


def load(path):
    w = wave.open(path)
    rate, n, ch, width = w.getframerate(), w.getnframes(), w.getnchannels(), w.getsampwidth()
    raw = w.readframes(n)
    if width == 2:
        a = np.frombuffer(raw, "<i2").astype(np.float64) / 32768
    elif width == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3)
        a = ((b[:, 0].astype(np.int32) | b[:, 1].astype(np.int32) << 8 | b[:, 2].astype(np.int32) << 16)
             << 8 >> 8).astype(np.float64) / 2 ** 23
    elif width == 4:
        a = np.frombuffer(raw, "<i4").astype(np.float64) / 2 ** 31
    else:
        raise ValueError(f"{path}: {8 * width}-bit samples are not supported")
    return a.reshape(-1, ch).mean(1), rate


def onsets(a, rate, hop=256):
    frames = len(a) // hop
    e = np.sqrt((a[:frames * hop].reshape(frames, hop) ** 2).mean(1))
    d = np.maximum(0, np.diff(e, prepend=0))
    thr = max(0.02, d.max() * 0.25)
    out, last = [], -10 ** 9
    for i, v in enumerate(d):
        if v > thr and i - last > int(0.06 * rate / hop):
            out.append(i * hop)
            last = i
    return out


def classify(a, rate, at, n=2048):
    seg = a[at:at + n]
    seg = np.pad(seg, (0, n - len(seg)))
    sp = np.abs(np.fft.rfft(seg * np.hanning(n)))
    f = np.fft.rfftfreq(n, 1 / rate)
    total = sp.sum() or 1.0
    centroid, low = (sp * f).sum() / total, sp[f < 150].sum() / total
    if low < 0.15:
        return HAT, centroid, low
    if low >= 0.75 and centroid < 1300:
        return KICK, centroid, low
    return SNARE, centroid, low


def transcribe(path, bpm=None, max_bars=16):
    """-> dict(bpm, bars, hits=[(16th step, GM note)], raw=[(s, note, centroid, low)])."""
    a, rate = load(path)
    times, hits, layered, prev = [], [], set(), None
    for at in onsets(a, rate):
        near = prev is not None and at / rate - prev < MERGE_S and at / rate - times[-1] < SPAN_S
        prev = at / rate
        if near:
            # the body of the hit just found: a kick under a snare's click is both
            if hits[-1][0] == SNARE and classify(a, rate, at)[0] == KICK:
                layered.add(len(times) - 1)
            continue
        times.append(at / rate)
        hits.append(classify(a, rate, at))
    if not times:
        raise ValueError(f"{path}: no hits found")
    t0, dur = times[0], len(a) / rate
    rel = np.array(times) - t0

    def err(b):
        x = rel / (15 / b)
        return float(np.mean((x - np.round(x)) ** 2))
    if bpm is None:
        cands = [240 * n / dur for n in range(1, max_bars + 1)]
        cands = [b for b in cands if 60 <= b <= 180]
        bpm = min(cands, key=err)
    sixteenth = 15 / bpm
    bars = max(1, round(dur / (16 * sixteenth)))
    steps = [int(round(r / sixteenth)) % (16 * bars) for r in rel]
    seen, out = set(), []
    for i, (s, (k, _, _)) in enumerate(zip(steps, hits)):
        for kind in ((KICK, k) if i in layered else (k,)):
            if (s, kind) not in seen:
                seen.add((s, kind))
                out.append((s, kind))
    return {"bpm": bpm, "bars": bars, "hits": sorted(out), "offset_s": t0,
            "raw": [(t, k, c, lo) for t, (k, c, lo) in zip(times, hits)],
            "error_16ths": err(bpm) ** 0.5, "layered": len(layered)}


def write_midi(tr, path, tempo_bpm=None, repeat=1, tpb=480):
    import mido
    mid = mido.MidiFile(ticks_per_beat=tpb)
    track = mido.MidiTrack()
    mid.tracks.append(track)
    track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(tempo_bpm or tr["bpm"]), time=0))
    track.append(mido.MetaMessage("time_signature", numerator=4, denominator=4, time=0))
    step, loop = tpb // 4, 16 * tr["bars"]
    events = []
    for r in range(repeat):
        for s, note in tr["hits"]:
            t = (r * loop + s) * step
            events += [(t, 1, note), (t + step // 2, 0, note)]
    last = 0
    for t, on, note in sorted(events, key=lambda e: (e[0], e[1])):
        track.append(mido.Message("note_on" if on else "note_off", channel=9, note=note,
                                  velocity=100 if on else 0, time=t - last))
        last = t
    mid.save(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("wav")
    ap.add_argument("--out", required=True, help="the MIDI file to write")
    ap.add_argument("--bpm", type=float, help="the loop's tempo (default: worked out)")
    ap.add_argument("--tempo", type=float, help="the tempo to write (default: the loop's)")
    ap.add_argument("--repeat", type=int, default=1, help="play the loop this many times")
    a = ap.parse_args(argv)
    tr = transcribe(a.wav, a.bpm)
    write_midi(tr, a.out, a.tempo, a.repeat)
    count = {n: sum(1 for _, k in tr["hits"] if k == n) for n in NAMES}
    print(f"{os.path.basename(a.wav)}: {tr['bpm']:.2f} bpm, {tr['bars']} bars, first hit at "
          f"{tr['offset_s']:.3f} s, {len(tr['raw'])} hits ({tr['layered']} of them kick + snare), "
          + ", ".join(f"{count[n]} {NAMES[n]}" for n in NAMES)
          + f" (grid error {tr['error_16ths']:.3f} of a 16th); {a.out}: x{a.repeat}")
    for bar in range(tr["bars"]):
        row = {n: ["."] * 16 for n in NAMES}
        for s, k in tr["hits"]:
            if s // 16 == bar:
                row[k][s % 16] = "x"
        print(f"  bar {bar + 1}: " + "  ".join(f"{NAMES[n]:5s} {''.join(row[n])}" for n in NAMES))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
