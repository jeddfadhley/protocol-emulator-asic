"""Build the playground page (index.html) from template.html, pemu.js,
play.js, tour.js, dare.js and data.js, and write data.js from the real firmware and tables.

    python3 docs/playground/build.py [--fragment PATH]

--fragment also writes the page without <!doctype>/<html>/<head>/<body>
(for hosts that add their own). sw/tests/test_playground.py checks that
both generated files are up to date.
"""

import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))

from pemu import arrange, music, songs, timing, vga  # noqa: E402
from pemu.asm import assemble  # noqa: E402

# Every (program, engine settings) pair the page loads: its examples, the
# tour's and the dare's presets, read from the JavaScript itself with the
# data being built (so an edited .pasm is picked up at once).
SOURCES_JS = r"""
const fs = require("fs"), path = require("path");
globalThis.PEMU_DATA = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const dir = process.argv[1], D = globalThis.PEMU_DATA;
const PL = require(path.join(dir, "play.js")), T = require(path.join(dir, "tour.js")), DR = require(path.join(dir, "dare.js"));
const out = [];
const add = (ex) => ex.engines.forEach((e) => { if (e) out.push([e.source || D.programs[e.prog], PL.cfgOf(e.cfg)]); });
PL.EXAMPLES.forEach(add);
[T.uartExample(), T.dualExample(), T.blinkExample()].forEach(add);
DR.PRESETS.forEach((p) => out.push([p.source, PL.cfgOf(DR.CFG)]));
process.stdout.write(JSON.stringify(out));
"""
# The settings that change the tool's verdict (an anchor is any instruction
# that can stall, and autopull/autopush decide which ones can). X, Y and CRC
# are left as "any value the host sets", so a verdict holds for every X.
TIMING_KEYS = ("autopull", "autopush", "pull_thresh", "push_thresh", "crc_in", "crc_out")


def song_data(key, voices):
    """A song for the playground's music examples: its notes (for the piano
    roll) and the host's writes for `voices` voices, as `tone` words at the
    song's tick (sw/pemu/arrange.py, no arpeggio)."""
    if key == "ode-to-joy":            # the music box's tune: the melody alone
        t, chords = 0, []
        for name, steps in music.ODE_TO_JOY:
            chords.append((t, steps, (music.note_number(name),)))
            t += steps
        song = {"title": "Ode to Joy", "bpm": 120, "steps_per_beat": 2, "chords": chords}
    else:
        song = songs.SONGS[key]
    tk = arrange.song_tick_us(song)
    events = arrange.song_events(song, voices)
    return {"title": song["title"], "bpm": song["bpm"], "steps_per_beat": song["steps_per_beat"],
            "notes": [list(n) for n in arrange.song_notes(song)], "tick_us": tk, "voices": voices,
            "events": [[t, v, music.word(n, 1, tk * 1e-6)] for t, v, n in events],
            "gaps": [g // tk for g in music.VOICE_GAPS[:voices]]}


def page_sources(data):
    node = shutil.which("node")
    if node is None:
        raise SystemExit("build.py needs node to list the page's programs")
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(data, f)
    try:
        out = subprocess.run([node, "-e", SOURCES_JS, HERE, f.name], capture_output=True, text=True, check=True).stdout
    finally:
        os.unlink(f.name)
    return json.loads(out)


def verdict(source, page_cfg):
    """sw/pemu/timing.py's verdict on one program as the page loads it."""
    cfg = {k: page_cfg[k] for k in TIMING_KEYS}
    for k in ("pull_thresh", "push_thresh"):
        cfg[k] = cfg[k] & 15 or 16            # the register's 0 means 16
    res = timing.analyse(assemble(source), timing.Cfg(**cfg))
    kind = ("none" if not res.writes_pins else "flagged" if res.flags else
            "incomplete" if not res.complete else "qualifies")
    flags = sorted({(f["line"], " ".join(f["src"].split(";")[0].split()), f["why"]) for f in res.flags})
    return {"cfg": cfg, "config": timing.Cfg(**cfg).text(), "kind": kind, "flags": [list(f) for f in flags]}


def timing_data(data):
    """Precomputed verdicts for every program the page loads: the timing tool
    is Python and has no browser port, so the page can only show a verdict
    for code it has not been edited."""
    names = {src: name for name, src in data["programs"].items()}
    out, seen = [], set()
    for source, cfg in page_sources(data):
        v = verdict(source, cfg)
        key = (source, json.dumps(v["cfg"], sort_keys=True))
        if key in seen:
            continue
        seen.add(key)
        v.update({"prog": names[source]} if source in names else {"source": source})
        out.append(v)
    return out


def data_js():
    programs = {}
    for path in sorted(glob.glob(os.path.join(HERE, "..", "..", "sw", "programs", "*.pasm"))):
        programs[os.path.basename(path)[:-5]] = open(path).read()
    words = music.song_words(music.ODE_TO_JOY)
    data = {
        "programs": programs,
        "font": vga.FONT,
        "emu": vga.EMU,
        "vga_table": vga.line_table(vga.sunset_lines()),
        "music": {"ode": words, "steps": sum(s for _, s in music.ODE_TO_JOY),
                  "step": music.step_crc(0.25), "gap": music.tone_config().crc_init},
        "songs": {key: song_data(key, voices) for key, voices in (
            ("ode-to-joy", 1), ("ode-to-joy-3", 3), ("gut-genug", 3), ("smooth-grooves", 3))},
    }
    data["timing"] = timing_data(data)
    return ("// Generated by build.py from sw/programs and sw/pemu (timing verdicts: sw/pemu/timing.py): do not edit.\n"
            "(function (root) {\n  const DATA = " + json.dumps(data, indent=None) + ";\n"
            "  if (typeof module !== \"undefined\" && module.exports) module.exports = DATA;\n"
            "  else root.PEMU_DATA = DATA;\n"
            "})(typeof window !== \"undefined\" ? window : globalThis);\n")


def page(data):
    tpl = open(os.path.join(HERE, "template.html")).read()
    scripts = "".join(f"<script>\n{src}</script>\n" for src in (
        open(os.path.join(HERE, "pemu.js")).read(), data,
        open(os.path.join(HERE, "..", "midi", "midi2pemu.js")).read(),
        open(os.path.join(HERE, "..", "midi", "viz.js")).read(),
        open(os.path.join(HERE, "play.js")).read(), open(os.path.join(HERE, "tour.js")).read(),
        open(os.path.join(HERE, "dare.js")).read()))
    return tpl.replace("<!-- SCRIPTS -->\n", scripts)


def full(fragment):
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">\n"
            + fragment.replace("</style>", "</style>\n</head>\n<body>", 1)
            + "</body>\n</html>\n")


def build():
    data = data_js()
    frag = page(data)
    return data, frag, full(frag)


def main(argv):
    data, frag, html = build()
    open(os.path.join(HERE, "data.js"), "w").write(data)
    open(os.path.join(HERE, "index.html"), "w").write(html)
    if "--fragment" in argv:
        open(argv[argv.index("--fragment") + 1], "w").write(frag)
    print(f"index.html: {len(html) // 1024} KB")


if __name__ == "__main__":
    main(sys.argv[1:])
