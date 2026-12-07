# Media for the video and write-up

Ready-made visuals for the shot list in `docs/drafts/video-script.md`. Everything
here is **SIMULATION / BROWSER** material or a graphic. None of it is real-hardware
footage. All video is 1920x1080 H.264 MP4. Each GIF is a smaller copy for the web
(under 8 MB).

## audio/ (music, SIMULATION)

`smooth-grooves-band.wav` (and an `.mp3` copy for the website's listen
page): *Smooth Grooves*, an original composition of mine, played by the
PEMU band (docs/band.md). It is rendered from the reference model's pin
output by `sw/board/midi2pemu.py`, which also checks that every pin played
exactly what it was given. The drums were transcribed from a drum loop
recording by `sw/board/drums2midi.py`.

    python3 sw/board/midi2pemu.py --band --chord-part sw/board/songs/smooth-grooves-band/chords.mid \
        --bass-part sw/board/songs/smooth-grooves-band/bass.mid --melody-part sw/board/songs/smooth-grooves-band/trumpet.mid \
        --counter-part sw/board/songs/smooth-grooves-band/sax.mid --drum-part sw/board/songs/smooth-grooves-band/drums.mid \
        --wav docs/media/audio/smooth-grooves-band.wav

## clips/ (screen captures and animations)

| File | Length | What it is | Use in |
|---|---|---|---|
| `xray-paint-live.mp4` / `.gif` | 15 s | X-ray explorer: "Run again" pressed, both maps paint live, then the "Cells matching prediction" counter (2,790 / 2,790) is outlined | Shot 8 (or 5 fallback) |
| `xray-receivers-sliders.mp4` / `.gif` | 40 s | Switches between the three simulated receivers with the sample instants shown, then sweeps the sample-tick and clock-error sliders | Shot 8 |
| `playground-vga.mp4` / `.gif` | 26 s | Playground VGA example: text typed (TT / HI), Run, picture redraws; emu off; back to PEMU / HELLO | Shot 8 |
| `playground-uart.mp4` / `.gif` | 17 s | Playground serial example: types "Hello, judges!", Run, engine 1 receives it, waveform zooms in to single bits | Shot 8 |
| `judges-scroll.mp4` / `.gif` | 34 s | Smooth scroll of the judges' page, top to bottom | Optional B-roll |
| `promise-data-never-moves-an-edge.mp4` / `.gif` | 13.5 s | Animated explainer: two bytes ('P', 'E') drawn, the 8.64 µs grid drops in, then 160 bytes pile up into a ladder; "882 edges, 0 off the grid" | Shot 1 (after the scope) or the write-up |
| `promise-data-never-moves-an-edge-still.png` | | Last frame of that animation | Write-up figure |
| `v5-recogniser-pipeline.mp4` / `.gif` | 15 s | v5 recogniser pipeline: listen → fingerprint → tiny network → load decoder → decoder confirms / "not sure". Marked "v5 · work in progress" | Shot 9 ending A |
| `v5-recogniser-pipeline-still.png` | | Last frame of that animation | Write-up figure |

The waveforms in the promise animation are **real model traces**. `src/gen_traces.py`
runs `sw/programs/uart_tx.pasm` on `sw/pemu`'s reference model once per byte. It uses
the `lab uart-random` setup: CLKDIV 53, 432 clocks a bit at 50 MHz, 115,741 baud. It
checks that every edge falls a whole number of bits after the start edge, and asserts
this before it writes `src/traces.json`.

**Before using the browser clips:** the X-ray and playground captures were made
with the CPU slowed down (6–8× for the paint clip and the playground, 3× for the
receiver/slider clip), so the painting is visible. Their "Time" / "in … ms" readouts
are therefore several times the real speed: on a normal laptop the X-ray map takes
under 2 s. Crop the readouts out, or don't mention them. A red outline marks the
control being changed, because there is no mouse cursor in a headless browser.

## cards/ (PNG, 1920x1080)

The site's style: "Ink & Paper" colours, with Archivo, Source Serif 4 and JetBrains
Mono fonts. Green = real hardware, blue = simulation, rose = v5.

- Full-screen, opaque: `card-title`, `card-real-hardware`, `card-simulation`,
  `card-numbers` (180/180 · 56/59 · 33/33), `card-v5`, `card-end`.
- Corner tags, transparent (keep one on screen for the whole shot):
  `tag-real-hardware`, `tag-simulation`, `tag-v5`.
- Lower thirds, transparent: `lt-real-hardware`, `lt-simulation`,
  `lt-simulation-browser`, `lt-180-tests`, `lt-56-59-bugs`, `lt-33-sigrok`, `lt-v5`,
  and captions for individual shots that have no placeholders: `lt-shot1-scope`,
  `lt-shot1-grid`, `lt-shot1-promise`, `lt-shot3-decoders`, `lt-shot5-xray-sim`,
  `lt-shot6-remote`, `lt-shot7-vga`, `lt-shot7-music`.

The headline numbers come only from `docs/engineering-log.md` (2026-12-05):
- 180/180 outside AI tests pass on the RTL (round 1: 60/60, round 1b: 120/120).
- Those tests catch 56/59 planted bugs (95%).
- The real sigrok-cli and the stand-in agree on 33/33 decoder runs.

`card-end` uses these numbers instead of the draft script's "60/60 planted bugs",
which the log now says was overstated. Captions that still contain `[PLACEHOLDERS]`
in the script were not made.

## print/

- `lab-checklist.pdf`: one A4 page made from `docs/lab-wiring.md`, with tick boxes and
  blanks for the measured values, to take to the lab. `lab-checklist.png` is the same
  page as an image. If the checklist and `lab-wiring.md` disagree, `lab-wiring.md` is
  right.

## src/ (how to remake everything)

```
D=/tmp/pemu-media; python3 docs/site/build_site.py $D/site viewer
mkdir -p $D/site/mediasrc && cp docs/media/src/*.html $D/site/mediasrc/
python3 docs/media/src/gen_traces.py . $D/site/mediasrc/traces.json 160
python3 -m http.server 8765 -d $D/site &          # the scripts expect this port
cd docs/media/src
python3 rec_xray.py $D/out                       # X-ray clips
python3 rec_play.py $D/out vga uart judges       # playground + judges clips
python3 -c "import cdp; cdp.render_animation('http://localhost:8765/mediasrc/promise.html', 13.5, '$D/f1', 'promise.mp4', 'promise.gif')"
python3 -c "import cdp; cdp.render_animation('http://localhost:8765/mediasrc/pipeline.html', 15, '$D/f2', 'pipeline.mp4', 'pipeline.gif')"
```

Cards: open `cards.html?c=<name>` (the names are in `CARDS` in the file) and take a
screenshot at 1920x1080 with a transparent default background (see `cdp.still`). The
checklist is `lab-checklist.html` printed to PDF at A4. Everything needs Google
Chrome, Python's `websocket-client`, and ffmpeg. The judges' page was captured on
2026-12-05; run `rec_play.py … judges` again after that page changes.
