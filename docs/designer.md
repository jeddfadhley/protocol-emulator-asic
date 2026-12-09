# Video designer

A local web page for designing the synthwave scene that Chronium draws on a VGA
monitor: sky, striped sun, scrolling grid, and black palm and car silhouettes.
Everything is point and click. The page saves a design file that the build command
(`python3 -m pemu.video DESIGN.json`, `sw/pemu/video.py`) turns into the chip's
programs and packet-RAM data.

## Open it

From the repository folder, run one line, then open http://localhost:8742/ in a browser:

    python3 tools/designer/serve.py

Ctrl+C in the terminal stops it. The page only listens on this computer.
`python3 -m http.server` from the repository folder also shows the page
(at `/tools/designer/`), but then the exact chip-model run is not available.
To use the chip programs from another checkout, add `--chip PATH`, for example
`--chip ../pemu-video2`.

## What is on the page

| Panel | What you do |
|---|---|
| Preview | The scene, animated at the monitor's 59.5 frames a second. Pause, scrub to a frame, set the clip length, save a frame as PNG. The note under it says after how many frames the animation repeats exactly |
| Colours | The 64 colours the chip can show (each of red, green and blue is off, 1/3, 2/3 or full). Click a colour box anywhere on the page first, then a colour here. No other colour can be chosen |
| Sky | A bar showing the sky gradient. Drag a stop up or down; double-click the bar to add a stop; click a stop to recolour it; delete the selected stop. "Smooth" dithers between neighbouring colours over 4 lines. The squares pattern (outline colour, thickness, size, fill, scroll) covers the sky only; the sun is drawn over it |
| Sun | The sun's own gradient bar (0 % = its top, 100 % = its bottom), then size, position, number of stripes, where they start, the height of the first and last stripe, and how fast they scroll down |
| Ground and grid | Horizon line, the ground gradient bar, grid colour, line spacing (the perspective constant), scroll speed, haze lines below the horizon and their colour |
| Silhouettes | Paint the left half of the palms and car on a grid of 5 x 5-pixel cells; the right half is the mirror image, shown live. Pen, eraser, "move a shape" (drag a whole palm or the car), brush size, shift everything by one cell, top line, load and save PNG (64 cells wide, one pixel per cell, dark = black) |
| Budget | Packet RAM, instruction words per engine, clocks per pixel, engines and host writes per frame against the chip's limits. A bar turns red when over. These are estimates made by the page; the exact run shows the build command's own figures |
| Exact chip model | "Run on the exact chip model" builds the real programs from the design (the build command's code, through `serve.py`) and runs them on `docs/playground/pemu.js`, the JavaScript copy of the cycle-accurate model that `sw/tests/test_playground.py` checks against `sw/pemu/model.py` clock by clock. It shows the frame the chip makes, a red map of every pixel that differs from the sketch, the count, and whether the VGA timing is clean. About 1 to 3 seconds a frame |

The top bar has Undo and Redo (also Ctrl+Z, Ctrl+Shift+Z), "Default design"
(the Chronium sunset drive), Load, Save, and "Export for the chip". The page keeps
the current design in the browser, so closing the tab loses nothing.

## Files

- **Save design** writes the design as JSON to the Downloads folder.
- **Export for the chip** first runs the exact chip model. If every pixel of the
  chip's frames matches the sketch and the timing is clean, the saved file also holds
  the SHA-256 of those frames (`"check"`), the same hashes the build command checks.
  If the exact run is not available or does not match, the page asks before saving
  without hashes; `python3 -m pemu.video DESIGN.json --store` adds them later.
- Designs go in `sw/designs/` for the build command. The default design is
  `tools/designer/designs/chronium-sunset-drive.json`.

The file format is the "scene" layout of the design file described in
`sw/pemu/video.py`. Unknown fields are refused, so the page writes only those fields.

## Code

| File | Role |
|---|---|
| `tools/designer/scene.js` | Checks a design, draws the sketch frame (one byte per pixel, the wire values the build command hashes), estimates the budget |
| `tools/designer/app.js`, `index.html`, `designer.css` | The page |
| `tools/designer/exact.js`, `worker.js` | Run the host's register writes on `pemu.js` in a Web Worker and decode the VGA wires the way a monitor does (from each HSYNC fall, pixel x is sampled 288 + 2x + 1 clocks later) |
| `tools/designer/serve.py` | Serves the page; `POST /api/build` returns the build command's register writes and budget for a design |
| `tools/designer/test_designer.js` | Quick test, below |

## Test

    node tools/designer/test_designer.js [--chip PATH]

Checks that the default design is valid and within budget, that saving and loading
it gives the same design and the same frames, that bad designs are refused with
a clear message, and that the sketch draws the sun, the mirrored silhouettes and a
moving grid. The last check runs the default design on the exact chip model and
compares the frames with the sketch pixel for pixel; it reports SKIP with the
reason until the build command draws scenes.

## Limits

- The sketch is the page's reading of the design format. The exact run is the
  check: a design is ready only when the exact run reports 0 differing pixels.
- The budget figures in the meter are estimates until the exact run shows the
  build command's figures.
