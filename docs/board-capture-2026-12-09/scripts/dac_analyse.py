import json, os, sys, wave
import numpy as np
from scipy.signal import butter, sosfilt, resample_poly, correlate
sys.path.insert(0, "/Users/jedd/IdeaProjects/pemu-capture/sw")
from pemu import dac, songs
SC = "/private/tmp/claude-504/s/708699344187/scratchpad/cap"
OUT = "/Users/jedd/IdeaProjects/tiny tapeout/private/board-evidence/2026-12-09-smooth-grooves-dac-board-v2.wav"
rate = dac.bit_rate(63)
bits = np.load(SC + "/dac_bits.npy").astype(np.float64)
# 1st stage: the board's RC (1 kOhm, 10 nF, 15.9 kHz), exactly; 2nd: 4th-order 12 kHz low-pass
def audio(b):
    y = dac.rc_filter(b, rate)
    y = sosfilt(butter(4, 12000, fs=rate, output="sos"), y)
    return resample_poly(y, 48 * 64, 3125)          # 781250 * 48*64/3125 = 768000? -> fix below
def to48(b):
    y = dac.rc_filter(b, rate)
    y = sosfilt(butter(4, 12000, fs=rate, output="sos"), y)
    return resample_poly(y, 384, 6250)               # 781.25 kHz * 384/6250 = 48 kHz
got = to48(bits)
perf_mid = "/Users/jedd/IdeaProjects/pemu-capture/sw/board/songs/smooth-grooves.mid"
perf = dac.performance(perf_mid) if os.path.exists(perf_mid) else dac.song_performance(songs.SONGS["smooth-grooves"])
words, _, _ = dac.render(perf, 63, hits=dac.song_hits(songs.SONGS["smooth-grooves"], max(e for _, e, _, _ in perf)))
want = to48(dac.unpack(words).astype(np.float64))
# align: cross-correlate the DC-free envelopes on 8 s from the music
g = got - got.mean(); w = want - want.mean()
seg = w[48000 * 2:48000 * 10]
c = correlate(g[: 48000 * 40], seg, mode="valid", method="fft")
lag = int(np.argmax(c)) - 48000 * 2                  # got[i + lag] ~ want[i]
n = min(len(want), len(got) - lag)
gw, ww = g[lag:lag + n], w[:n]
# windowed correlation (1 s windows, local lag search +-5 ms for clock drift)
cors = []
for s0 in range(48000, n - 48300, 48000):
    a = ww[s0:s0 + 48000]
    if np.std(a) < 1e-4:
        continue
    best = max(np.corrcoef(a, gw[s0 + d:s0 + d + 48000])[0, 1] for d in range(-240, 241, 4)
               if 0 <= s0 + d and s0 + d + 48000 <= len(gw))
    cors.append(best)
# bit agreement in the first 2 s of music at the best bit lag
bl = int(round(lag / 48000 * rate))
wb = dac.unpack(words)
seg_b = slice(int(1.0 * rate), int(3.0 * rate))
agree = max((np.mean(bits[seg_b.start + bl + d: seg_b.stop + bl + d] == wb[seg_b]), d) for d in range(-40, 41))
out = got[max(0, lag - 4800): lag + n + 4800]
out = out - np.median(out)
out = sosfilt(butter(2, 20, btype="high", fs=48000, output="sos"), out)
pk = np.max(np.abs(out[4800:])) or 1
pcm = np.clip(out / pk * 0.45 * 32767, -32767, 32767).astype("<i2")
with wave.open(OUT, "wb") as f:
    f.setnchannels(1); f.setsampwidth(2); f.setframerate(48000); f.writeframes(pcm.tobytes())
res = {"lag_s": lag / 48000, "music_s": n / 48000, "windows": len(cors),
       "corr_median": float(np.median(cors)) if cors else None, "corr_min": float(np.min(cors)) if cors else None,
       "bit_agreement_2s": float(agree[0]), "bit_shift": agree[1], "wav_s": len(pcm) / 48000}
print(json.dumps(res)); json.dump(res, open(SC + "/dac_result.json", "w"))
