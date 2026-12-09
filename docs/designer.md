# Video designer

A local web page for designing the synthwave scene that Chronium draws on a VGA
monitor: sky, striped sun, scrolling grid, a road with a dashed centre line, a row of
palms getting smaller toward the horizon, and the car seen from behind.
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
| Sky and sun | Sky colour, horizon line, the sun's own gradient bar (drag a stop, double-click to add one, click a stop to recolour it), size, position, number of stripes, where they start, first and last stripe height, stripe scroll |
| Ground and grid | Ground and grid colours, how many grid lines, scroll speed (slow, medium, fast), haze lines under the horizon, converging lines that make squares |
| Road | Width at the bottom, vanishing point (even, 160-480), centre line on/off and its colour. The chip draws the road in the sky colour with grid-colour edges and a 2-pixel centre line whose dashes move with the grid; the palette greys out centre-line colours the chip cannot make (they must keep the sky's low green and low blue bits) |
| Palm row | Palms each side, where the nearest stands, where the row aims on the horizon, its size (even cells), spacing, motion. One palm bitmap is drawn with a smaller even cell for each palm further away, mirrored on the right. A red warning lists every line where engine 2 could not draw the layout (objects must come left to right, 16 px apart, with no sun or road edge inside a palm); "Use the nearest legal layout" fixes it |
| Car | On/off, cell size, bottom line, light colour |
| Painter | Draw the car (left half; the right half is its mirror, shown live) or the palm. Black, light colour (car only) and eraser; add or remove rows and columns; start from a ready-made shape (three cars, three palms); load and save PNG (one pixel per cell, dark = black, red = light) |
| Budget | Packet RAM, instruction words per engine, objects engine 2 starts on one line, clocks per pixel, engines and host writes per frame against the chip's limits. A bar turns red when over. The exact run adds the build command's own figures |
| Exact chip model | "Run on the exact chip model" builds the real programs from the part of the design the chip draws today (the build command's code, through `serve.py`) and runs them on `docs/playground/pemu.js`, the JavaScript copy of the cycle-accurate model that `sw/tests/test_playground.py` checks against `sw/pemu/model.py` clock by clock. It shows the chip's frame, a red map of every pixel that differs from the sketch of the same design, the count, whether the VGA timing is clean, and the parts left out because the chip does not draw them yet. About 1 to 3 seconds a frame |

Controls marked **sketch only** are not drawn by the chip programs yet. The sketch shows
them with the rules fixed in the design format, so they can be designed now.

The top bar has Undo and Redo (also Ctrl+Z, Ctrl+Shift+Z), "Default design"
(the Chronium sunset drive), Load, Save, and "Export for the chip". The page keeps
the current design in the browser, so closing the tab loses nothing.

## Files

- **Save design** writes the whole design as JSON to the Downloads folder, including the
  sketch-only parts.
- **Export for the chip** writes `NAME-chip.json`: the part the chip draws today. It first
  runs the exact chip model; if every pixel matches the sketch and the timing is clean, the
  file also holds the SHA-256 of those frames (`"check"`), the same hashes the build command
  checks. Otherwise the page asks before saving without hashes;
  `python3 -m pemu.video DESIGN.json --store` adds them later.
- Designs go in `sw/designs/` for the build command. The default design is
  `tools/designer/designs/chronium-sunset-drive.json`.

The file format is the "scene" layout of the design file described in
`sw/pemu/video.py`. Unknown fields are refused, so the page writes only those fields.

## Code

| File | Role |
|---|---|
| `tools/designer/scene.js` | Checks a design, draws the sketch frame (one byte per pixel, the wire values the build command hashes) with the chip's pixel rules, counts the budget, splits off the part the chip draws today |
| `tools/designer/presets.js` | Ready-made cars and palms |
| `tools/designer/app.js`, `index.html`, `designer.css` | The page |
| `tools/designer/exact.js`, `worker.js` | Run the host's register writes on `pemu.js` in a Web Worker and decode the VGA wires the way a monitor does (from each HSYNC fall, pixel x is sampled 288 + 2x + 1 clocks later) |
| `tools/designer/serve.py` | Serves the page; `POST /api/build` returns the build command's register writes and budget for a design |
| `tools/designer/test_designer.js` | Quick test, below |

## Test

    node tools/designer/test_designer.js [--chip PATH]

Checks that the default design is valid and within budget, that saving and loading
it gives the same design and frames, that bad designs are refused with a clear message,
that the sketch reproduces the build command's stored frame hashes of
`sw/designs/synthwave.json`, and that it draws the car's light bar mirrored and palms
that shrink with distance. The last check runs the default design on the exact chip
model and compares the frames with the sketch pixel for pixel, for the part the chip
draws today; it reports SKIP with the reason when the checkout has no scene programs.

## Limits

- The exact run is the check: a design is ready only when it reports 0 differing pixels.
  Sketch-only parts are not in that check until the chip draws them.
- RAM and the line records follow the build command's rule; the instruction words for
  sketch-only parts and the objects-per-line limit are estimates.
