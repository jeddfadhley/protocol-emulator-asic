"""Front page in the Chronium layout: hero, results, timing, evidence, draws, demos, reproduce, limits.

Long text comes from docs/writeup.md unchanged; this file only arranges it. Numbers written here are
marked with class="todo-lock" data-todo="..." and listed in docs/site/PLACEHOLDERS.md for the lock.
"""
import re
from html import escape

from components import DOCS, REPO, REV, draw_results, maple, playground, source

RUNS = f"{REPO}/actions/runs/"


def todo(key, text):
    return f'<span class="todo-lock" data-todo="{key}">{text}</span>'


def sections(text):
    """Map '## Title' to its Markdown body."""
    parts = re.split(r"^## (.+)$", text, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def chapter(number, label, anchor, heading, sub, body):
    return (f'<section class="chapter" id="{anchor}"><p class="label">{number:02d} {label}</p>'
            f'<h2>{heading}</h2>' + (f'<p class="sub">{sub}</p>' if sub else '') + f'<div class="body">{body}</div></section>')


def collapsible_paragraphs(markdown, render):
    """Plain paragraphs stay open; a paragraph that starts with **Title.** becomes a collapsible section."""
    head, folds = [], []
    for para in [p.strip() for p in markdown.strip().split("\n\n") if p.strip()]:
        m = re.match(r"\*\*(.+?)\.\*\*\s*(.*)", para, flags=re.S)
        if m:
            folds.append(f'<details><summary>{escape(m[1])}</summary>{render(m[2])}</details>')
        else:
            head.append(render(para))
    return "".join(head), "".join(folds)


def hero():
    return f'''<div class="hero"><div class="hero-text"><h1 class="pix">Chronium</h1>
<p class="desc">A programmable protocol chip whose pin timing can be calculated.</p>
<p class="lede">Three engines run programs that set and sample pins on counted clock ticks. An instruction takes one engine tick plus its encoded delay and any stalls, so the permitted edge times follow from the program and the manual.</p>
<p class="lede">Tiny Tapeout, {todo("tile", "8 × 4 tiles")}. No silicon exists yet: every result on this page comes from simulation, formal proof or layout analysis.</p>
<p class="hero-actions"><a class="btn" href="playground/index.html">Open the playground</a>
<a href="#protocol-draw-results">Blind-protocol results</a><a href="#reproduce">Reproduce</a></p></div>
<figure class="screen media"><video data-autoloop data-frames="60" muted loop playsinline controls preload="auto" width="640" height="480"
poster="media/video/synthwave-poster.png" aria-label="Chip video: a car on a road toward a striped sun over a moving grid" src="media/video/synthwave.mp4"></video>
<figcaption class="cap">{todo("hero-video", "The chip’s video output, recorded from the browser model (60 frames, engines 0, 1 and 2). One frame takes about 1.2 s to simulate, so this is a recording, not a live render.")}
<a href="playground/index.html">Open the playground</a></figcaption></figure></div>'''


def stats():
    return f'''<dl class="stats">
<div><dt>protocols drawn at random after the hardware froze, written by outside AI programmers from the manual, accepted on the simulated chip through SPI. <a href="#protocol-draw-results">Results</a></dt><dd>{todo("stat-draw", "18 of 20")}</dd></div>
<div><dt>covered by the pad-timing proof: changing the data can suppress an edge but never move it, for runs of any length. <a href="#timing">Conditions</a></dt><dd>{todo("stat-pins", "15 outputs")}</dd></div>
<div><dt>setup slack for the routed tile at {todo("stat-clock", "50 MHz")}, slow corner. <a href="{RUNS}47723215536">Sign-off run</a></dt><dd>{todo("stat-slack", "+2.13 ns")}</dd></div></dl>'''


def evidence():
    rows = [
        ("Pad-timing proof (induction)",
         f"On {todo('ev-outputs', '15')} protocol outputs, data can suppress an edge but not move it, for runs of any length. {todo('ev-neg', '44')} negative checks.",
         "Clock-to-pad delay and glitches on the routed chip; the SPI MISO pin.", "47858421343"),
        ("Firmware proofs (bounded)", f"{todo('ev-fw', 'Eight')} firmware programs meet their protocol specifications.",
         "Runs longer than the bound; other programs.", "47858421343"),
        ("Lockstep constrained-random tests",
         f"RTL equals the Python model every clock, {todo('ev-seeds', '150 seeds')}, {todo('ev-cov', '34')} named coverage conditions.",
         "A mistake shared by the model and the RTL.", "47643074279"),
        ("Blind protocol draw (sigrok)",
         f"{todo('ev-model', '10/10')} decoded on the reference model; {todo('ev-rtl', '9/10')} accepted through SPI in full-chip simulation.",
         "Receivers, physical pins and real devices.", "47921036859"),
        ("Gate-level simulation", f"Maple Bus: the functional gate-level trace matched the RTL for all {todo('ev-gl', '41,221')} clocks.",
         "Timed (SDF) behaviour; other programs.", None),
        ("Tests written from the specification",
         f"An outside agent wrote {todo('ev-outside', '180')} tests; the RTL passed {todo('ev-outside-pass', '164')} and failed {todo('ev-outside-fail', '16')}.",
         "Areas the specification does not describe.", None),
        ("Layout sign-off", f"Setup and hold met at {todo('ev-clock', '50 MHz')} on the routed tile.", "Measurement on silicon.", "47723215536"),
    ]
    links = {"Gate-level simulation": source("stranger/results-rule8/test2/maple_bus.gl.json", "Result"),
             "Tests written from the specification": '<a href="verification.html">Records</a>'}
    body = "".join(f'<tr><th scope="row">{m}</th><td>{shows}</td><td>{gap}</td><td>'
                   + (f'<a href="{RUNS}{run}">CI run</a>' if run else links[m]) + '</td></tr>'
                   for m, shows, gap, run in rows)
    return ('<div class="card tw"><table><thead><tr><th scope="col">Method</th><th scope="col">Shows</th>'
            '<th scope="col">Does not cover</th><th scope="col">Record</th></tr></thead><tbody>' + body + '</tbody></table></div>')


def demos():
    band = '''<div class="media"><audio controls preload="metadata" aria-label="Smooth Grooves" src="media/audio/smooth-grooves-band.mp3"></audio></div>'''
    bridge = ('<svg viewBox="0 0 400 150" role="img" aria-label="Diagram: one protocol in, one engine program, another protocol out" '
              'font-family="ui-monospace,Menlo,monospace" font-size="14" fill="#E9E7EC"><rect width="400" height="150" fill="#1C1920"/>'
              '<rect x="150" y="50" width="100" height="50" fill="none" stroke="#ABA6B2" stroke-width="1.5"/>'
              '<text x="200" y="80" text-anchor="middle">engines</text><path d="M40 75H146M254 75H360" stroke="#FFAA55" stroke-width="3"/>'
              '<text x="40" y="62">in</text><text x="360" y="62" text-anchor="end">out</text></svg>')
    usb = ['<svg viewBox="0 0 400 150" role="img" aria-label="Fields of a USB low-speed token packet" '
           'font-family="ui-monospace,Menlo,monospace" font-size="13" fill="#E9E7EC"><rect width="400" height="150" fill="#1C1920"/>']
    x = 22
    for name, w in [("SYNC", 60), ("PID", 60), ("ADDR", 80), ("ENDP", 50), ("CRC5", 60), ("EOP", 46)]:
        usb.append(f'<rect x="{x}" y="52" width="{w - 4}" height="34" fill="none" stroke="#ABA6B2" stroke-width="1.5"/>'
                   f'<text x="{x + (w - 4) / 2}" y="74" text-anchor="middle">{name}</text>')
        x += w
    usb.append('<text x="22" y="34">Low-speed token packet</text></svg>')
    pending = '<span class="tag">Pending</span>'
    return f'''<div class="grid2">
<article class="demo"><span class="thumb"><img class="pixel" width="640" height="480" src="media/video/synthwave-poster.png" alt="Still frame of the chip's video scene: a car on a road toward a striped sun over a grid"></span>
<h3>Video</h3><p>{todo("demo-video", "640 × 480 VGA with 64 colours. Engine 0 makes the sync, engine 1 draws the sky, sun and road from packet RAM, and engine 2 draws the car in black over them.")}</p>
<p class="links"><a href="#content">Watch it at the top of the page</a> · <a href="playground/index.html#vga">VGA example in the playground</a></p></article>
<article class="demo"><a class="thumb" href="listen.html"><img src="figures/v5-band.svg" width="800" height="300" alt="The three engines: chords on engine 0, melody, bass and counter-melody on engine 1, drums on engine 2, ten pins into one speaker"></a>{band}<h3>Audio</h3><p>The full eight bars of <i>Smooth Grooves</i>, rendered from the reference model’s output pins. Engine 2 makes the drums; its CRC unit generates the noise.</p>
<p class="links"><a href="listen.html">Piano roll</a> · {source("docs/band.md", "Arrangement and measurements")}</p></article>
<article class="demo"><span class="thumb">{bridge}</span><h3>Bridge {pending}</h3><p>{todo("demo-bridge", "One protocol in, another out, with the latency window calculated from tick counts and then measured. Not yet on this branch.")}</p>
<p class="links">{todo("demo-bridge-links", "Program and measurement links at the lock")}</p></article>
<article class="demo"><span class="thumb">{"".join(usb)}</span><h3>USB {pending}</h3><p>{todo("demo-usb", "Low-speed USB in firmware, decoded by sigrok in simulation. Not tried with a real device. Not yet on this branch.")}</p>
<p class="links">{todo("demo-usb-links", "Program and test links at the lock")}</p></article></div>'''


def front(render):
    text = (DOCS / "writeup.md").read_text()
    s = sections(text)
    timing_open, timing_folds = collapsible_paragraphs(s["The timing guarantee"], render)
    draws_md = s["Protocol draw results"].split("<!-- draws -->")
    maple_md = s["Maple Bus"].split("<!-- maple -->")
    verification = render(s["Verification"])
    repro_md = s["Limits and reproduction"]
    repro_paras = [p for p in repro_md.strip().split("\n\n")]
    # Anchors kept from the previous layout so older links still land in the right place.
    timing = ('<span id="serial-playground"></span><span id="the-timing-guarantee"></span>' + playground() + timing_open + f'<div class="collapsibles">{timing_folds}</div>')
    results = (render(draws_md[0]) + draw_results() + render(draws_md[1])
               + '<div class="collapsibles"><details id="maple-bus"><summary>Worked example: the Maple Bus checksum</summary>'
               + render(maple_md[0]) + maple() + render(maple_md[1]) + '</details></div>')
    proof = ('<p id="hardware-and-area">Hardware, area and the routed layout are on the <a href="reference.html#hardware-and-area">Reference page</a>.</p>'
             '<div class="collapsibles"><details id="verification"><summary>Verification notes in full</summary>' + verification + '</details></div>')
    repro = '<span id="limits-and-reproduction"></span>' + render("\n\n".join(repro_paras[1:]))
    limits = f'''<ul class="limits"><li>No silicon. Nothing here is a measurement on a manufactured chip.</li>
<li>The draw tested transmitters in simulation. Physical pin captures, receiver behaviour and interoperability with real devices remain unmeasured. {source("stranger/RECEIVE-PLAN.md", "Receive-test plan")}</li>
<li>FlexRay needs the host to supply data faster than the SPI port allows, so its transmit FIFO empties mid-frame.</li>
<li>The timing proof covers digital RTL edges. Physical clock-to-pad delay and glitch freedom on the routed chip are outside it.</li>
<li>Arbitrary host traffic, other engines’ activity, RAM contention and instruction-memory writes can change timing. <a href="isa.html">Manual</a></li>
<li>AI tools wrote the code, tests and documents. <a href="ai-usage.html">What checked them</a></li></ul>'''
    return (hero() + stats()
            + chapter(1, "Timing", "timing", "Edge times follow from the program", "Change byte B and compare the two traces.", timing)
            + chapter(2, "Evidence", "evidence", "What each check shows, and what it does not", "", evidence() + proof)
            + chapter(3, "Flexibility", "protocol-draw-results", "Protocols it was not designed for",
                      "Drawn at random after the hardware froze.", results)
            + chapter(4, "Demos", "demos", "Four programs on the same engines", "Each one is firmware only.", demos())
            + chapter(5, "Reproduce", "reproduce", "Run the checks", "From the repository root.", repro)
            + chapter(6, "Limits", "limits", "What is not shown", "", limits))
