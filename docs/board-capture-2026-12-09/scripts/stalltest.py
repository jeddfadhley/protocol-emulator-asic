"""stalltest.py CLKDIV BURST [READ_EVERY]: 4 s of a 440 Hz sine through the
bridge; the XIAO streams pin 7; count stalls (runs of >= 8 equal samples)."""
import base64, json, os, subprocess, sys, tempfile, threading, time
import numpy as np
sys.path.insert(0, "/Users/jedd/IdeaProjects/pemu-capture/sw")
from pemu import dac
from pemu.fpga import SerialLink
clkdiv, burst = int(sys.argv[1]), int(sys.argv[2])
dac.BridgeStream.BURST = burst
dac.BridgeStream.TARGET = int(os.environ.get("TGT", 64))
if len(sys.argv) > 3:
    dac.BridgeStream.READ_EVERY = int(sys.argv[3])
rate = dac.bit_rate(clkdiv)
t = np.arange(int(4 * rate)) / rate
words = dac.pack(dac.sigma_delta(0.5 * np.sin(2 * np.pi * 440 * t)))
div = round(200e6 / rate)
src = open("/Users/jedd/IdeaProjects/pemu-capture/sw/xiao/probe.py").read()
path = os.path.join(tempfile.mkdtemp(), "p.py")
open(path, "w").write("CFG = " + repr({"mode": "stream", "pin": 3, "div": div, "seconds": 9}) + "\n" + src)
p = subprocess.Popen(["mpremote", "connect", "/dev/cu.usbmodem2101", "run", path], stdout=subprocess.PIPE, text=True)
chunks, low = [], [None]
def play():
    link = SerialLink(); link.reset()
    low[0] = dac.play_bridge(link, words, clkdiv); link.close()
for line in p.stdout:
    if line.startswith("ARMED"):
        th = threading.Thread(target=play); th.start()
    elif line.startswith("S "):
        chunks.append(base64.b64decode(line.split(" ", 2)[2]))
p.wait(); th.join()
b = np.unpackbits(np.frombuffer(b"".join(chunks), dtype="<u4").astype(">u4").view(np.uint8)).astype(np.int8)
d = np.flatnonzero(np.diff(b)); rl = np.diff(d)
act = (d[-1] - d[0]) / rate
st = d[1:][rl >= 20]; print("long-run times", np.round((st - d[0]) / rate, 4).tolist()[:20])
print(f"target {dac.BridgeStream.TARGET} clkdiv {clkdiv} burst {burst} read_every {dac.BridgeStream.READ_EVERY}: active {act:.2f} s, low {low[0]:.0f}, "
      f"runs>=8 {(rl >= 8).sum()}, >=20 {(rl >= 20).sum()}, max {rl.max()}")
