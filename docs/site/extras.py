"""Render the Extras gallery with the descriptions and evidence from extras.md."""
import re
from html import escape

from components import DOCS, ROOT, digital_path, svg

ASSETS = [
    "media/audio/smooth-grooves-band.mp3", "figures/v5-band.svg", "media/clips/xray-paint-live.mp4",
    "media/render/pemu-v5-hero-1200.webp", "media/render/pemu-v5-hero-2400.jpg",
    "media/render/pemu-v5-layout-top-1200.webp", "media/render/pemu-v5-layout-top-2400.jpg",
    "media/print/lab-checklist.png", "media/print/lab-checklist.pdf",
    "figures/v5-recogniser-split.svg", "figures/vga-frame.png", "figures/ethernet.svg", "figures/can-ack.svg",
    "figures/chip-art.jpg", "figures/v5-timing.svg", "figures/v5-who-did-what.svg",
]


def image(path, alt, caption, target=None):
    return (f'<figure class="extra-image"><a href="{target or path}"><img loading="lazy" '
            f'src="{path}" alt="{escape(alt)}"></a><figcaption>{escape(caption)}</figcaption></figure>')


def renders(viewer):
    stills = []
    for name, height, label, alt in [
        ("hero", 675, "Three-quarter view", "Angled view of the gold power straps above the blue and copper signal wiring"),
        ("layout-top", 510, "Top view", "The routed tile seen from above with four rectangular SRAM macros along the bottom"),
    ]:
        prefix = f"media/render/pemu-v5-{name}"
        stills.append(f'<a href="{prefix}-2400.jpg"><figure><img src="{prefix}-1200.webp" width="1200" '
                      f'height="{height}" alt="{alt}"><figcaption>{label} <span>2,400 px</span></figcaption></figure></a>')
    link = '<a href="viewer.html">Open the 3D viewer</a>' if viewer else ''
    return '<div class="render-gallery">' + "".join(stills) + '</div>', link


BAND = '''<div class="media"><audio controls preload="metadata" aria-label="Smooth Grooves"
id="band-audio" src="media/audio/smooth-grooves-band.mp3"></audio>
<div data-band="smooth-grooves" data-audio="band-audio"></div>
<noscript><img src="figures/v5-band.svg" alt="The three engines playing chords, bass, melody and drums"></noscript></div>'''

MIDI = '''<figure class="midi-preview"><figcaption>Gut Genug · three simulated voices</figcaption>
<div id="midi-example"></div><label hidden id="midi-control">Playhead
<input id="midi-playhead" type="range" min="0" step="0.1" value="0"></label>
<noscript><a href="midi/index.html">Open the MIDI converter</a></noscript></figure>
<script>
document.addEventListener("DOMContentLoaded", () => {
  const song = PemuViz.songFrom(PEMU_SONGS["gut-genug"]);
  const slider = document.getElementById("midi-playhead");
  const preview = new PemuViz.Viz(document.getElementById("midi-example"), {
    song, voices: 3, mode: "voices", conv: Midi2Pemu.convert(song, 3),
    seek: seconds => { slider.value = seconds; preview.draw(Number(slider.value)); }
  });
  slider.max = preview.length;
  slider.addEventListener("input", () => preview.draw(Number(slider.value)));
  document.getElementById("midi-control").hidden = false;
});
</script>'''

XRAY = '''<figure class="media"><video controls playsinline preload="metadata" poster="xray-poster.jpg"
aria-label="Timing X-ray glitch sweep" src="media/clips/xray-paint-live.mp4"></video>
<figcaption>Measuring a simulated UART receiver, one glitch at a time.</figcaption></figure>'''


def bit_errors():
    # Zoom in on the adjacent and spaced flips in the bert_errors regression.
    bits = "".join(f'<span class="{"flipped" if i in (300, 306, 307) else "clean"}">{i}</span>'
                   for i in range(299, 308))
    return ('<figure class="error-preview"><figcaption>Bit positions in the simulated stream</figcaption>'
            '<div class="error-bits" role="img" aria-label="Bits 299 to 307. The tester reports flips '
            f'at bits 300, 306 and 307.">{bits}</div><span class="error-key">Reported bit error</span></figure>')


def capture_results():
    return ('<figure class="capture-preview"><figcaption>Correct family on 362 held-out windows</figcaption>'
            '<dl><dt>Before tuning</dt><dd><meter min="0" max="100" value="23.5">23.5%</meter>23.5%</dd>'
            '<dt>After tuning</dt><dd><meter min="0" max="100" value="46.1">46.1%</meter>46.1%</dd></dl></figure>')


def replay():
    # Start at the first rising edge in replay_min_gap. Subsequent intervals
    # are seven, eight, six clocks, repeated; the test compares the intervals.
    edges = [(0, 1), (7, 0), (15, 1), (21, 0), (28, 1), (36, 0), (42, 1)]
    curves = []
    for y, label, color in [(18, "Record", "#943350"), (70, "Replay", "#255e86")]:
        curves.append(f'<text x="12" y="{y + 16}">{label}</text>'
                      f'<path d="{digital_path(edges, 0, 46, 82, 402, y, 22)}" fill="none" stroke="{color}" stroke-width="3"/>')
    figure = svg(420, 113, "Recorded and replayed traces aligned at their first rising edge", "".join(curves))
    return '<figure>' + figure + '<figcaption>Minimum-gap replay test, aligned at the first rising edge.</figcaption></figure>'


