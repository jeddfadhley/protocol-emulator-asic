# DRAFT: PEMU video plan (2 min 50 s, plus a 30-second cut)

*Draft for the owner, who presents and films. Not linked from the other
docs. The bench plan ([bench-plan.md](../bench-plan.md)) is where each shot's
footage comes from; [lab-wiring.md](../lab-wiring.md) has the exact
wiring and scope settings.*

## The one rule for this video

**Say on screen what is real hardware and what is simulation.** Every shot
below has a label in its caption, one of:

- **REAL HARDWARE (FPGA):** the Basys 3 board running PEMU's own chip
  design (the same Verilog that was laid out), measured with real
  instruments. It is not the manufactured chip; no chip exists yet.
- **SIMULATION / BROWSER:** the model of the chip on a computer.

Judges will trust everything else more if this is never blurred. Never
say "the chip does X" over FPGA footage. Say "PEMU's design" or "PEMU,
running on an FPGA".

## Running order at a glance

| # | Time | Shot | Where | What it proves |
|---|------|------|-------|----------------|
| 1 | 0:00–0:20 | Scope persistence "ladder" | Lab | Data cannot move an edge (the promise, measured) |
| 2 | 0:20–0:35 | What PEMU is: chip layout + one line | Screen | Context: a chip that speaks protocols in firmware |
| 3 | 0:35–0:55 | Scope decodes SPI, I2C, serial | Lab | Real protocols, read by a third-party instrument |
| 4 | 0:55–1:10 | Laptop talks to PEMU through a USB-serial adapter | Lab | Real outside equipment, both directions |
| 5 | 1:10–1:35 | X-ray fingerprints three real USB-serial chips | Lab | PEMU measures other chips; a unique result |
| 6 | 1:35–1:55 | Cloning a TV remote | Home | A protocol nobody wrote: record and replay |
| 7 | 1:55–2:15 | VGA picture + music | Home | Flexibility: video and audio with no video or audio hardware |
| 8 | 2:15–2:30 | Browser playground and X-ray explorer | Screen | Judges can try it themselves in a minute |
| 9 | 2:30–2:50 | v5 ending (A) or alternative ending (B) | Screen / home | What is new in the final chip |
| 10 | 2:50–3:00 | End card | Screen | Where to look |

About 380 spoken words. At a relaxed pace that is 2 min 40 s of talking,
which leaves room for pauses on the scope shots. If the cut runs long,
drop shot 8 first, then shorten shot 7.

---

## The shots

### Shot 1. The promise, on a scope (0:00–0:20) — open with this

**Footage:** sitting 2a. Phone on a stand, filling the frame with the
RTB2004 screen. Start with persistence *cleared*, `lab uart-random` running.
Let the trace build up for about 8 seconds: thousands of random bytes pile
up into a clean ladder of vertical lines. Then cut to the 2 ns/div
screenshot (`2a_edge_spread.png`): the edge is still one thin line.

**Narration:**
> "This is a scope drawing thousands of random bytes on top of each other.
> Every byte is different. But every edge lands on the same grid of lines,
> 8.64 microseconds apart. Zoom right in, to two nanoseconds a square, and
> it's still one thin line.
> In PEMU, data decides *whether* a pin changes. Never *when*."

**Captions:**
- 0:01 `REAL HARDWARE (FPGA): PEMU's chip design on a Basys 3 · R&S RTB2004 scope, infinite persistence`
- 0:10 `Random data, 115,741 baud · every edge on a fixed 8.64 µs grid`
- 0:15 `2 ns/div: edge spread [2A SPREAD] ns (scope's own jitter)`
- 0:18 `Data decides whether a pin changes, never when`

**What it proves:** the promise, seen on a real instrument for the serial
transmitter. (The general statement, for every program, is a formal proof;
shot 10 points to it. Do not say the scope "proves" it for all programs.)

**Must get:** a steady, in-focus shot of the ladder building up, with no
reflections. This is the most important 20 seconds of the video. Film it
three times.

