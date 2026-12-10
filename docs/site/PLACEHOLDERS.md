# Site placeholders to settle at the lock

Branch `site-chronium` (design 1b, "readable dark"). Every number or sentence that the redesign wrote
itself, rather than rendering from `docs/writeup.md`, is wrapped in
`<span class="todo-lock" data-todo="KEY">` and shows a dashed amber outline. To find them in a build:

```sh
python3 docs/site/build_site.py /tmp/site && grep -oh 'data-todo="[^"]*"' /tmp/site/*.html | sort | uniq -c
```

When every value below is confirmed against the lock commit, delete the `.todo-lock` rule in
`report.css` (one line) or remove the spans.

## Numbers and text marked `data-todo`

Site structure (9 Dec): `index.html` (landing), `writeup.html` (all of `docs/writeup.md`), `verification.html`,
`results.html`, `demos.html`, `reference.html`. Every headline number on these pages comes from one dict, `N` in
`docs/site/sitenums.py`, with its source in a comment; each is shown as `<span class="todo-lock" data-todo="KEY">`.
Change a value there and every page and the meta description follow. Free-text placeholders written in `front.py`:

| Key | Text | Action at the lock |
|---|---|---|
| `draw-total`, `draw2-model`, `draw2-rtl` | 18 of 20; 10 of 10; 9 of 10 | One blind headline: owner decides after Round 3 |
| `signoff-*`, `run-clock` | 66 MHz, +0.62 ns, run 48222617918; runs at 50 MHz | Replace with the lock commit's gds run |
| `pad-neg`, `pad-run` | 48 negative checks, formal-pads 48057862405 | Rerun on the lock commit |
| `fpga`, `fpga-hero`, `fpga-run` | Runs on a Basys 3, bring-up and self-test pass; traces pending | Update with tonight's board results |
| `gl-timed` | No complete timed gate-level run recorded | Update when gl-timed is green on the lock |
| `hero-video`, `demo-video`, `demo-video-long` | VGA scene captions | Replace with the shipped scene and its test |
| `bridge-*` | 1,984 to 1,989 clocks; 1,160 frames; board pending | Confirm on the lock |
| `REV` in `components.py` | 05ab6850 (lock commit) | Set to the submission tag |

`build_site.py --update-summary` is disabled: the write-up keeps its own draw summary. HTML comments
(LOCK notes) are stripped from every built page.

## Not marked inline

- Numbers inside text rendered from `docs/writeup.md` (timing guarantee, draw results, Maple example,
  verification notes, reproduction commands). They are unchanged from `main`; update the Markdown source.
- `REV = "6053262"` in `components.py` pins every evidence link to an old commit. Point it at the lock tag.
- Logo atomic number "68" and mass "50.00" in `brand/lockup.png`, `brand/tile-64.png`, the favicons and
  `apple-touch-icon.png`. They come from the brand generator kept outside this repository (`NUMBER`, `MASS_OPTIONS`); rerun and copy.
- `og.jpg` (social card): poster frame + name + one line, rendered 9 Dec; redo with the shipped scene.
- Hero video: `docs/media/video/synthwave.mp4` and `synthwave-poster.png` are a placeholder made from the
  preview GIF (nearest-neighbour 2×, H.264). Replace with the shipped scene's recording.
- The playground page title still says "PEMU Playground" (its own template, `docs/playground/template.html`).
  The site name filter (`rename()` in `build_site.py`) only touches Markdown rendered by the site builder.

## Cuts (approved by the owner 9 Dec, applied)

| Item | Done |
|---|---|
| `judges.html` | Redirects to `index.html#evidence` |
| `extras.html`, `instruments.html` | Redirect to `reference.html` |
| Neural recogniser, "What is this wire?", X-ray explorer, bit-error-rate tester, shortest edge recorder | Removed from the site; `xray-explorer/index.html` redirects to `reference.html` |
| Band, MIDI, listen | Moved off `main` (owner, 10 Dec): `listen.md`, `band.md` and the MIDI page are in the owner's private folder; the Audio card on Demos is gone. `band.html`, `midi/index.html` and `listen.html` redirect to `demos.html`. The music firmware (`sw/`) and the piano-roll data that tests check (`docs/midi/*.js`) stay |
| CAN, VGA, record/replay, Ethernet | Short entries under "More firmware" on `reference.html` (from `docs/extras.md`, now trimmed to these and the layout renders) |

Redirects are listed in `RETIRED` in `build_site.py`. The Markdown files `judges.md` and `instruments.md` stay in the repo unchanged.

## STAGE2-TODO

Done on `site-chronium`:
- Cuts above; footer is Reference, Verification records, AI use, Audio, GitHub. Link check clean except the playground's own `#uart`/`#vga` hash routes (handled by its script).
- Playground template renamed to Chronium and switched to the dark tokens (`docs/playground/template.html`, regenerated `index.html`; `sw/tests/test_playground.py` passes).
- Piano roll (`docs/midi/band-viz.js`) recoloured for the dark page.
- `docs/figures/make_v5_figures.py`: dark palette (same values as the site tokens), square boxes, chip name Chronium; all its SVGs regenerated. Area chart regrouped to six categories per bar.
- Seek track contrast: unplayed `--track` #77707F is 4.1:1 on the page, 3.6:1 on cards (`check_contrast.py`).
- Audio card thumbnail is the band figure.

Left:
1. Placeholders in the table above: confirm or replace at the lock; then delete the `.todo-lock` rule.
2. `REV` in `components.py` -> lock tag. Logo number/mass, `og.jpg`, hero video (replace the preview clip with the shipped scene).
3. Bridge and USB cards: fill in when the demos and their tests are on the shipping branch, or drop the cards.
4. `docs/figures/make_figures.py` (`can-ack.svg`, `ethernet.svg`) and `make_xray_figures.py` PNGs still light; no longer shown on the site, used only by Markdown docs on GitHub.
5. Light twin of the figures for a printed write-up or README (owner decision 5): not made. Figures now carry a dark background on GitHub too.
6. Some boxes in `make_v5_figures.py` pass an explicit corner radius (pinout chip box, the "x 3" badge); make them square if wanted.
7. Playground canvases: check trace and grid colours on the dark tokens by eye at phone width; the timeline and register table were checked only at 1440 px.
8. Re-record clips that show the old design (`docs/media/clips/*`), if any are linked.
9. Checks not done: Safari, Firefox, screen reader, colour-blindness simulator; the live-site check after merge.

## Judges page (`judges.html`, from `docs/judges.md`; branch `judges-kit`)

`{{KEY}}` in `docs/judges.md` shows on the site as an amber `todo-lock` mark reading "pending". The list is also in the
comment at the top of `docs/judges.md`.

| Key | What goes there |
|---|---|
| `RUN_MAIN_PADS` | formal-pads run on the tagged main commit (lock candidate: 48342880770) |
| `RUN_MAIN_LONG` | lockstep-long run on main (lock candidate: 48377560550) |
| `RUN_MAIN_SIGROK` | sigrok run on main (draw 2: 47897966685) |
| `RUN_MAIN_REPRO` | reproduce run on main |
| `RUN_MAIN_DOCS` | docs run on main (write-up PDF artifact) |
| `TAG` | lock tag |

The expected outputs of the five checks were measured on release-prep 6eb4ebcf (Mac, 9 Dec); rerun on the tag.
`writeup.pdf` is built by `tools/writeup_pdf.py` in the pages workflow (and as the `writeup-pdf` artifact of `docs`).
