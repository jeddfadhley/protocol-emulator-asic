"""Tiny Chrome DevTools Protocol driver: headless Chrome, timed screenshots."""
import base64, json, os, shutil, subprocess, tempfile, time, urllib.request
import websocket

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


class Browser:
    def __init__(self, w=1280, h=720, scale=1.5, port=None):
        import random
        port = port or random.randint(9400, 9900)
        self.prof = tempfile.mkdtemp()
        self.proc = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={port}",
                                      f"--user-data-dir={self.prof}", "--hide-scrollbars",
                                      "--force-color-profile=srgb", "--no-first-run",
                                      f"--window-size={w},{h}", "about:blank"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
                page = [t for t in tabs if t["type"] == "page"][0]
                break
            except Exception:
                time.sleep(0.1)
        self.ws = websocket.create_connection(page["webSocketDebuggerUrl"], max_size=None)
        self.n = 0
        self.call("Emulation.setDeviceMetricsOverride", width=w, height=h,
                  deviceScaleFactor=scale, mobile=False)
        self.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "light"}])
        self.call("Page.enable")

    def call(self, method, **params):
        self.n += 1
        mid = self.n
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get("id") == mid:
                if "error" in m:
                    raise RuntimeError(m["error"])
                return m.get("result", {})

    def js(self, expr):
        r = self.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return r.get("result", {}).get("value")

    def goto(self, url, wait=2.0):
        self.call("Page.navigate", url=url)
        time.sleep(wait)

    def shot(self, path, quality=None):
        p = {"format": "png"} if quality is None else {"format": "jpeg", "quality": quality}
        d = self.call("Page.captureScreenshot", **p)["data"]
        with open(path, "wb") as f:
            f.write(base64.b64decode(d))

    def close(self):
        try:
            self.call("Browser.close")
        except Exception:
            pass
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        shutil.rmtree(self.prof, ignore_errors=True)


class Recorder:
    """Screenshots in a loop; frames saved with wall-clock timestamps."""
    def __init__(self, b, outdir):
        self.b, self.dir, self.frames = b, outdir, []
        shutil.rmtree(outdir, ignore_errors=True)
        os.makedirs(outdir)
        self.t0 = time.time()

    def grab(self):
        p = os.path.join(self.dir, f"f{len(self.frames):05d}.jpg")
        self.b.shot(p, quality=92)
        self.frames.append((time.time() - self.t0, p))

    def hold(self, secs, every=0.0):
        end = time.time() + secs
        while time.time() < end:
            self.grab()
            if every:
                time.sleep(every)

    def until(self, cond_js, timeout=60, extra=0.0):
        end = time.time() + timeout
        while time.time() < end:
            self.grab()
            if self.b.js(cond_js):
                break
        self.hold(extra)

    def encode(self, mp4, gif=None, fps=15, gif_w=960, gif_fps=10, speed=1.0):
        """Resample to constant fps (frames are irregular) then ffmpeg."""
        seq = os.path.join(self.dir, "seq")
        os.makedirs(seq, exist_ok=True)
        total = self.frames[-1][0] / speed
        n = int(total * fps) + 1
        j = 0
        for i in range(n):
            t = i / fps * speed
            while j + 1 < len(self.frames) and self.frames[j + 1][0] <= t:
                j += 1
            dst = os.path.join(seq, f"s{i:05d}.jpg")
            if os.path.exists(dst):
                os.remove(dst)
            os.link(self.frames[j][1], dst)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i",
                        os.path.join(seq, "s%05d.jpg"), "-vf", "scale=1920:1080:flags=lanczos",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "slow",
                        "-movflags", "+faststart", mp4], check=True)
        if gif:
            pal = os.path.join(self.dir, "pal.png")
            vf = f"fps={gif_fps},scale={gif_w}:-1:flags=lanczos"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-vf",
                            vf + ",palettegen=max_colors=128:stats_mode=diff", pal], check=True)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-i", pal, "-lavfi",
                            vf + "[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle",
                            gif], check=True)


def render_animation(url, dur, outdir, mp4, gif=None, fps=30, gif_w=960, gif_fps=12,
                     w=1920, h=1080, ready="document.fonts.ready.then(()=>true)"):
    """Deterministic frames: the page exposes window.render(t_seconds)."""
    b = Browser(w=w, h=h, scale=1)
    b.goto(url, 1.0)
    b.js(ready)
    time.sleep(0.5)
    shutil.rmtree(outdir, ignore_errors=True)
    os.makedirs(outdir)
    n = int(round(dur * fps))
    for i in range(n):
        b.js(f"render({i / fps})")
        b.shot(os.path.join(outdir, f"s{i:05d}.png"))
    b.close()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i",
                    os.path.join(outdir, "s%05d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-crf", "18", "-preset", "slow", "-tune", "animation", "-movflags", "+faststart",
                    mp4], check=True)
    if gif:
        pal = os.path.join(outdir, "pal.png")
        vf = f"fps={gif_fps},scale={gif_w}:-1:flags=lanczos"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-vf",
                        vf + ",palettegen=max_colors=64:stats_mode=diff", pal], check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-i", pal, "-lavfi",
                        vf + "[x];[x][1:v]paletteuse=dither=none:diff_mode=rectangle", gif], check=True)


def still(url, png, w=1920, h=1080, transparent=False, js=None):
    b = Browser(w=w, h=h, scale=1)
    if transparent:
        b.call("Emulation.setDefaultBackgroundColorOverride", color={"r": 0, "g": 0, "b": 0, "a": 0})
    b.goto(url, 1.0)
    b.js("document.fonts.ready.then(()=>true)")
    if js:
        b.js(js)
    time.sleep(0.4)
    b.shot(png)
    b.close()