### Shot 2. What PEMU is (0:20–0:35)

**Footage:** screen recording: the chip layout picture
([figures/layout.jpg](../figures/layout.jpg)), slow zoom into the emu drawn in
metal ([figures/chip-art.jpg](../figures/chip-art.jpg)), then a 3-second flash
of the UART program source, 7 lines.

**Narration:**
> "PEMU is a chip for Tiny Tapeout that speaks hardware protocols in
> software. It has no serial block, no SPI block, no Ethernet block. Each
> protocol is a short program, from two instructions to sixty-four."

**Captions:**
- `PEMU · IHP 130 nm · 8x4 Tiny Tapeout tiles · layout signed off`
- `27 protocols, each a program of 2–64 instructions` [update if v5 adds more]
- `This is the whole serial transmitter`

### Shot 3. The scope reads PEMU's protocols (0:35–0:55)

**Footage:** sitting 2b. Three quick cuts of the scope's decoder bar, about
6 seconds each: SPI showing `P E M U 0 0 0 1` counting up, I2C showing
address 0x50 and "PEMU", serial showing `PEMU says hello`.

**Narration:**
> "Here the scope's own decoders, which we didn't write, read PEMU's
> output: SPI... I2C... and serial. Three protocols, one chip design, the
> same pins, just a different program."

**Captions:**
- `REAL HARDWARE (FPGA) · decoded by the scope, not by our software`
- `SPI 1 MHz` / `I2C 100 kHz (NACK: no device attached, expected)` / `Serial 115200 8N1`

