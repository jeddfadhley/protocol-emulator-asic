import json, math, subprocess, sys, wave, struct, array
sys.path.insert(0, "/Users/jedd/IdeaProjects/pemu-capture/sw")
from pemu import boardcapture as B
OUT = "/Users/jedd/IdeaProjects/tiny tapeout/private/board-evidence/2026-12-09-ode-to-joy-board.wav"
DIV = 4000                      # 20 us samples
TS = DIV * 5e-9
procs = []
def armed():
    procs.append(subprocess.Popen(["python3", "-m", "pemu.fpga", "music", "--song", "ode-to-joy"],
                                  cwd="/Users/jedd/IdeaProjects/pemu-reflex/sw",
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
res, words = B.run_xiao_capture(B.xiao_port(), {"mode": "capture", "mhz": 200, "trig_pin": 3,
                                "trig_level": 1, "div": DIV, "words": 36000, "wait_s": 40}, armed, timeout=200)
if procs:
    print("music:", procs[0].communicate()[0].strip()[-300:])
s = [(x >> 2) & 1 for x in B.unpack(words)]
print("xiao", {k: res[k] for k in ("sys_hz", "samples", "complete")}, "seconds", len(s) * TS)
json.dump({"res": res, "ts": TS}, open("/private/tmp/claude-504/s/708699344187/scratchpad/cap/audio_meta.json", "w"))
open("/private/tmp/claude-504/s/708699344187/scratchpad/cap/audio_bits.bin", "wb").write(bytes(s))
rises = [i for i in range(1, len(s)) if s[i] and not s[i - 1]]
print("edges", sum(1 for i in range(1, len(s)) if s[i] != s[i - 1]), "rises", len(rises))
# WAV: low-pass (two one-pole stages, ~4 kHz) at 50 kHz, resample to 48 kHz
a = math.exp(-2 * math.pi * 4000 * TS)
y1 = y2 = 0.0
f = []
mean = sum(s) / max(1, len(s))
for b in s:
    y1 = a * y1 + (1 - a) * (b - mean)
    y2 = a * y2 + (1 - a) * y1
    f.append(y2)
pk = max(1e-9, max(abs(v) for v in f))
n48 = int(len(f) * TS * 48000)
pcm = array.array("h")
for k in range(n48):
    x = k / 48000 / TS
    i = int(x); fr = x - i
    v = f[i] * (1 - fr) + f[min(i + 1, len(f) - 1)] * fr
    pcm.append(int(0.35 * 32767 * v / pk))
w = wave.open(OUT, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
w.writeframes(pcm.tobytes()); w.close()
print("wav", OUT, n48 / 48000, "s")