def recorder_listing():
    listings = []
    for filename, label in [("edge_stamp_min", "Solver result · 3 instructions"), ("edge_stamp", "Original · 4 instructions")]:
        instructions = (ROOT / "sw/programs" / (filename + ".pasm")).read_text().splitlines()
        lines = [line.split(";")[0].strip() for line in instructions]
        listing = "\n".join(escape(line) for line in lines if line and not line.startswith(".program"))
        listings.append(f'<details{" open" if not listings else ""}><summary>{label}</summary><pre>{listing}</pre></details>')
    return '<div class="recorder-listings">' + "".join(listings) + '</div>'


def extras(render, viewer):
    # Full-size links and tool actions stay within the artifact. render() checks
    # that each repository link in the Markdown exists before pinning its URL.
    media = {
        "layout-renders": renders(viewer),
        "the-band": (BAND, '<a href="media/audio/smooth-grooves-band.mp3">Open the recording</a>'),
        "midi-instruments": (MIDI, '<a href="midi/index.html">Open the MIDI converter</a>'),
        "neural-signal-recogniser": (image("figures/v5-recogniser-split.svg", "Engine programs use 477, 494 and 464 of 512 words", "Instruction memory used by the three programs."), ''),
        "timing-instruments": (XRAY, '<a href="xray-explorer/index.html">Open the X-ray explorer</a>'),
        "bit-error-rate-tester": (bit_errors(), ''),
        "what-is-this-wire": (capture_results(), ''),
        "can-bus-receiver": (image("figures/can-ack.svg", "The transmitter releases the bus while PEMU drives the acknowledgement bit", "CAN bus levels around the acknowledgement."), '<a href="new-protocols.html">Browse the firmware catalogue</a>'),
        "vga-video": (image("figures/vga-frame.png", "Emu and the words PEMU and HELLO on a simulated VGA display", "One frame from RTL simulation."), '<a href="playground/index.html#vga">Run the VGA example</a>'),
        "record-and-replay": (replay(), ''),
        "ethernet-and-a-timed-reply": (image("figures/ethernet.svg", "Manchester-coded preamble, frame delimiter and destination address on the transmit pair", "10BASE-T transmitter waveform."), ''),
        "the-shortest-edge-recorder": (recorder_listing(), ''),
        "fpga-bench": (image("media/print/lab-checklist.png", "Printable Basys 3 and oscilloscope wiring checklist", "Basys 3 bench checklist.", "media/print/lab-checklist.pdf"), '<a href="media/print/lab-checklist.pdf">Open the printable checklist</a>'),
        "chip-art": (image("figures/chip-art.jpg", "Emu, sun, egg and lettering drawn in the metal of the v4 chip", "Metal artwork on the v4 layout."), ''),
        "closing-timing": (image("figures/v5-timing.svg", "Slow-corner setup slack across the successive timing repairs", "Slow-corner setup timing through four v5 builds."), ''),
        "design-and-review-log": (image("figures/v5-who-did-what.svg", "Roles of the owner, code authors, reviewers and tests", "Roles recorded in the development log."), ''),
    }
    document = (DOCS / "extras.md").read_text().strip()
    introduction, *groups = re.split(r"^## (.+)$", document, flags=re.M)
    aliases = {"3D layout renders": "layout-renders", "Timing X-ray explorer": "timing-instruments"}
    def anchor(label):
        return aliases.get(label, re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-"))

    def entry(label, markdown, depth):
        key = anchor(label)
        visual, action = media.pop(key)
        paragraph, evidence = markdown.strip().split("\n\n")
        sources = render(evidence).removeprefix("<p>").removesuffix("</p>")
        return (f'<article id="{key}" class="extra-entry"><div class="extra-copy">'
                f'<h{depth}>{escape(label)}</h{depth}>{render(paragraph)}</div>{visual}'
                f'<div class="extra-links">{action}<div>{sources}</div></div></article>')

    sections = []
    shortcuts = []
    for title, markdown in zip(groups[::2], groups[1::2]):
        key = anchor(title)
        shortcuts.append(f'<a href="#{key}">{escape(title)}</a>')
        _, *cards = re.split(r"^### (.+)$", markdown, flags=re.M)
        if not cards:
            sections.append(entry(title, markdown, 2))
            continue
        articles = "".join(entry(label, body, 3) for label, body in zip(cards[::2], cards[1::2]))
        sections.append(f'<section id="{key}" class="extra-section"><h2>{escape(title)}</h2><div class="extra-grid">{articles}</div></section>')
    if media:
        raise ValueError(f"Missing gallery entries in extras.md: {', '.join(media)}")
    return ('<div class="extras"><header class="extras-intro">' + render(introduction) +
            '<nav aria-label="On this page">' + "".join(shortcuts) + '</nav></header>' + "".join(sections) + '</div>')
