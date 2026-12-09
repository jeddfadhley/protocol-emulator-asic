import sys, numpy as np, wave
from scipy.signal import butter, sosfilt, find_peaks
sys.path.insert(0, "/Users/jedd/IdeaProjects/pemu-capture/sw")
exec(open("dac_analyse.py").read().split("# align")[0])
def hf(x):
    y = sosfilt(butter(4, 5000, btype="high", fs=48000, output="sos"), x - np.mean(x))
    e = np.convolve(y * y, np.ones(48) / 48, mode="same")
    return e
for name, x in (("board", got), ("intended", want)):
    e = hf(x); thr = np.median(e) * 30
    pk, _ = find_peaks(e, height=thr, distance=480)
    t = pk / 48000
    d = np.diff(t)
    print(name, "clicks", len(pk), "median spacing %.4f s" % (np.median(d) if len(d) else 0), "first", np.round(t[:12], 3))
    if len(d): 
        h = np.histogram(d, bins=[0, .005, .01, .02, .05, .1, .2, .5, 1, 5])[0]; print("  spacing hist", h)