**What it proves:** the signals are correct by an independent judge
(the scope's firmware), on real hardware.

### Shot 4. A real computer talks to PEMU (0:55–1:10)

**Footage:** sitting 2c. Wide shot: laptop, USB-serial adapter, jumper wires
to the Basys 3. Cut to the laptop screen: `PEMU says hello` scrolling in
the terminal. Then the presenter types a word; PEMU's decoder prints it back.

**Narration:**
> "And here a cheap USB-serial adapter, an ordinary laptop accessory, talks
> to PEMU both ways. PEMU sends; I type, and PEMU reads it."

**Captions:**
- `REAL HARDWARE: [ADAPTER MAKE] USB-serial adapter ↔ PEMU (FPGA)`
- `Laptop receives PEMU's text` / `PEMU decodes what I type`

### Shot 5. The timing X-ray on real chips (1:10–1:35)

**Footage:** sitting 2d. The three adapters lined up on the bench, labels
visible (FTDI, CH340, CP2102). Scope showing the deliberately damaged frames
going out (a glitch walking across a bit). Then the laptop: the three
X-ray maps side by side, with each fitted name.

**Narration:**
> "Because PEMU's edges can't move, it can damage a signal by an exact
> amount: a glitch this wide, at exactly this point in a bit. Then it
> watches where a chip stops understanding. The shape of that map gives
> away how the chip is built inside. Three different USB-serial chips,
> three different fingerprints."

**Captions:**
- `TIMING X-RAY · REAL HARDWARE: three commercial USB-serial chips`
- one per map: `[CHIP 1]: [X-RAY RESULT 1]`, `[CHIP 2]: ...`, `[CHIP 3]: ...`
- `No datasheet gives this; it's measured from timing alone`

**If the results are mixed:** show what was measured and caption it
honestly, e.g. `CH340: model says "unknown"; map shown as measured`. An
honest "unknown" is still a striking picture. If sitting 2d fails
entirely, replace this shot with the [X-ray explorer](../xray-explorer/index.html)
(screen recording) and caption it `SIMULATION`; move it into shot 8.

### Shot 6. Cloning a TV remote (1:35–1:55)

**Footage:** sitting 3a. Remote pointed at the IR receiver on the
breadboard, button pressed once. Laptop shows "recorded N edges". Then the
real remote goes down on the table, out of reach, and PEMU's IR LED turns
the TV on (or changes channel). Bonus 3 seconds: `fpga wire` on the remote
prints "NEC infrared".

**Narration:**
> "PEMU can also speak protocols nobody wrote. I press a button on my TV
> remote once. PEMU records every edge... and plays it back, carrier and
> all, exactly on time. The TV can't tell the difference."

**Captions:**
- `REAL HARDWARE (FPGA) · record: 12 instructions · replay with 38 kHz carrier: 15`
- `"What is this wire?" → NEC infrared` (only if it said so on the day)

### Shot 7. A picture and a tune (1:55–2:15)

**Footage:** sitting 3c. The monitor showing the PEMU VGA picture (the emu,
"PEMU", "HELLO"); the presenter changes the text from the laptop and it
updates. Then the speaker playing Ode to Joy, filmed close so the sound is
clear. Optional: a MIDI keyboard played live.

**Narration:**
> "It's not only for protocols. With no video hardware at all, two little
> programs draw a full 640 by 480 picture. And with no sound hardware, it
> plays music, the whole tune stored on the chip."

**Captions:**
- `REAL HARDWARE (FPGA) · 640×480 VGA from two short programs`
- `Ode to Joy · the laptop does nothing once it starts`

### Shot 8. Try it yourself (2:15–2:30)

**Footage:** screen recording, browser. The playground: the VGA example,
change the text, press Run, picture appears. Quick cut to the X-ray
explorer: drag the "sample tick" slider and the map reshapes.

**Narration:**
> "You can try all of this in your browser. Write a program, press Run,
> watch the pins. Or X-ray a simulated chip and move the sliders."

**Captions:**
- `SIMULATION · in your browser, nothing to install`
- `checked against the chip's reference model on every clock`

### Shot 9, ending A: v5 ships (2:30–2:50)

*Use only if v5 passed its 22 December go/no-go AND the classifier passed
its data gate AND it runs on the FPGA. Check [V5 STATUS] before filming.*

**Footage:** sitting-1 style shot at home: an unknown signal (the TV remote,
or the USB-serial adapter) wired into PEMU; the laptop prints the
classifier's verdict and margin. Cut to the v5 layout with the SRAM blocks
labelled.

**Narration:**
> "And the final chip goes one step further. It has real memory blocks, an
> Ethernet checksum built in, and a tiny neural network on the chip. Plug
> in a wire it has never seen, and it guesses the protocol in [32]
> microseconds, then loads the right decoder."

**Captions:**
- `v5: [N] SRAM macros · CRC-32 · [3] engines · on-chip protocol classifier`
- `REAL HARDWARE (FPGA): classifier says "[CLASS]" (margin [X])`
- `Accuracy: [V5 SIM ACCURACY]% simulated, [V5 REAL ACCURACY]% on real captures`

Be careful with words: say "guesses" or "triage", not "understands" or
"identifies any protocol".

### Shot 9, ending B: v5 without the classifier, or v4 is the entry (2:30–2:50)

**Option B1 (v5 ships without the classifier):**
> "The final chip swaps its memories for real SRAM: programs eight times
> longer and full-size Ethernet frames, with the Ethernet checksum on the
> chip. Every older program still runs unchanged, on the same clock tick."

Captions: `v5: SRAM program memory · 1,518-byte frames · CRC-32 on chip · every v4 program binary-identical`

**Option B2 (v4 is the entry):** use the stranger test instead:
> "And the real test of flexibility: a public random draw picked ten
> protocols for us. Fresh AI agents that had never seen PEMU wrote them
> from the manual alone. [STRANGER RESULTS: e.g. 'Eight of ten worked.']"

Captions: `Stranger test · protocols drawn by a public random beacon on 7 Dec 2026 · [STRANGER RESULTS]`

### Shot 10. End card (2:50–3:00)

**Footage:** static card over the chip-art emu.

**Narration:**
> "That data can't move an edge isn't just a scope picture: it's proven,
> for every program. Everything here can be rerun from the repository."

**Card text:**
```
PEMU: data decides whether a pin changes, never when.
Proven formally · 129 chip tests · 59/59 hand-planted bugs caught · 90% of 300 machine-made bugs
Real hardware: Basys 3 FPGA. Silicon: not yet made.
github.com/jeddfadhley/protocol-emulator-asic
Built by [OWNER NAME] with Claude (Anthropic); see docs/ai-usage.md
```

---

## The 30-second cut

For social media or if the form asks for a short clip. Shots 1, 3, 6, 7, card.

| Time | Shot | Narration |
|------|------|-----------|
| 0:00–0:10 | Ladder building up on the scope | "Thousands of random bytes, every edge on the same grid. In PEMU, data decides whether a pin changes, never when." |
| 0:10–0:16 | Scope decoder bar: SPI, I2C, serial (2 s each) | "One chip design, any protocol, just a different program." |
| 0:16–0:22 | Remote recorded, then PEMU turns the TV on | "It even clones protocols nobody wrote." |
| 0:22–0:27 | VGA picture, music audible | "Video and music, with no video or audio hardware." |
| 0:27–0:30 | End card | "PEMU, for Tiny Tapeout." |

Caption throughout: `Real hardware: PEMU's design on an FPGA`.

---

## Filming tips (for a first-time presenter)

**Phone and framing**
- Phone on a stand or a stack of books. Never handheld for the scope:
  any shake hides the thin lines that are the whole point.
- Landscape, 1080p at 30 fps (4K if the phone has space; it allows
  cropping later). Lock focus and exposure: on iPhone, press and hold on the
  scope screen until "AE/AF LOCK" appears; on Android, tap and hold.
- Scope screens flicker and reflect. Turn off the lab light directly above,
  angle the phone slightly so you don't see yourself in the screen, and
  lower the phone's exposure until the trace isn't blown out.
- **Also save a screenshot from the scope itself** (Save/Recall → Screenshot)
  for every scope shot. Use the phone video for the "it's building up live"
  moment and the screenshot for the crisp hold. Both together look best.
- Before each take, wipe the scope screen and clear persistence.
- Film each shot at least twice, plus 5 seconds of silent "b-roll" (wide shot
  of the bench, hands plugging a wire) for cutting.

**Screen recording**
- Mac: Cmd+Shift+5 → "Record Selected Portion", just the browser window.
  Options → turn on "Show Mouse Clicks".
- Browser zoom 125–150% so text is readable on a phone; close other tabs;
  hide bookmarks bar; dark or light, but the same for all screen shots.
- Terminal: font size 18 or larger, a short window (about 20 lines).
- Record at least 3 seconds of stillness before and after each action.

**Audio**
- Record narration separately, after filming, in a quiet small room
  (a wardrobe full of clothes or under a duvet works well). Phone's Voice
  Memos app, phone 20–30 cm from your mouth, slightly to the side.
- Read each shot's lines as a separate take. Smile slightly; slow down more
  than feels natural. Pause after the key line in shot 1.
- Keep the real sound only where it matters: the music in shot 7, the TV
  click in shot 6. Turn it down under the narration elsewhere.
- No background music under the scope shots; if any, very quiet and only
  under shots 7–8.

**Editing**
- Any free editor (iMovie, CapCut, DaVinci Resolve). Put captions in the
  same corner, same font, every time. Make the REAL HARDWARE / SIMULATION
  label a consistent colour (e.g. green for hardware, blue for simulation).
- Export 1080p MP4. Upload unlisted to YouTube (or as the form asks);
  put the link in `VIDEO_URL` in `docs/site/build_site.py` and in the
  submission form.
- Before uploading, watch it once on a phone with sound off: the captions
  alone should tell the story.

## Before filming: checklist

- [ ] [2A SPREAD], [ADAPTER MAKE], [CHIP n]/[X-RAY RESULT n] filled in from the bench results
- [ ] Decide ending A, B1 or B2 from [V5 STATUS] (after 22 Dec go/no-go) and [STRANGER RESULTS]
- [ ] Protocol count in shot 2 matches the final write-up
- [ ] Every caption has its REAL HARDWARE or SIMULATION label
- [ ] Nothing says "the chip" over FPGA footage
