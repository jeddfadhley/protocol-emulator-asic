"""Record PEMU pin 7 (JA10) with the XIAO, streamed over USB, while
`pemu.fpga dac --song smooth-grooves` plays; write the WAV; compare with
the stream the PC sent (dac.render, through the same RC)."""
import base64, json, os, subprocess, sys, tempfile, time, wave
import numpy as np
sys.path.insert(0, "/Users/jedd/IdeaProjects/pemu-capture/sw")
from pemu import dac, songs
SC = "/private/tmp/claude-504/s/708699344187/scratchpad/cap"
OUT = "/Users/jedd/IdeaProjects/tiny tapeout/private/board-evidence/2026-12-09-smooth-grooves-dac-board-v2.wav"
PROBE = "/Users/jedd/IdeaProjects/pemu-capture/sw/xiao/probe.py"
CLKDIV = 63
rate = dac.bit_rate(CLKDIV)
t = time.time()
song = songs.SONGS["smooth-grooves"]
mid = "/Users/jedd/IdeaProjects/pemu-capture/sw/board/songs/smooth-grooves.mid"
perf = dac.performance(mid) if os.path.exists(mid) else dac.song_performance(song)
words, mixed, _ = dac.render(perf, CLKDIV, hits=dac.song_hits(song, max(e for _, e, _, _ in perf)))
want_bits = dac.unpack(words)
dur = len(want_bits) / rate
print(f"render {time.time() - t:.0f} s: {dur:.1f} s of stream, midi={os.path.exists(mid)}", flush=True)
seconds = float(sys.argv[1]) if len(sys.argv) > 1 else dur + 45
src = open(PROBE).read()
path = os.path.join(tempfile.mkdtemp(), "probe_run.py")
open(path, "w").write("CFG = " + repr({"mode": "stream", "pin": 3, "div": 256, "seconds": seconds}) + "\n" + src)
p = subprocess.Popen(["mpremote", "connect", "/dev/cu.usbmodem2101", "run", path],
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
chunks, res, music, seqs = [], None, None, []
for line in p.stdout:
    if line.startswith("S "):
        _, n, b = line.split(" ", 2)
        seqs.append(int(n)); chunks.append(base64.b64decode(b))
    elif line.startswith("ARMED"):
        music = subprocess.Popen(["python3", "-m", "pemu.fpga", "dac", "--song", "smooth-grooves",
                                  "--log", SC + "/dac_host_log.json"],
                                 cwd="/Users/jedd/IdeaProjects/pemu-capture/sw",
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    elif line.startswith("RESULT "):
        res = json.loads(line[7:])
    elif line.strip():
        print("xiao:", line.strip()[:200])
p.wait()
try:
    mout = music.communicate(timeout=60)[0] if music else ""
except subprocess.TimeoutExpired:            # never wait for ever on the stream
    music.kill()
    mout = music.communicate()[0] + "\n(killed: still streaming 60 s after the capture ended)"
print("dac command:", mout.strip())
print("xiao:", res)
missing = [a for a, b in zip(seqs, seqs[1:]) if b != a + 1]
raw = b"".join(chunks)
w32 = np.frombuffer(raw, dtype="<u4")
bits = np.unpackbits(w32.astype(">u4").view(np.uint8))      # oldest sample = bit 31 first
np.save(SC + "/dac_bits.npy", bits)
print(f"captured {len(bits) / rate:.1f} s, {len(seqs)} buffers, sequence gaps {missing[:5]}, "
      f"ones {bits.mean():.3f}")
json.dump({"xiao": res, "dac_out": mout, "gaps": missing, "seconds": len(bits) / rate}, open(SC + "/dac_meta.json", "w"))
