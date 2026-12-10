"""Assemble the Chronium demo video from screen captures, owner phone shots and rendered cards.

    python3 tools/video/make_video.py --root DIR            # DIR/out/draft-v1.mp4 and DIR/out/social-15s.mp4
    python3 tools/video/make_video.py --root DIR --cut social

DIR holds captures/ (from capture.mjs), owner/ (phone clips O1, O2, ... and screen recordings S1, ...; .mp4 .mov .m4v) and
out/. A missing owner clip becomes a placeholder card that says which shot goes there, so the cut always renders.
Captions, title and end cards are drawn with the site's pixel font (docs/site/fonts/chronium-pixel.ttf) at whole
pixel multiples, so every glyph pixel is a crisp square. Every caption quotes a number from docs/site/sitenums.py;
edit CAPTIONS below, not the shots, when the site's wording changes. Audio is a silent track.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, "..", "..", "docs", "site", "fonts", "chronium-pixel.ttf")
W, H, FPS = 1920, 1080, 60

# Site palette (docs/site/report.css, vapor.css)
BG = (16, 13, 18)
CARD = (28, 25, 32)
TEXT = (233, 231, 236)
MUTED = (171, 166, 178)
ORANGE = (255, 170, 85)
PINK = (255, 122, 200)
MAGENTA = (255, 0, 255)
CYAN = (85, 255, 255)
RED = (255, 128, 149)

# The font is 5x7 pixels on a 6-pixel advance; size 10*k draws one font pixel as k x k screen pixels.
def font(px):
    return ImageFont.truetype(FONT, 10 * px)


def text_w(s, px):
    return len(s) * 6 * px - px  # advance 6, last column blank


def draw_text(d, xy, s, px, fill, anchor="l"):
    x, y = xy
    w = text_w(s, px)
    if anchor == "c":
        x -= w // 2
    elif anchor == "r":
        x -= w
    d.text((x, y - 1 * px), s, font=font(px), fill=fill)  # PIL puts the ascent (8 px) above; glyphs sit 1 px down
    return w


def wrap(s, px, width):
    words, lines, cur = s.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if text_w(t, px) > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    return lines + ([cur] if cur else [])


def band(img, y0, y1):
    """The site's vaporwave band: a thin magenta-to-cyan rule in whole pixels."""
    d = ImageDraw.Draw(img)
    steps = 32
    for i in range(steps):
        t = i / (steps - 1)
        c = tuple(int(MAGENTA[k] + (CYAN[k] - MAGENTA[k]) * t) for k in range(3))
        d.rectangle([i * W // steps, y0, (i + 1) * W // steps - 1, y1], fill=c)


# ---------------------------------------------------------------- cards and captions
def caption_png(path, lines, colour=TEXT, px=6, accent=None, band=0):
    """A caption in pixel type. band=0: a lower-third plate. band=N: an opaque strip, the bottom N pixels of the
    frame, which also hides the page's own caption under it (it says the same thing in smaller type)."""
    if max(text_w(l, px) for l in lines) > 1600:
        px = 5
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    lh = 7 * px + 4 * px
    th = len(lines) * lh - 4 * px
    if band:  # text only; band_png() draws the strip for the whole shot
        y0 = H - band
        ty = y0 + 4 + (band - 4 - th) // 2
    else:
        h = th + 9 * px
        w = max(text_w(l, px) for l in lines) + 12 * px
        x0, y0 = (W - w) // 2, H - 72 - h
        d.rectangle([x0, y0, x0 + w, y0 + h], fill=BG + (232,))
        d.rectangle([x0, y0, x0 + w, y0 + px - 1], fill=(accent or ORANGE) + (255,))
        ty = y0 + 5 * px
    for i, l in enumerate(lines):
        draw_text(d, (W // 2, ty + i * lh), l, px, (colour if i == 0 else MUTED) + (255,), "c")
    img.save(path)


def band_png(path, band, accent=ORANGE):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, H - band, W, H], fill=BG + (255,))
    d.rectangle([0, H - band, W, H - band + 3], fill=accent + (255,))
    img.save(path)


def card_png(path, big, small=(), big_colour=ORANGE, big_px=14, small_px=6, top=None):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    big = [big] if isinstance(big, str) else list(big)
    lh_b, lh_s = 7 * big_px + 5 * big_px, 7 * small_px + 5 * small_px
    total = len(big) * lh_b + (len(small) * lh_s + 4 * small_px if small else 0)
    y = top if top is not None else (H - total) // 2
    for l in big:
        draw_text(d, (W // 2, y), l, big_px, big_colour, "c")
        y += lh_b
    y += 4 * small_px
    for l in small:
        draw_text(d, (W // 2, y), l, small_px, MUTED, "c")
        y += lh_s
    band(img, H - 12, H - 1)
    img.save(path)


def placeholder_png(path, shot):
    img = Image.new("RGB", (W, H), (22, 14, 30))
    d = ImageDraw.Draw(img)
    for x in range(80, W - 80, 24):
        d.rectangle([x, 80, x + 11, 83], fill=PINK)
        d.rectangle([x, H - 84, x + 11, H - 81], fill=PINK)
    for y in range(80, H - 80, 24):
        d.rectangle([80, y, 83, y + 11], fill=PINK)
        d.rectangle([W - 84, y, W - 81, y + 11], fill=PINK)
    draw_text(d, (W // 2, 300), ("OWNER SHOT " if shot["owner"].startswith("O") else "SCREEN RECORDING ") + shot["owner"],
              12, ORANGE, "c")
    y = 470
    for l in wrap(shot["what"].upper(), 6, W - 400):
        draw_text(d, (W // 2, y), l, 6, TEXT, "c")
        y += 66
    draw_text(d, (W // 2, H - 220), "PLACEHOLDER: SEE OWNER-SHOTS.MD", 5, MUTED, "c")
    img.save(path)


# ---------------------------------------------------------------- the cut
# Captions: every claim as docs/site/sitenums.py on origin/main words it (keys in brackets).
CAPTIONS = {
    "hook": ["TWO BYTES. ONE BEAT."],
    "story1": "THE PROGRAM FIXES THE INSTANTS",
    "story2": "AT WHICH A PIN CAN CHANGE.",
    "story3": "THE DATA ONLY CHOOSES WHETHER IT DOES.",
    "usual": ["THE USUAL WAY: THE DATA MOVES THE EDGES", "EDGES LAND UP TO 400 NS LATE"],
    "chronium": ["CHRONIUM: DIFFERENT DATA. SAME EDGE TIMES.", "6 EDGES VANISH. NONE MOVES."],
    "byteb": ["ANY BYTE. EVERY EDGE ON TICK 1 + 8K."],
    "board": ["THE SAME RTL ON A BASYS 3 FPGA BOARD", "NO SILICON YET"],
    "board2": ["A DATA LED CHANGES ONLY ON A BEAT", "THE BYTE DECIDES WHETHER IT DOES"],
    "board3": ["SIGROK READS THE BOARD'S PINS"],
    "breadth1": ["67 OF 68 SIGROK LOGIC DECODERS"],          # blind-strict
    "breadth2": ["60 PROTOCOLS AND 7 MEASUREMENT DECODERS"],  # blind-split
    "breadth3": ["EACH TRANSMITTER WRITTEN BLIND BY A FRESH AI AGENT", "JUDGED BY SIGROK ON THE REFERENCE MODEL"],
    "dare1": ["DARE: MAKE DATA MOVE AN EDGE", "THE UART: SAME TICKS ON BOTH RUNS"],
    "dare2": ["A LOOP COUNTED BY DATA MOVES ONE"],
    "layout": ["IHP 130 NM. 8 X 4 TILES.", "LAYOUT SIGNED OFF AT 66 MHZ"],           # tile, signoff-clock
}

# Each shot: id, source (capture file, owner shot id, or card), in-point and length in seconds, captions as
# (key, start, end) relative to the shot. "rate" speeds a capture up (2 = twice as fast).
DRAFT = [
    dict(id="hook", owner="O1", what="Basys 3 close-up, four LEDs: two beats flash together, two data LEDs change only on a beat",
         dur=3.0, caps=[("hook", 0.3, 3.0)]),
    dict(id="story", card="story", dur=6.0),
    dict(id="usual", capture="claim-zoom", start=3.3, dur=5.9, band=372, caps=[("usual", 0.3, 5.9)]),
    dict(id="chronium", capture="claim-zoom", start=9.2, dur=5.6, band=372, caps=[("chronium", 0.5, 5.6)]),
    dict(id="byteb", capture="byte-b", start=0.6, dur=7.0, rate=1.6, band=240, caps=[("byteb", 0.3, 7.0)]),
    dict(id="board-wide", owner="O2", what="Desk wide: Basys 3 and XIAO RP2040 on the USB cables, Mac screen behind", dur=4.0,
         caps=[("board", 0.3, 4.0)]),
    dict(id="board-leds", owner="O1", what="Basys 3 LEDs LD8 to LD11: the grid demo running (led_grid.py)", dur=6.0,
         caps=[("board2", 0.3, 6.0)]),
    dict(id="board-scope", owner="S1", what="Mac screen: sigrok-cli decoding the board's UART pin, captured by the XIAO at 5 MHz",
         dur=4.0, caps=[("board3", 0.3, 4.0)]),
    dict(id="breadth", capture="results-zoom", start=0.4, dur=15.0, rate=1.0, band=124,
         caps=[("breadth1", 0.4, 5.0), ("breadth2", 5.0, 9.5), ("breadth3", 9.5, 15.0)]),
    dict(id="dare", capture="playground-dare", start=0.5, dur=10.5, rate=1.5, band=330,
         caps=[("dare1", 0.3, 5.2), ("dare2", 5.4, 10.5)]),
    dict(id="layout", spin=True, dur=7.0, caps=[("layout", 0.5, 7.0)]),
    dict(id="end", card="end", dur=5.0),
]

SOCIAL = [
    dict(id="hook", owner="O1", what="Basys 3 close-up, four LEDs on a shared beat", dur=2.0, caps=[("hook", 0.1, 2.0)]),
    dict(id="story", card="story", dur=4.0),
    dict(id="usual", capture="claim-zoom", start=5.6, dur=3.0, rate=1.0, band=372, caps=[("usual", 0.0, 3.0)]),
    dict(id="chronium", capture="claim-zoom", start=11.5, dur=2.5, band=372, caps=[("chronium", 0.0, 2.5)]),
    dict(id="breadth", capture="results-zoom", start=3.0, dur=2.0, rate=3.0, band=124, caps=[("breadth1", 0.0, 2.0)]),
    dict(id="end", card="end", dur=1.5),
]


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.stderr.write(" ".join(cmd) + "\n" + r.stderr[-3000:])
        raise SystemExit(1)


def owner_clip(root, sid):
    for ext in (".mp4", ".mov", ".m4v", ".MOV", ".MP4"):
        p = os.path.join(root, "owner", sid + ext)
        if os.path.exists(p):
            return p
    return None


def spin_clip():
    p = os.path.join(HERE, "..", "..", "docs", "site", "media", "render", "pemu-v5-pixel-spin-960.mp4")
    if not os.path.exists(p):  # the site build copies media from docs/media
        p = os.path.join(HERE, "..", "..", "docs", "media", "render", "pemu-v5-pixel-spin-960.mp4")
    return p


def render_cards(tmp):
    card_png(os.path.join(tmp, "story-1.png"), [CAPTIONS["story1"], CAPTIONS["story2"]], big_px=7, top=390, big_colour=TEXT)
    card_png(os.path.join(tmp, "story-2.png"), [CAPTIONS["story1"], CAPTIONS["story2"]], big_px=7, top=390, big_colour=TEXT)
    # second card adds the data line in orange
    img = Image.open(os.path.join(tmp, "story-2.png"))
    d = ImageDraw.Draw(img)
    draw_text(d, (W // 2, 390 + 2 * 84 + 40), CAPTIONS["story3"], 7, ORANGE, "c")
    img.save(os.path.join(tmp, "story-2.png"))
    card_png(os.path.join(tmp, "end.png"), "CHRONIUM", ["A PROTOCOL CHIP FOR TINY TAPEOUT, IHP 130 NM",
             "", "JEDDFADHLEY.GITHUB.IO/PROTOCOL-EMULATOR-ASIC"], big_px=20)


def segment(root, tmp, shot, i):
    """Render one shot to a 1920x1080 60 fps H.264 segment with its captions burned in."""
    out = os.path.join(tmp, f"seg{i:02d}.mp4")
    dur = shot["dur"]
    inputs, chain = [], ""
    if "capture" in shot:
        src = os.path.join(root, "captures", shot["capture"] + ".mp4")
        rate = shot.get("rate", 1.0)
        inputs += ["-ss", str(shot.get("start", 0)), "-t", str(dur * rate + 0.2), "-i", src]
        chain = f"[0:v]setpts=PTS/{rate},fps={FPS}"
        if "zoom" in shot:
            x, y, w, h = shot["zoom"]
            chain += f",crop={w}:{h}:{x}:{y},scale={W}:{H}:flags=lanczos"
    elif "owner" in shot:
        src = owner_clip(root, shot["owner"])
        if src:
            inputs += ["-ss", str(shot.get("start", 0)), "-t", str(dur + 0.2), "-i", src]
            chain = f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}"
        else:
            png = os.path.join(tmp, f"ph-{shot['owner']}-{i}.png")
            placeholder_png(png, shot)
            inputs += ["-loop", "1", "-t", str(dur + 0.2), "-i", png]
            chain = f"[0:v]fps={FPS}"
    elif shot.get("spin"):
        # the turntable is 960x720 pixel art at 12 fps: nearest-neighbour to 1440x1080, centred on the page colour
        inputs += ["-stream_loop", "2", "-t", str(dur + 0.2), "-i", spin_clip()]
        chain = (f"[0:v]scale=1440:1080:flags=neighbor,pad={W}:{H}:240:0:color=0x{BG[0]:02X}{BG[1]:02X}{BG[2]:02X},fps={FPS}")
    elif shot.get("card") == "story":
        inputs += ["-loop", "1", "-t", "2.4", "-i", os.path.join(tmp, "story-1.png"),
                   "-loop", "1", "-t", str(dur - 2.4 + 0.2), "-i", os.path.join(tmp, "story-2.png")]
        chain = f"[0:v]fps={FPS},format=yuv420p[a];[1:v]fps={FPS},format=yuv420p[b];[a][b]concat=n=2:v=1"
    elif shot.get("card") == "end":
        inputs += ["-loop", "1", "-t", str(dur + 0.2), "-i", os.path.join(tmp, "end.png")]
        chain = f"[0:v]fps={FPS}"
    chain += f",trim=duration={dur},setpts=PTS-STARTPTS,format=yuv420p[v0]"
    last = "v0"
    if shot.get("band"):
        png = os.path.join(tmp, f"band-{shot['band']}-{shot['id']}.png")
        band_png(png, shot["band"], PINK if shot["id"] == "usual" else ORANGE)
        idx = sum(1 for x in inputs if x == "-i")
        inputs += ["-loop", "1", "-t", str(dur), "-i", png]
        chain += f";[{idx}:v]format=rgba[bd];[{last}][bd]overlay=0:0[vb]"
        last = "vb"
    for k, (key, a, b) in enumerate(shot.get("caps", [])):
        png = os.path.join(tmp, f"cap-{key}-{shot.get('band', 0)}.png")
        if not os.path.exists(png):
            caption_png(png, CAPTIONS[key], accent=PINK if key in ("usual",) else ORANGE, band=shot.get("band", 0))
        idx = sum(1 for x in inputs if x == "-i")
        inputs += ["-loop", "1", "-t", str(dur), "-i", png]
        fi, fo = 0.2, 0.2
        chain += (f";[{idx}:v]format=rgba,fade=t=in:st={a}:d={fi}:alpha=1,fade=t=out:st={max(a, b - fo)}:d={fo}:alpha=1[c{k}]"
                  f";[{last}][c{k}]overlay=0:0:enable='between(t,{a},{b})'[v{k + 1}]")
        last = f"v{k + 1}"
    # a short fade from and to black at the shot's edges keeps hard cuts calm
    chain += f";[{last}]fade=t=in:st=0:d=0.12,fade=t=out:st={dur - 0.12}:d=0.12,format=yuv420p[out]"
    run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", chain, "-map", "[out]", "-r", str(FPS),
         "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-t", str(dur), out])
    return out


def build(root, shots, name):
    tmp = tempfile.mkdtemp(prefix="chronium-video-")
    try:
        render_cards(tmp)
        segs = []
        for i, s in enumerate(shots):
            segs.append(segment(root, tmp, s, i))
            print(f"  {s['id']:<12} {s['dur']:>5.1f} s  "
                  f"{'capture ' + s['capture'] if 'capture' in s else ('owner ' + s['owner'] + (' (placeholder)' if not owner_clip(root, s['owner']) else '')) if 'owner' in s else 'rendered'}")
        lst = os.path.join(tmp, "list.txt")
        with open(lst, "w") as f:
            f.writelines(f"file '{p}'\n" for p in segs)
        os.makedirs(os.path.join(root, "out"), exist_ok=True)
        out = os.path.join(root, "out", name + ".mp4")
        total = sum(s["dur"] for s in shots)
        run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
             "-f", "lavfi", "-t", str(total), "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
             "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "96k", "-shortest",
             "-movflags", "+faststart", out])
        # stills for review
        sheet = os.path.join(root, "out", name + "-sheet.png")
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", out, "-vf",
             f"select='not(mod(n\\,{max(1, int(total * FPS / 16))}))',scale=480:-1,tile=4x4", "-frames:v", "1", sheet])
        d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", out],
                                      capture_output=True, text=True).stdout)["format"]["duration"]
        print(f"{out}: {float(d):.2f} s")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default="/Users/jedd/IdeaProjects/tiny tapeout/private/video")
    ap.add_argument("--cut", choices=["draft", "social", "both"], default="both")
    ap.add_argument("--name", default="draft-v1")
    args = ap.parse_args(argv)
    if args.cut in ("draft", "both"):
        print(f"draft: {sum(s['dur'] for s in DRAFT):.1f} s planned")
        build(args.root, DRAFT, args.name)
    if args.cut in ("social", "both"):
        print(f"social: {sum(s['dur'] for s in SOCIAL):.1f} s planned")
        build(args.root, SOCIAL, "social-15s")


if __name__ == "__main__":
    main()
