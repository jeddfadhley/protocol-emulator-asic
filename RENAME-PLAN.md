# Public chip rename to Chronium

Use **Chronium** for the chip and **Chronium v5** where the version matters. The inventory records 426 RENAME and 667 KEEP occurrences at `v5-final` (`65634bd2c4ec`). It counts repeated mentions separately, including a source string and its checked-in generated copies. The underlying fabric, software interfaces and evidence are outside the public-name change.

## Metadata and compatibility

| Location | Action in the rename |
| --- | --- |
| `info.yaml:3` | Set the public project title from “Protocol Emulator” to “Chronium”. This is a metadata update beyond the literal search. |
| `info.yaml:6` | The description already says “Programmable protocol emulator” and contains no old name. Keep that functional description. |
| `docs/drafts/submission-answers.md:25` | Replace the entire project-name answer “PEMU (Protocol EMUlator)” with “Chronium”. The old acronym expansion would be misleading. |
| `info.yaml:14` | KEEP `tt_um_jeddfadhley_protocol_emu`. The same identity selects the viewer artifacts at `docs/site/build_site.py:127`, names the top and hashed files at `docs/figures/v5-area.json:3,9–12`, and appears in the tool usage example at `tools/speed_depth.py:7`. It contains no literal `pemu`. |
| `docs/instruments.md:183` | KEEP the command `python3 -m pemu.xray_cli self --sim`. RENAME the chip in the explanatory shell comment on the same line. |
| `docs/fpga.md:793` | KEEP the four ASCII bytes `PEMU` returned by the FPGA bridge’s `I` command. The host reads four bytes. Apply the same distinction to literal lab frames, environment variables, build artifacts, imports, classes and test names. |
| `docs/writeup-v4.md:1`, `sealed/README.md:31` | KEEP the explicitly archived write-up and distributed assembler snapshots as historical evidence. Change the live assembler help. A future sealed run should report the actual source hashes. |
| `docs/fpga.md:369`, `docs/fpga.md:618`, `docs/fpga.md:638` | KEEP the recorded model output and label the transcript with its revision if republishing. Update current CLI guidance and the inline examples of current output together. Draft voice-over in `docs/drafts/video-script.md` is new copy and takes the new name. |

## Links, display text and generated assets

1. **Headings and inbound links.** GitHub derives fragments from headings. For example, `docs/fpga.md:323` changes from `#6-talk-to-pemu` to `#6-talk-to-chronium`. Other affected headings include the README title, the FPGA logical-pin table, the programming appendix, the lab’s sections 2b/2c and the draft shot titles. Keep public bookmarks working with explicit legacy anchors where feasible. The reference at `docs/site/manuals.py:68` currently resolves through `render_md` to the file at revision `6053262`, where the **old** heading exists. KEEP that fragment while the link is pinned there. Update the target revision and fragment together if switching to the renamed manual. Check the actual fragment in each destination after the Pages build. The build checks the existence of the file only.
2. **Accessibility and link labels.** Change reader-facing words in alt text, SVG titles and descriptions, the navigation wordmark, the footer, tool labels, page titles and social-preview metadata. Preserve link destinations, asset paths, JS globals and CSS selectors. For example, `docs/site/extras.py:111` names the chip driving the CAN bus (RENAME), while `docs/site/extras.py:112` quotes lettering in an existing VGA frame (KEEP). Likewise `docs/extras.md:93` describes letters physically drawn in metal. If a new capture replaces the VGA frame, describe the letters in that new image.
3. **Playground.** Edit the inputs in `docs/playground/template.html`, `play.js` and `tour.js`, then run `python3 docs/playground/build.py`. It writes `docs/playground/index.html` and `data.js`. The latter includes real assembly source and stable package paths. Use “Hi from Chronium!” for the UART greeting and check that all decoded characters appear. “CHRONIUM” has eight letters. The emu layout clips each line to five at `docs/playground/play.js:352`. One option that preserves the image is to put “CHRON” and “IUM” on its two text lines. Another is to use the text-only layout, which fits ten letters. Coordinate the demo default, `docs/media/src/rec_play.py:60`, the Python default at `sw/pemu/vga.py:112` if shared, and the expected text and pixels at `sw/tests/test_playground.py:227–231`. Run `python3 -m pytest sw/tests/test_playground.py`.
4. **Figures.** Run `python3 docs/figures/make_v5_figures.py` for the v5 SVGs and `python3 docs/figures/make_figures.py` for the CAN label. Regenerate `xray-self-uart_rx.png` and `xray-ws2812-variants.png` from `docs/figures/make_xray_figures.py:115,125,250` using the recorded study input. Refresh the annotation on `docs/figures/layout.jpg` with `docs/figures/label_layout.py:74` and the corresponding layout artifacts. Preserve the original lettering in `chip-art.jpg`, routed renders and evidence screenshots. Check the longer word visually for cropping.
5. **Print, stills and video.** The table below maps pixel-based copies to editable lines. Follow the capture and printing instructions at `docs/media/README.md:80`. Use the same filenames for replacement exports. Review the finished frames for old navigation chrome, captions and values typed during recording.
6. **Pages and tool help.** Build Pages **after** the playground and figure refresh. Run `python3 docs/site/build_site.py <fresh-output-dir> [viewer-dir]` with Python-Markdown installed. Choose a disposable output directory because the builder replaces it. It combines Markdown, templates and copied tool pages with a shared header and footer. Open the home, Extras, Reference, redirects, playground, MIDI and X-ray pages and the viewer variant. Verify the browser title and social preview as well as the rendered page. Exercise `./reproduce.sh --help` and, from `sw/`, `python3 -m pemu.asm --help`, `python3 -m pemu.fpga --help` and `python3 -m pemu.xray_cli --help`. Update assertions for display strings alongside their producers, including `sw/tests/test_fpga_host.py:409`, `sw/tests/test_instruments.py:153` and `sw/tests/test_lab.py:75`.

| Pixel-based copy | Source location and classification |
| --- | --- |
| `docs/media/cards/{card-title,card-real-hardware,card-end,lt-real-hardware,lt-shot1-scope}.png` | RENAME the title, hardware captions and end-card slogan at `docs/media/src/cards.html:54,60,83,96,102`. |
| `docs/media/print/lab-checklist.{png,pdf}` | RENAME the checklist headings and pin labels. KEEP command names and the quoted UART payload. Source starts at `docs/media/src/lab-checklist.html:34`. PDF text locations are also inventoried below. |
| `docs/media/clips/promise-data-never-moves-an-edge.{mp4,gif}` and its `-still.png` | RENAME the simulation credit at `docs/media/src/promise.html:62`. |
| `docs/media/clips/v5-recogniser-pipeline.{mp4,gif}` and its `-still.png` | RENAME the explainer at `docs/media/src/pipeline.html:63`. KEEP the sample decoded message at line 160. |
| `docs/media/clips/playground-{uart,vga}.{mp4,gif}` | RENAME the greeting and display defaults at `docs/playground/play.js:394,441`. The capture script restores the VGA text mid-recording. |
| `docs/media/clips/xray-{paint-live,receivers-sliders}.{mp4,gif}` and `docs/site/xray-poster.jpg` | RENAME the visible receiver label at `docs/xray-explorer/index.html:120` and recapture the tool. |
| `docs/media/clips/judges-scroll.{mp4,gif}` | The opening frame quotes the old tour at `docs/judges.md:1`. Recapture for a current tour (RENAME) or label the existing clip as an archived tour (KEEP). The current Pages builder redirects `judges.html` to the front page. |
| `docs/figures/vga-frame.png` and `docs/figures/chip-art.jpg` | KEEP literal VGA output and etched letters in these records. The relevant text alternatives are at `docs/site/extras.py:112` and `docs/writeup-v4.md:16,149`. |

## Running the check

Run `python3 tools/rename_check.py` from the worktree or invoke its absolute path from elsewhere. It reads tracked and non-ignored new files with Git, scans case-insensitively, and uses Poppler’s `pdftotext` for the checklist. Each remaining prose occurrence produces one `file:line:column` diagnostic. Exit **1** means prose remains, **0** means the text audit is clean, and **2** means the audit could not finish. Add `--inventory` to list KEEP entries as well. The plan and checker exclude themselves from the audit.

The search covers README, textual files under `docs/` including site generators and bundled code, project title and description, parser help, command-line usage docstrings and the FPGA/lab/reproduction tools’ printed guidance. Source-only comments and identifiers adjacent to public text are included as KEEP for review. The lexical exceptions apply to occurrences, so a command and its explanatory prose can receive different decisions. New quotations and ambiguous spellings need editorial review. Pixel-only copies require the visual check above.

## Occurrence inventory

All locations refer to the baseline. Columns are one-based character offsets. Each number under **RENAME** or **KEEP** identifies one occurrence on that line. The excerpt identifies the line, including for packed SVG and JavaScript. PDF lines and columns use `pdftotext -layout` output. The title and description have zero literal hits.

### README

| File and line | RENAME | KEEP | Excerpt |
| --- | --- | --- | --- |
| `README.md:3` | 3 | — | <code># PEMU: a programmable protocol emulator A</code> |
| `README.md:5` | 1 | — | <code>PEMU v5 is a programmable protocol emula</code> |
| `README.md:23` | — | 188 | <code>sults. [Selection results](sw/pemu/nn/ROUND7.md#part-b-listening-rules</code> |
| `README.md:31` | — | 11 | <code>python -m pemu.asm programs/uart_tx.pasm     # ass</code> |
| `README.md:43` | — | 48 | <code>ut demo board, copy &#96;sw/board/pemu_board.py&#96; to the</code> |
| `README.md:44` | — | 24, 36 | <code>RP2040 and run &#96;import pemu_board; pemu_board.selftest()&#96;. To r</code> |

### Manuals, drafts and archived documents

| File and line | RENAME | KEEP | Excerpt |
| --- | --- | --- | --- |
| `docs/HANDOVER.md:13` | — | 50 | <code>ree &#96;/Users/jedd/IdeaProjects/pemu-v5&#96;) holds the same</code> |
| `docs/HANDOVER.md:30` | — | 8 | <code>(&#96;sw/pemu/nn/ROUND7.md&#96;; shipped weights r6_f</code> |
| `docs/HANDOVER.md:44` | — | 26 | <code>- Neural recogniser: &#96;sw/pemu/nn/ROUND{2..7}.md&#96;. On chip as firm</code> |
| `docs/ai-usage.md:26` | — | 18 | <code>scenarios (&#96;sw/pemu/&#96;) and all firmware (&#96;sw/programs/&#96;</code> |
| `docs/ai-usage.md:52` | — | 50 | <code>e 26 sigrok cross-checks (&#96;sw/pemu/independent.py&#96;);</code> |
| `docs/ai-usage.md:135` | 43 | — | <code>timing rules rather than from PEMU's spec, so they check the</code> |
| `docs/ai-usage.md:158` | — | 44 | <code>le-stepped ticks (&#96;python3 -m pemu.fpga lockstep&#96;).</code> |
| `docs/band.md:1` | 7 | — | <code># The PEMU band</code> |
| `docs/band.md:12` | — | 9 | <code>&lt;script&gt;PemuBand.attachAll();&lt;/script&gt;</code> |
| `docs/band.md:27` | — | 6 | <code>(&#96;sw/pemu&#96;, running the real firmware on the</code> |
| `docs/band.md:253` | — | 16 | <code>&#96;sw/board/midi2pemu.py --band song.mid [--wav out.wav]&#96;</code> |
| `docs/bench-plan.md:35` | — | 60 | <code>eeds no wiring:** &#96;python3 -m pemu.fpga demo-all&#96;</code> |
| `docs/bench-plan.md:37` | 3 | — | <code>PEMU's own receiver, 100,000-bit error t</code> |
| `docs/bench-plan.md:39` | — | 53 | <code>he lab signals:** &#96;python3 -m pemu.fpga lab ...&#96; for each</code> |
| `docs/bench-plan.md:48` | 68 | — | <code>(most important).** Probe on PEMU's</code> |
| `docs/bench-plan.md:49` | 18 | — | <code>serial output; PEMU sends random bytes; trigger on the</code> |
| `docs/bench-plan.md:53` | 31 | — | <code>- [ ] **2b. The scope decodes PEMU.** Logic pod on the SPI and I2C pin</code> |
| `docs/bench-plan.md:54` | 46 | — | <code>e scope has the UART option); PEMU sends known messages; the</code> |
| `docs/bench-plan.md:57` | 35 | — | <code>] **2c. A real computer reads PEMU.** A borrowed USB-serial adapter on</code> |
| `docs/bench-plan.md:58` | 3, 43 | — | <code>PEMU's serial pins: the laptop receives</code> |
| `docs/bench-plan.md:59` | 8 | — | <code>that PEMU decodes.</code> |
| `docs/bench-plan.md:68` | 44 | — | <code>d); if it works, sigrok reads PEMU's pins live.</code> |
| `docs/bench-plan.md:78` | 33 | — | <code>button, then work the TV from PEMU. &#96;fpga wire&#96; on the remote: it shou</code> |
| `docs/bench-plan.md:85` | 3 | — | <code>PEMU; Wireshark records the frames. One</code> |
| `docs/drafts/submission-answers.md:25` | 1 | — | <code>PEMU (Protocol EMUlator)</code> |
| `docs/drafts/submission-answers.md:39` | 1 | — | <code>PEMU is a protocol emulator for an 8x4 T</code> |
| `docs/drafts/submission-answers.md:43` | 48 | — | <code>move an edge, which also lets PEMU measure other chips.</code> |
| `docs/drafts/submission-answers.md:47` | 1 | — | <code>PEMU is a chip that speaks hardware prot</code> |
| `docs/drafts/submission-answers.md:65` | 57 | — | <code>ame (simulated), and it turns PEMU into an</code> |
| `docs/drafts/submission-answers.md:71` | 62 | — | <code>the scope's own decoders read PEMU's SPI, I2C</code> |
| `docs/drafts/submission-answers.md:132` | 53 | — | <code>*: because edges cannot move, PEMU can damage a signal</code> |
| `docs/drafts/submission-answers.md:175` | 1 | — | <code>PEMU chip has been made. On the board: [</code> |
| `docs/drafts/video-script.md:1` | 10 | — | <code># DRAFT: PEMU video plan (2 min 50 s, plus a 30-s</code> |
| `docs/drafts/video-script.md:13` | 55 | — | <code>:** the Basys 3 board running PEMU's own chip</code> |
| `docs/drafts/video-script.md:19` | 47, 66 | — | <code>es X" over FPGA footage. Say "PEMU's design" or "PEMU,</code> |
| `docs/drafts/video-script.md:27` | 24 | — | <code>&#124; 2 &#124; 0:20–0:35 &#124; What PEMU is: chip layout + one line &#124; Screen</code> |
| `docs/drafts/video-script.md:29` | 35 | — | <code>&#124; 0:55–1:10 &#124; Laptop talks to PEMU through a USB-serial adapter &#124; Lab</code> |
| `docs/drafts/video-script.md:30` | 74 | — | <code>real USB-serial chips &#124; Lab &#124; PEMU measures other chips; a unique resu</code> |
| `docs/drafts/video-script.md:58` | 6 | — | <code>&gt; In PEMU, data decides *whether* a pin chang</code> |
| `docs/drafts/video-script.md:61` | 31 | — | <code>- 0:01 &#96;REAL HARDWARE (FPGA): PEMU's chip design on a Basys 3 · R&amp;S RT</code> |
| `docs/drafts/video-script.md:74` | 18 | — | <code>### Shot 2. What PEMU is (0:20–0:35)</code> |
| `docs/drafts/video-script.md:82` | 4 | — | <code>&gt; "PEMU is a chip for Tiny Tapeout that spe</code> |
| `docs/drafts/video-script.md:87` | 4 | — | <code>- &#96;PEMU · IHP 130 nm · 8x4 Tiny Tapeout til</code> |
| `docs/drafts/video-script.md:91` | 29 | — | <code>### Shot 3. The scope reads PEMU's protocols (0:35–0:55)</code> |
| `docs/drafts/video-script.md:95` | — | 19, 42 | <code>address 0x50 and "PEMU", serial showing &#96;PEMU says hello&#96;.</code> |
| `docs/drafts/video-script.md:98` | 63 | — | <code>, which we didn't write, read PEMU's</code> |
| `docs/drafts/video-script.md:109` | 38 | — | <code>t 4. A real computer talks to PEMU (0:55–1:10)</code> |
| `docs/drafts/video-script.md:112` | — | 44 | <code>3. Cut to the laptop screen: &#96;PEMU says hello&#96; scrolling in</code> |
| `docs/drafts/video-script.md:113` | 48 | — | <code>n the presenter types a word; PEMU's decoder prints it back.</code> |
| `docs/drafts/video-script.md:117` | 6, 22, 46 | — | <code>&gt; to PEMU both ways. PEMU sends; I type, and</code> |
| `docs/drafts/video-script.md:120` | 55 | — | <code>ER MAKE] USB-serial adapter ↔ PEMU (FPGA)&#96;</code> |
| `docs/drafts/video-script.md:121` | 20, 36 | — | <code>- &#96;Laptop receives PEMU's text&#96; / &#96;PEMU decodes what I type</code> |
| `docs/drafts/video-script.md:131` | 12 | — | <code>&gt; "Because PEMU's edges can't move, it can damage a</code> |
| `docs/drafts/video-script.md:152` | 55 | — | <code>the table, out of reach, and PEMU's IR LED turns</code> |
| `docs/drafts/video-script.md:157` | 4 | — | <code>&gt; "PEMU can also speak protocols nobody wro</code> |
| `docs/drafts/video-script.md:158` | 16 | — | <code>&gt; remote once. PEMU records every edge... and plays it</code> |
| `docs/drafts/video-script.md:167` | 50 | — | <code>g 3c. The monitor showing the PEMU VGA picture (the emu,</code> |
| `docs/drafts/video-script.md:168` | — | 2 | <code>"PEMU", "HELLO"); the presenter changes t</code> |
| `docs/drafts/video-script.md:201` | 39 | — | <code>SB-serial adapter) wired into PEMU; the laptop prints the</code> |
| `docs/drafts/video-script.md:230` | 57 | — | <code>AI agents that had never seen PEMU wrote them</code> |
| `docs/drafts/video-script.md:245` | 1 | — | <code>PEMU: data decides whether a pin changes</code> |
| `docs/drafts/video-script.md:260` | 109 | — | <code>ery edge on the same grid. In PEMU, data decides whether a pin changes</code> |
| `docs/drafts/video-script.md:262` | 37 | — | <code>–0:22 &#124; Remote recorded, then PEMU turns the TV on &#124; "It even clones p</code> |
| `docs/drafts/video-script.md:264` | 27 | — | <code>&#124; 0:27–0:30 &#124; End card &#124; "PEMU, for Tiny Tapeout." &#124;</code> |
| `docs/drafts/video-script.md:266` | 37 | — | <code>n throughout: &#96;Real hardware: PEMU's design on an FPGA&#96;.</code> |
| `docs/drafts/writeup-style-memo.md:6` | 132 | — | <code>Ash 6+8). Differentiators for PEMU: the scope "ladder" photo of the pr</code> |
| `docs/drafts/writeup-v5-outline.md:54` | 21 | — | <code>&#124; 0 &#124; Opening: what PEMU is, in five bullets &#124; 250 &#124; Scope l</code> |
| `docs/drafts/writeup-v5-outline.md:191` | 32 | — | <code>F14 &#124; Wireshark capture of a PEMU frame &#124; bench 3d &#124; optional &#124;</code> |
| `docs/drafts/writeup-v5-outline.md:203` | 33 | — | <code>"Third-party instruments read PEMU's protocols" &#124; Scope decoder screen</code> |
| `docs/drafts/writeup-v5-outline.md:204` | 22 | — | <code>&#124; "A laptop talks to PEMU" &#124; Terminal capture both ways &#124; ben</code> |
| `docs/engineering-log.md:63` | — | 14 | <code>- Fix in &#96;sw/pemu/autodetect.py&#96; (&#96;_unsliced&#96;): when</code> |
| `docs/engineering-log.md:143` | — | 50 | <code>recogniser** (v5 branch, &#96;sw/pemu/nn/&#96;), gates declared</code> |
| `docs/ethernet.md:1` | 24 | — | <code># 10BASE-T Ethernet on PEMU</code> |
| `docs/ethernet.md:14` | 1 | — | <code>PEMU speaks real 10 Mbit/s Ethernet (10B</code> |
| `docs/ethernet.md:27` | 51 | — | <code>PEMU  &lt;-- SPI --&gt;  host (RP2040, or a PC</code> |
| `docs/ethernet.md:38` | — | 98 | <code>(v5's 32-bit CRC unit) &#124; &#96;sw/pemu/eth.py&#96;; &#96;sw/programs/eth_tx_fcs.pa</code> |
| `docs/ethernet.md:39` | — | 37 | <code>IPv4, ICMP, UDP &#124; host &#124; &#96;sw/pemu/eth.py&#96;, plain Python (also MicroPy</code> |
| `docs/ethernet.md:68` | 9 | — | <code>general PEMU feature (every pin has 10 ns resolu</code> |
| `docs/ethernet.md:95` | 44 | — | <code>ck at every phase relative to PEMU's clock:</code> |
| `docs/ethernet.md:130` | — | 2 | <code>&#96;pemu_board.eth_selftest()&#96; runs the same</code> |
| `docs/ethernet.md:163` | — | 19, 51 | <code>- Scenarios ([&#96;sw/pemu/more/ethtrigger.py&#96;](../sw/pemu/mor</code> |
| `docs/extras.md:17` | — | 108 | <code>nd renderer](../sw/board/midi2pemu.py)</code> |
| `docs/extras.md:23` | — | 34 | <code>DI conversion code](midi/midi2pemu.js) · [Instrument firmware](new-pro</code> |
| `docs/extras.md:31` | — | 48 | <code>s for the shipped vote](../sw/pemu/nn/ROUND7.md#part-b-listening-rules</code> |
| `docs/extras.md:43` | — | 89 | <code>ster) · [Bit-flip test](../sw/pemu/more/bert.py#L541-L550)</code> |
| `docs/extras.md:47` | 1 | — | <code>PEMU records the time between edges. Sof</code> |
| `docs/extras.md:49` | — | 79 | <code>wire) · [Host detector](../sw/pemu/autodetect.py)</code> |
| `docs/extras.md:69` | — | 113 | <code>wrote) · [Replay tests](../sw/pemu/more/replay.py)</code> |
| `docs/extras.md:75` | — | 73 | <code>[Trigger latency tests](../sw/pemu/more/ethtrigger.py)</code> |
| `docs/extras.md:93` | — | 33 | <code>emu, its egg and the letters PEMU are drawn in the top metal of the e</code> |
| `docs/fpga.md:1` | 11 | — | <code># Running PEMU on an FPGA board</code> |
| `docs/fpga.md:5` | 16 | — | <code>- Put the same PEMU design on an FPGA board and talk to</code> |
| `docs/fpga.md:6` | — | 75 | <code>it), load it, run &#96;python3 -m pemu.fpga check&#96;.</code> |
| `docs/fpga.md:9` | 7, 90 | — | <code>![Run PEMU on an FPGA in three steps: get the</code> |
| `docs/fpga.md:13` | 21 | — | <code>This guide puts the PEMU chip design onto an FPGA board, so</code> |
| `docs/fpga.md:20` | 72 | — | <code>al ──► UART-to-SPI bridge ──► PEMU (the chip design)</code> |
| `docs/fpga.md:22` | 77 | — | <code>the board's header pins ◄┘  (PEMU's pins)</code> |
| `docs/fpga.md:25` | 67 | — | <code>t Basys 3**, which is the one PEMU has</code> |
| `docs/fpga.md:28` | 67 | — | <code>nd section 1 shows how to put PEMU on</code> |
| `docs/fpga.md:37` | 1 | — | <code>PEMU is plain Verilog with no vendor-spe</code> |
| `docs/fpga.md:44` | 153 | 188 | <code>p-flops; no block RAM or DSP. PEMU's memories become LUT RAM (&#96;-DPEMU_</code> |
| `docs/fpga.md:47` | 3 | — | <code>&#124; PEMU's pins &#124; 20 pins &#124; 8 bidirectional,</code> |
| `docs/fpga.md:60` | 43 | — | <code>f 10k LUT6 or more should run PEMU at full speed, like the</code> |
| `docs/fpga.md:62` | 61 | — | <code>sign, so they may have to run PEMU at a</code> |
| `docs/fpga.md:67` | 1 | — | <code>PEMU's firmware and the PC software assu</code> |
| `docs/fpga.md:74` | 1 | — | <code>PEMU at another frequency and set &#96;CLK_H</code> |
| `docs/fpga.md:75` | 60 | — | <code>the board's own oscillator). PEMU still</code> |
| `docs/fpga.md:80` | — | 57 | <code>or 0.01 %). The build prints &#96;PEMU warning:</code> |
| `docs/fpga.md:84` | 5 | — | <code>### PEMU's pins (the logical pin table)</code> |
| `docs/fpga.md:86` | 40 | — | <code>t connects the same signals. "PEMU pin" is the numbering used in</code> |
| `docs/fpga.md:89` | 3 | — | <code>&#124; PEMU signal &#124; Direction &#124; Basys 3 &#124; ULX3</code> |
| `docs/fpga.md:97` | 43 | — | <code>&#124; btnC &#124; FIRE1 &#124; S1 &#124; resets PEMU &#124;</code> |
| `docs/fpga.md:101` | 35 | — | <code>in[4..6]&#96; and &#96;uo_out[7]&#96; are PEMU's SPI host port; the bridge drives</code> |
| `docs/fpga.md:111` | 22 | 4 | <code>- &#96;pemu_fpga_top.v&#96;: PEMU, the UART-to-SPI bridge and a power</code> |
| `docs/fpga.md:116` | — | 32 | <code>our board file (&#96;fpga/&lt;board&gt;/pemu_&lt;board&gt;.v&#96;) adds the clock, the pin</code> |
| `docs/fpga.md:122` | — | 8 | <code>module pemu_myboard (</code> |
| `docs/fpga.md:127` | 38 | — | <code>ut  wire [7:0] uio,        // PEMU pins 0-7</code> |
| `docs/fpga.md:128` | 38 | — | <code>put wire [6:0] uo,         // PEMU pins 8-14</code> |
| `docs/fpga.md:135` | — | 3 | <code>pemu_fpga_top #(.CLK_HZ(50_000_000), .BA</code> |
| `docs/fpga.md:159` | — | 16, 42 | <code>the define &#96;PEMU_LUTRAM&#96;, top module &#96;pemu_myboard&#96;,</code> |
| `docs/fpga.md:163` | — | 32 | <code>. **Talk to it:** &#96;python3 -m pemu.fpga check&#96; (sections 3-6). On anot</code> |
| `docs/fpga.md:169` | 28 | — | <code>&#124; Board &#124; FPGA &#124; Clock for PEMU &#124; Status &#124; Build &#124;</code> |
| `docs/fpga.md:181` | 71 | — | <code>this wire?" (they measure in PEMU</code> |
| `docs/fpga.md:185` | 15 | — | <code>On the ULX3S, PEMU's input pin 8 is an ordinary input,</code> |
| `docs/fpga.md:239` | — | 13 | <code>&#96;python3 -m pemu.fpga ports&#96; lists every serial port</code> |
| `docs/fpga.md:249` | 41 | — | <code>ports tie, it sends each one PEMU's "who are you?" byte and</code> |
| `docs/fpga.md:251` | — | 23 | <code>yourself (or set the &#96;PEMU_PORT&#96; environment variable):</code> |
| `docs/fpga.md:254` | — | 12 | <code>python3 -m pemu.fpga --port COM4 check</code> |
| `docs/fpga.md:255` | — | 12 | <code>python3 -m pemu.fpga --port /dev/ttyUSB1 check</code> |
| `docs/fpga.md:256` | — | 12 | <code>python3 -m pemu.fpga --port /dev/cu.usbserial-21018</code> |
| `docs/fpga.md:259` | 36 | — | <code>asys 3 shows up as two ports; PEMU is on the second one (Linux:</code> |
| `docs/fpga.md:272` | — | 50 | <code>s** at the bottom, download **pemu_basys3**,</code> |
| `docs/fpga.md:273` | — | 6, 24 | <code>**pemu_ulx3s** or **pemu_tangnano20k**. It</code> |
| `docs/fpga.md:274` | — | 5, 24, 44 | <code>&#96;pemu_basys3.bit&#96;, &#96;pemu_ulx3s.bit&#96; or &#96;p</code> |
| `docs/fpga.md:277` | — | 63 | <code>ley/protocol-emulator-asic -n pemu_basys3&#96;.)</code> |
| `docs/fpga.md:306` | — | 31 | <code>openFPGALoader -b basys3      pemu_basys3.bit</code> |
| `docs/fpga.md:307` | — | 31 | <code>openFPGALoader -b ulx3s       pemu_ulx3s.bit</code> |
| `docs/fpga.md:308` | — | 31 | <code>openFPGALoader -b tangnano20k pemu_tangnano20k.fs</code> |
| `docs/fpga.md:315` | 7 | — | <code>loads PEMU by itself at every power-up).</code> |
| `docs/fpga.md:318` | 32, 69 | — | <code>henever the computer talks to PEMU, and LEDs 0-7 show the level of PEM</code> |
| `docs/fpga.md:321` | 8 | — | <code>resets PEMU. The other boards do the same with</code> |
| `docs/fpga.md:323` | 15 | — | <code>## 6. Talk to PEMU</code> |
| `docs/fpga.md:330` | — | 12 | <code>python3 -m pemu.fpga check</code> |
| `docs/fpga.md:333` | 17 | — | <code>You should see &#96;PEMU found: chip ID 0x5045, version 4&#96; (</code> |
| `docs/fpga.md:337` | — | 12 | <code>python3 -m pemu.fpga selftest</code> |
| `docs/fpga.md:340` | 12, 43 | — | <code>It prints &#96;PEMU self-test PASSED&#96;: one of PEMU's tw</code> |
| `docs/fpga.md:344` | 18 | — | <code>On a board whose PEMU clock is not 50 MHz, &#96;check&#96; also p</code> |
| `docs/fpga.md:345` | 16 | — | <code>(&#96;FPGA bridge: PEMU clocked at 25.000 MHz&#96;) and every c</code> |
| `docs/fpga.md:349` | 28 | — | <code>On another board, look the PEMU pin up in the logical pin table in</code> |
| `docs/fpga.md:350` | 44 | — | <code>r example, Basys 3 **JC1** is PEMU input pin 9 (&#96;ui_in[1]&#96;),</code> |
| `docs/fpga.md:352` | 68 | — | <code>JC1&#96;), you can also give the PEMU pin</code> |
| `docs/fpga.md:362` | — | 12 | <code>python3 -m pemu.fpga demo-all</code> |
| `docs/fpga.md:369` | — | 1 | <code>PEMU on the FPGA: the no-wiring checks (</code> |
| `docs/fpga.md:370` | — | 46 | <code>0.0 s  PEMU found: chip ID 0x5045, version 4</code> |
| `docs/fpga.md:371` | — | 46 | <code>lf-test                0.2 s  PEMU self-test PASSED</code> |
| `docs/fpga.md:372` | — | 46 | <code>p with the model       4.5 s  PEMU lockstep PASSED: 240 ticks, every r</code> |
| `docs/fpga.md:373` | — | 46 | <code>replay self-test       0.5 s  PEMU record/replay self-test PASSED (24</code> |
| `docs/fpga.md:374` | — | 46 | <code>X-ray of uart_rx       1.6 s  PEMU uart_rx at CLKDIV 9 (625,000 baud):</code> |
| `docs/fpga.md:377` | — | 29 | <code>ALL 7 PASSED: the board and PEMU work.</code> |
| `docs/fpga.md:382` | 38 | — | <code>ID &#124; the computer can talk to PEMU over USB &#124;</code> |
| `docs/fpga.md:386` | 29 | — | <code>&#124; timing X-ray of uart_rx &#124; PEMU measures its own UART receiver with</code> |
| `docs/fpga.md:399` | — | 15 | <code>&#124; &#96;python3 -m pemu.fpga ports&#96; &#124; lists serial ports, m</code> |
| `docs/fpga.md:400` | 40 | 15 | <code>3 -m pemu.fpga check&#96; &#124; reads PEMU's chip ID &#124;</code> |
| `docs/fpga.md:401` | — | 15 | <code>&#124; &#96;python3 -m pemu.fpga selftest&#96; &#124; on-chip UART loopb</code> |
| `docs/fpga.md:402` | 45, 108 | 15 | <code>pemu.fpga uart "Hello\r\n"&#96; &#124; PEMU sends the text as 115200-baud seria</code> |
| `docs/fpga.md:403` | 46 | 15 | <code>emu.fpga peek 0x65&#96; &#124; reads a PEMU register (&#96;peek ADDR COUNT&#96; reads s</code> |
| `docs/fpga.md:404` | — | 15 | <code>&#124; &#96;python3 -m pemu.fpga poke 0x63 0x0055&#96; &#124; writes a r</code> |
| `docs/fpga.md:412` | — | 15 | <code>&#124; &#96;python3 -m pemu.fpga usb-selftest&#96; &#124; engine 0 sends</code> |
| `docs/fpga.md:413` | — | 15 | <code>&#124; &#96;python3 -m pemu.fpga eth-selftest&#96; &#124; sends a 10BASE</code> |
| `docs/fpga.md:414` | — | 15 | <code>&#124; &#96;python3 -m pemu.fpga lockstep&#96; &#124; runs random progra</code> |
| `docs/fpga.md:415` | — | 15 | <code>&#124; &#96;python3 -m pemu.fpga eth-send "hello"&#96; &#124; broadcasts</code> |
| `docs/fpga.md:416` | 38 | 15 | <code>on3 -m pemu.fpga eth-serve&#96; &#124; PEMU becomes 192.168.7.2 and answers ARP</code> |
| `docs/fpga.md:422` | 113, 176 | 15 | <code>her boards: a TinyVGA Pmod on PEMU pins 0-7): plug in any monitor. Wit</code> |
| `docs/fpga.md:423` | 34, 87 | 15 | <code>python3 -m pemu.fpga music&#96; &#124; PEMU plays Ode to Joy on a speaker on **</code> |
| `docs/fpga.md:424` | — | 15 | <code>&#124; &#96;python3 -m pemu.fpga music --song gut-genug&#96; &#124; the</code> |
| `docs/fpga.md:425` | — | 15 | <code>&#124; &#96;python3 -m pemu.fpga music --song gut-genug --voice</code> |
| `docs/fpga.md:426` | 419 | 15 | <code>from the byte count how full PEMU's ring buffer (the whole 1,024-word</code> |
| `docs/fpga.md:427` | 93, 110 | 15 | <code>I keyboard into **Pmod JC3** (PEMU pin 11) and PEMU plays the notes on</code> |
| `docs/fpga.md:429` | 68 | — | <code>VGA connector is driven from PEMU pins</code> |
| `docs/fpga.md:470` | — | 16 | <code>&#96;sw/board/midi2pemu.py&#96; picks the tick for each song, t</code> |
| `docs/fpga.md:471` | 6 | — | <code>into PEMU's note words, and renders what the</code> |
| `docs/fpga.md:482` | 39 | 13 | <code>-m pemu.fpga ir-learn&#96; turns PEMU into a learning remote. Engine 0</code> |
| `docs/fpga.md:504` | — | 13 | <code>&#96;python3 -m pemu.fpga usb-sniff&#96; records USB low-spe</code> |
| `docs/fpga.md:516` | 36 | — | <code>, and **GND (black) to JC5**. PEMU only listens; the keyboard keeps</code> |
| `docs/fpga.md:530` | — | 20 | <code>3. Run &#96;python3 -m pemu.fpga eth-serve&#96;. Within a second th</code> |
| `docs/fpga.md:531` | 42 | — | <code>ink (10 Mbit/s, half duplex): PEMU is sending link pulses.</code> |
| `docs/fpga.md:535` | 31 | — | <code>The reply path is: Ethernet → PEMU's &#96;eth_rx&#96; program → packet RAM → U</code> |
| `docs/fpga.md:543` | 43 | 13 | <code>pemu.fpga lab &lt;signal&gt;&#96; makes PEMU send one known signal</code> |
| `docs/fpga.md:545` | — | 55 | <code>reen should show. &#96;python3 -m pemu.fpga lab&#96; lists</code> |
| `docs/fpga.md:548` | 24 | — | <code>&#124; Signal &#124; Pins &#124; What PEMU sends &#124;</code> |
| `docs/fpga.md:551` | — | 33 | <code>&#96;uart-text&#96; &#124; JB7 (pin 12) &#124; &#96;PEMU says hello 0001&#96; CR LF, counting up</code> |
| `docs/fpga.md:552` | — | 55 | <code>OSI, JA4 CS (pins 0, 1, 3) &#124; &#96;PEMU0001&#96;, ... as SPI controller, mode 0</code> |
| `docs/fpga.md:553` | — | 43 | <code>7 SDA, JA8 SCL (pins 4, 5) &#124; &#96;PEMU&#96; + a counter written to address 0x5</code> |
| `docs/fpga.md:572` | 45 | 15 | <code>pemu.fpga xray self&#96; &#124; none &#124; PEMU X-rays its own UART receiver: it se</code> |
| `docs/fpga.md:573` | 90 | 15 | <code>1** &#124; measures the delay from PEMU's output pin back to its input, in</code> |
| `docs/fpga.md:574` | — | 15 | <code>&#124; &#96;python3 -m pemu.fpga xray ws2812&#96; &#124; JB1 → the first</code> |
| `docs/fpga.md:575` | — | 15 | <code>&#124; &#96;python3 -m pemu.fpga xray uart --baud 115200&#96; &#124; JB1</code> |
| `docs/fpga.md:576` | 61 | 15 | <code>&#124; none &#124; bit-error-rate test: PEMU sends a pseudo-random bit sequence</code> |
| `docs/fpga.md:577` | 109, 133 | 15 | <code>rough a real wire: TX is JB1 (PEMU pin 8), RX is JC1 (PEMU pin 9). Put</code> |
| `docs/fpga.md:578` | — | 15 | <code>&#124; &#96;python3 -m pemu.fpga wire --demo uart&#96; &#124; none &#124; "Wh</code> |
| `docs/fpga.md:579` | — | 15 | <code>&#124; &#96;python3 -m pemu.fpga wire&#96; &#124; the unknown signal → *</code> |
| `docs/fpga.md:580` | — | 15 | <code>&#124; &#96;python3 -m pemu.fpga wire --second-pin JC2&#96; &#124; two w</code> |
| `docs/fpga.md:587` | 47 | — | <code>board: the PC keeps track of PEMU's 16-bit time counter</code> |
| `docs/fpga.md:591` | 54 | — | <code>ing for PulseView or GTKWave (PEMU as a logic</code> |
| `docs/fpga.md:599` | 12 | — | <code>&#124; Signal &#124; PEMU pin &#124; Pmod pin &#124; Used by &#124;</code> |
| `docs/fpga.md:617` | — | 14 | <code>$ python3 -m pemu.fpga bert</code> |
| `docs/fpga.md:618` | — | 72 | <code>, on-chip loopback (TX = RX = PEMU pin 8, nothing to wire)</code> |
| `docs/fpga.md:637` | — | 14 | <code>$ python3 -m pemu.fpga wire --demo uart</code> |
| `docs/fpga.md:638` | — | 89 | <code>1 baud sending 'ABCDEF...' on PEMU pin 9 ...</code> |
| `docs/fpga.md:655` | — | 45 | <code>power switch, run &#96;python3 -m pemu.fpga ports&#96;, and pass the</code> |
| `docs/fpga.md:657` | 65 | — | <code>7BA71&#96;. If the port opens but PEMU does</code> |
| `docs/fpga.md:669` | 3 | — | <code>&#124; PEMU pin &#124; Chip signal &#124; Basys 3 &#124; FPGA</code> |
| `docs/fpga.md:694` | 36 | — | <code>LED 0-7 &#124; &#124; actual levels of PEMU pins 0-7 &#124;</code> |
| `docs/fpga.md:695` | 20 | — | <code>&#124; &#124; &#124; LED 8-14 &#124; &#124; PEMU output pins 8-14 &#124;</code> |
| `docs/fpga.md:700` | 1 | — | <code>PEMU pins 8-11 exist both as an output (</code> |
| `docs/fpga.md:709` | 2 | — | <code>(PEMU pins 0 and 1, through 33 Ω resistor</code> |
| `docs/fpga.md:711` | 1 | — | <code>PEMU can produce 10BASE-T Ethernet signa</code> |
| `docs/fpga.md:712` | 6 | — | <code>from PEMU pins 0 and 1, and the receive pair</code> |
| `docs/fpga.md:724` | 12 | — | <code>JXADC2  (PEMU pin 0, FPGA L3) ─────[ 33 Ω ]──────</code> |
| `docs/fpga.md:725` | 12 | — | <code>JXADC8  (PEMU pin 1, FPGA M3) ─────[ 33 Ω ]──────</code> |
| `docs/fpga.md:786` | 53 | — | <code>uter into SPI transactions on PEMU's host port, exactly</code> |
| `docs/fpga.md:792` | 16 | — | <code>&#124; &#96;R&#96; &#124; resets PEMU &#124; &#96;R&#96; &#124;</code> |
| `docs/fpga.md:793` | — | 20 | <code>&#124; &#96;I&#96; &#124; nothing &#124; &#96;PEMU&#96; &#124;</code> |
| `docs/fpga.md:794` | 19 | — | <code>&#124; &#96;C&#96; &#124; nothing &#124; PEMU's clock in Hz, 4 bytes, high first</code> |
| `docs/fpga.md:796` | 17 | — | <code>On the Basys 3, PEMU runs at 50 MHz (a PLL makes it from</code> |
| `docs/fpga.md:797` | 45 | — | <code>, the SPI clock is a tenth of PEMU's clock (5 MHz), and the</code> |
| `docs/fpga.md:801` | — | 18 | <code>The PC side (&#96;sw/pemu/fpga.py&#96;) is pure Python plus pyser</code> |
| `docs/fpga.md:809` | 32 | 13 | <code>&#96;fpga/rtl/pemu_fpga_top.v&#96; &#124; PEMU + bridge + power-on reset (portable</code> |
| `docs/fpga.md:810` | — | 16 | <code>&#124; &#96;fpga/basys3/pemu_basys3.v&#96; &#124; Basys 3 top: clock, I/O</code> |
| `docs/fpga.md:816` | 44 | — | <code>&#96; &#124; simulation test: UART in, PEMU out, including the self-test &#124;</code> |
| `docs/fpga.md:817` | — | 7, 39 | <code>&#124; &#96;sw/pemu/fpga.py&#96; &#124; the &#96;python3 -m pemu.fpg</code> |
| `docs/fpga.md:837` | — | 8 | <code>- The &#96;pemu.fpga&#96; tool, against the Python mode</code> |
| `docs/fpga.md:871` | 61 | — | <code>mulated USB link so slow that PEMU's time</code> |
| `docs/home-runner.md:1` | 29 | — | <code># Setting up a home PC as a PEMU build machine</code> |
| `docs/home-runner.md:5` | 71 | 36 | <code>builds&#96;), never on the public PEMU</code> |
| `docs/home-runner.md:8` | 21 | — | <code>download the public PEMU code and run layouts, simulations a</code> |
| `docs/home-runner.md:75` | — | 34 | <code>ate a **private** repository &#96;pemu-builds&#96; on GitHub (Claude prepares</code> |
| `docs/home-runner.md:76` | 47 | — | <code>it only checks out the public PEMU repository and runs jobs</code> |
| `docs/home-runner.md:81` | — | 13 | <code>On GitHub: &#96;pemu-builds&#96; → **Settings → Actions → Ru</code> |
| `docs/home-runner.md:86` | — | 44 | <code>-url https://github.com/&lt;you&gt;/pemu-builds --token &lt;TOKEN-FROM-THE-PAGE</code> |
| `docs/home-runner.md:101` | — | 51 | <code>ched **only** to the private &#96;pemu-builds&#96; repository.</code> |
| `docs/info.md:12` | 1 | — | <code>PEMU is a programmable protocol emulator</code> |
| `docs/info.md:61` | — | 57, 86 | <code>al hardware.** Copy &#96;sw/board/pemu_board.py&#96; and &#96;sw/board/pemu_demos.</code> |
| `docs/info.md:65` | — | 8 | <code>import pemu_board</code> |
| `docs/info.md:66` | — | 1 | <code>pemu_board.selftest()</code> |
| `docs/info.md:72` | — | 19, 30, 35 | <code>**UART output:** &#96;pemu_board.Pemu(pemu_board.TTBoardSpi())</code> |
| `docs/info.md:75` | — | 40, 82 | <code>t self-test (no hardware):** &#96;pemu_board.eth_selftest()&#96; (also copy &#96;s</code> |
| `docs/info.md:76` | — | 11 | <code>board as &#96;pemu_eth.py&#96;). Engine 0 transmits a 10BA</code> |
| `docs/info.md:81` | — | 9, 20, 25 | <code>&#96;chip = pemu_board.Pemu(pemu_board.TTBoardSpi())</code> |
| `docs/info.md:85` | — | 2, 13, 18 | <code>&#96;pemu_board.Pemu(pemu_board.TTBoardSpi())</code> |
| `docs/info.md:92` | — | 13 | <code>&#96;python3 -m pemu.asm prog.pasm&#96;, then load the words</code> |
| `docs/instruments.md:1` | 3 | — | <code># PEMU as an instrument</code> |
| `docs/instruments.md:5` | 21 | — | <code>- Exact timing lets PEMU **measure** other equipment, with f</code> |
| `docs/instruments.md:16` | 1 | — | <code>PEMU was designed to *speak* protocols.</code> |
| `docs/instruments.md:26` | — | 226, 268, 314 | <code>_rx&#96; (11) &#124; [&#96;xray.py&#96;](../sw/pemu/more/xray.py), [&#96;xray_fit.py&#96;](../s</code> |
| `docs/instruments.md:27` | — | 209 | <code>_rx&#96; (14) &#124; [&#96;bert.py&#96;](../sw/pemu/more/bert.py) &#124;</code> |
| `docs/instruments.md:28` | — | 233 | <code>new &#124; [&#96;autodetect.py&#96;](../sw/pemu/autodetect.py) &#124;</code> |
| `docs/instruments.md:50` | 1 | — | <code>PEMU can send a signal that is wrong in</code> |
| `docs/instruments.md:59` | 9 | — | <code>device. PEMU's edges are where the program puts</code> |
| `docs/instruments.md:74` | — | 24 | <code>([&#96;xray_fit.py&#96;](../sw/pemu/more/xray_fit.py)). For a UART the</code> |
| `docs/instruments.md:99` | — | 25 | <code>[&#96;xray_study.py&#96;](../sw/pemu/more/xray_study.py), with seeds, de</code> |
| `docs/instruments.md:131` | 3 | — | <code>- PEMU's own &#96;uart_rx&#96;, predicted from its</code> |
| `docs/instruments.md:142` | 17 | — | <code>![Three maps of PEMU's own uart_rx: glitch in frame bit</code> |
| `docs/instruments.md:144` | 12 | — | <code>*Figure 2. PEMU X-rays its own &#96;uart_rx&#96; (CLKDIV 9,</code> |
| `docs/instruments.md:165` | 45 | — | <code>esemble, not measured parts). PEMU reads what LED 1 forwards</code> |
| `docs/instruments.md:181` | — | 12 | <code>python3 -m pemu.more xray                 # the 5 s</code> |
| `docs/instruments.md:182` | — | 12 | <code>python3 -m pemu.more.xray_study           # the stu</code> |
| `docs/instruments.md:183` | 51 | 12 | <code>_cli self --sim       # X-ray PEMU's own uart_rx on the model</code> |
| `docs/instruments.md:184` | — | 12 | <code>python3 -m pemu.xray_cli self             # the sam</code> |
| `docs/instruments.md:185` | — | 12 | <code>python3 -m pemu.xray_cli calibrate        # a wire</code> |
| `docs/instruments.md:186` | — | 12 | <code>python3 -m pemu.xray_cli ws2812           # pin 8 t</code> |
| `docs/instruments.md:187` | — | 12 | <code>python3 -m pemu.xray_cli uart --baud 115200   # a U</code> |
| `docs/instruments.md:193` | — | 23 | <code>[&#96;xray_cli.py&#96;](../sw/pemu/xray_cli.py).</code> |
| `docs/instruments.md:208` | 70 | — | <code>ong. Lab BERTs are expensive. PEMU's</code> |
| `docs/instruments.md:211` | 19 | — | <code>**What it does.** PEMU's BERT checks every bit of a standa</code> |
| `docs/instruments.md:261` | — | 21 | <code>cd sw &amp;&amp; python3 -m pemu.more bert</code> |
| `docs/instruments.md:265` | 36 | — | <code>edge. The far end must share PEMU's clock or be within a few tens of</code> |
| `docs/instruments.md:273` | 22 | — | <code>for a two-wire bus). PEMU records it edge by edge with &#96;recor</code> |
| `docs/instruments.md:287` | 56 | — | <code>for PulseView or GTKWave, so PEMU also works as a</code> |
| `docs/instruments.md:326` | — | 28 | <code>([&#96;realcaptures.py&#96;](../sw/pemu/realcaptures.py)). All changes were</code> |
| `docs/instruments.md:373` | — | 12 | <code>python3 -m pemu.autodetect uart --vcd uart.vcd   #</code> |
| `docs/instruments.md:374` | — | 12 | <code>python3 -m pemu.more autodetect                  #</code> |
| `docs/instruments.md:376` | — | 12 | <code>python3 -m pemu.realcaptures SIGROK_DUMPS VAL    #</code> |
| `docs/instruments.md:396` | — | 6 | <code>(&#96;sw/pemu/nn/ROUND3.md&#96;, gates declared befor</code> |
| `docs/instruments.md:400` | — | 5 | <code>&#96;sw/pemu/nn/ROUND7.md&#96;) it is right 98.5% of</code> |
| `docs/isa.md:1` | 3 | — | <code># PEMU architecture and ISA reference</code> |
| `docs/isa.md:10` | 7 | — | <code>![One PEMU instruction: 3-bit opcode, 5 bits o</code> |
| `docs/isa.md:16` | 1 | — | <code>PEMU is a programmable protocol emulator</code> |
| `docs/isa.md:43` | — | 60 | <code>e spec. The Python model (&#96;sw/pemu/model.py&#96;) is</code> |
| `docs/isa.md:790` | — | 43 | <code>with the power-up test mode (&#96;PEMU_MEMINIT&#96;, docs/verification.md).</code> |
| `docs/isa.md:797` | — | 27 | <code>&#96;src/pe_mac.v&#96;; model &#96;sw/pemu/model.py&#96; (&#96;Mac&#96;), clock for clock.</code> |
| `docs/isa.md:919` | — | 36 | <code>ing PULL. Firmware on it: &#96;sw/pemu/nn/firmware.py&#96;.</code> |
| `docs/judges.md:1` | 36 | — | <code>judges: a ten-minute tour of PEMU</code> |
| `docs/judges.md:14` | 3 | — | <code>**PEMU is a chip that speaks hardware prot</code> |
| `docs/judges.md:24` | 69 | — | <code>s at exactly 9.70 µs, and why PEMU</code> |
| `docs/judges.md:62` | 51 | — | <code>chip by its timing.** Because PEMU's timing is exact,</code> |
| `docs/judges.md:69` | 8 | — | <code>choose PEMU's own &#96;uart_rx&#96;: its whole map was</code> |
| `docs/judges.md:153` | — | 51, 110 | <code>f .devcontainer/Dockerfile -t pemu . &amp;amp;&amp;amp; docker run --rm -v "$P</code> |
| `docs/judges.md:177` | — | 24 | <code>yet ([round 7](../sw/pemu/nn/ROUND7.md)).</code> |
| `docs/lab-wiring.md:1` | 20 | — | <code># Lab wiring card: PEMU on the Basys 3 with the R&amp;S RTB2004</code> |
| `docs/lab-wiring.md:6` | — | 63 | <code>rst (sitting 1b): &#96;python3 -m pemu.fpga lab&#96;</code> |
| `docs/lab-wiring.md:23` | 1 | — | <code>PEMU's pin numbers, so nothing needs re-</code> |
| `docs/lab-wiring.md:25` | 34 | — | <code>ogic pod lead &#124; Basys 3 pin &#124; PEMU pin &#124; Used in &#124;</code> |
| `docs/lab-wiring.md:35` | 34 | — | <code>11 &#124; JC3 &#124; 11 in (serial into PEMU) &#124; 2c &#124;</code> |
| `docs/lab-wiring.md:36` | 37 | — | <code>&#124; JB7 &#124; 12 out (serial out of PEMU) &#124; 2b, 2c &#124;</code> |
| `docs/lab-wiring.md:42` | 70 | — | <code>tting) or the TTL preset. All PEMU</code> |
| `docs/lab-wiring.md:57` | — | 26 | <code>**Command:** &#96;python3 -m pemu.fpga lab uart-random&#96;</code> |
| `docs/lab-wiring.md:70` | 64 | — | <code>at 115,741 baud: 432 ticks of PEMU's</code> |
| `docs/lab-wiring.md:73` | 9 | — | <code>*when*. PEMU sends the bytes back to back, so ev</code> |
| `docs/lab-wiring.md:81` | 52 | — | <code>s the scope's own jitter, not PEMU's). Note the value.</code> |
| `docs/lab-wiring.md:88` | 26 | — | <code>## 2b. The scope decodes PEMU</code> |
| `docs/lab-wiring.md:92` | — | 23 | <code>**SPI** — &#96;python3 -m pemu.fpga lab spi&#96;</code> |
| `docs/lab-wiring.md:103` | — | 23 | <code>**I2C** — &#96;python3 -m pemu.fpga lab i2c&#96;</code> |
| `docs/lab-wiring.md:111` | — | 5 | <code>("PEMU") and a counter byte, then Stop, at</code> |
| `docs/lab-wiring.md:116` | — | 33 | <code>Serial (UART)** — &#96;python3 -m pemu.fpga lab uart-text&#96;</code> |
| `docs/lab-wiring.md:122` | — | 17 | <code>- Should show: &#96;PEMU says hello 0001&#96; CR LF, counting up</code> |
| `docs/lab-wiring.md:128` | 30 | — | <code>## 2c. A real computer reads PEMU</code> |
| `docs/lab-wiring.md:134` | 29 | — | <code>- adapter **RX** ← **JB7** (PEMU sends)</code> |
| `docs/lab-wiring.md:135` | 29 | — | <code>- adapter **TX** → **JC3** (PEMU receives)</code> |
| `docs/lab-wiring.md:138` | — | 25 | <code>**Step 1:** &#96;python3 -m pemu.fpga lab uart-text&#96;. On the laptop,</code> |
| `docs/lab-wiring.md:140` | — | 14 | <code>(&#96;python3 -m pemu.fpga ports&#96; lists the ports). Shoul</code> |
| `docs/lab-wiring.md:141` | — | 2 | <code>&#96;PEMU says hello 0001&#96;, &#96;0002&#96;, ... scrol</code> |
| `docs/lab-wiring.md:144` | — | 38 | <code>2:** Ctrl-C, then &#96;python3 -m pemu.fpga lab echo&#96;. Type in the</code> |
| `docs/lab-wiring.md:145` | 65 | — | <code>ars in the &#96;lab echo&#96; window (PEMU</code> |
| `docs/lab-wiring.md:146` | 41 | — | <code>) and comes back in miniterm (PEMU sent it back). On the scope</code> |
| `docs/lab-wiring.md:168` | — | 26 | <code>**Command:** &#96;python3 -m pemu.fpga xray uart --baud 115200&#96;</code> |
| `docs/lab-wiring.md:171` | 1 | — | <code>PEMU's deliberately damaged frames (glit</code> |
| `docs/lab-wiring.md:176` | — | 14 | <code>(&#96;python3 -m pemu.fpga ports&#96; names it).</code> |
| `docs/lab-wiring.md:182` | — | 26 | <code>**Command:** &#96;python3 -m pemu.fpga lab eth&#96;</code> |
| `docs/listen.md:1` | 8 | — | <code># Hear PEMU play</code> |
| `docs/listen.md:3` | 1 | — | <code>PEMU's three engines play *Smooth Groove</code> |
| `docs/listen.md:14` | — | 9 | <code>&lt;script&gt;PemuBand.attachAll();&lt;/script&gt;</code> |
| `docs/listen.md:24` | 1 | — | <code>PEMU makes sound the same way it makes e</code> |
| `docs/listen.md:49` | — | 45 | <code>put: the reference model (&#96;sw/pemu&#96;) ran the real firmware</code> |
| `docs/listen.md:52` | — | 17, 44 | <code>[&#96;sw/board/midi2pemu.py&#96;](../sw/board/midi2pemu.py), als</code> |
| `docs/listen.md:72` | — | 24 | <code>&#96;python3 sw/board/midi2pemu.py --band song.mid --wav out.wav&#96;</code> |
| `docs/new-protocols.md:10` | 15 | — | <code>Every program PEMU runs, with its size, and what the p</code> |
| `docs/new-protocols.md:166` | — | 23, 51 | <code>scenarios are in [&#96;sw/pemu/more/limits.py&#96;](../sw/pemu/more/li</code> |
| `docs/new-protocols.md:167` | — | 23 | <code>(&#96;cd sw &amp;&amp; python3 -m pemu.more limits&#96;) and pass on the model</code> |
| `docs/new-protocols.md:184` | — | 158 | <code>parity ([&#96;swdhost.py&#96;](../sw/pemu/swdhost.py)) &#124;</code> |
| `docs/new-protocols.md:185` | — | 202 | <code>it stuffing ([&#96;can.py&#96;](../sw/pemu/can.py)) &#124;</code> |
| `docs/new-protocols.md:194` | — | 6, 33 | <code>[&#96;sw/pemu/periph_ext.py&#96;](../sw/pemu/periph_e</code> |
| `docs/new-protocols.md:195` | — | 6, 36 | <code>[&#96;sw/pemu/scenarios_ext.py&#96;](../sw/pemu/scena</code> |
| `docs/new-protocols.md:308` | 60 | — | <code>: the sender stays recessive, PEMU's TXD goes dominant for exactly one</code> |
| `docs/new-protocols.md:378` | — | 47, 66 | <code>tion. The modules are in [&#96;sw/pemu/more/&#96;](../sw/pemu/more/)</code> |
| `docs/new-protocols.md:380` | — | 61 | <code>ios with &#96;cd sw &amp;&amp; python3 -m pemu.more lin&#96;.</code> |
| `docs/new-protocols.md:427` | — | 27, 55 | <code>The scenarios are in [&#96;sw/pemu/more/replay.py&#96;](../sw/pemu/more/re</code> |
| `docs/programming.md:1` | 15 | — | <code># Programming PEMU</code> |
| `docs/programming.md:14` | 46 | — | <code>s how to write a protocol for PEMU. The normative details are</code> |
| `docs/programming.md:34` | — | 12 | <code>python3 -m pemu.asm programs/uart_tx.pasm</code> |
| `docs/programming.md:35` | — | 12 | <code>python3 -m pemu.asm prog.pasm -o prog.hex</code> |
| `docs/programming.md:39` | — | 2 | <code>&#96;pemu.assemble(text)&#96; returns a &#96;Program&#96;</code> |
| `docs/programming.md:108` | — | 34 | <code>a.md](isa.md)). From Python, &#96;pemu.host&#96; builds the register writes:</code> |
| `docs/programming.md:111` | — | 6 | <code>from pemu import assemble_file, EngineConfig,</code> |
| `docs/programming.md:120` | — | 43 | <code>Tapeout demo board, &#96;sw/board/pemu_board.py&#96; does this over</code> |
| `docs/programming.md:209` | — | 93 | <code>shifter ([&#96;swdhost.py&#96;](../sw/pemu/swdhost.py)) &#124;</code> |
| `docs/programming.md:220` | 14 | — | <code>## Appendix: PEMU compared with RP2040 PIO and TI PRU</code> |
| `docs/programming.md:223` | 53 | — | <code>-register and side-set model. PEMU adds features aimed</code> |
| `docs/programming.md:249` | 3 | — | <code>PEMU's include X &lt; Y, X == Y, FIFO level</code> |
| `docs/v5-agent-briefs.md:4` | — | 89 | <code>it (e.g. &#96;git worktree add ../pemu-v5-&lt;x&gt; -b v5-&lt;x&gt; &lt;commit&gt;&#96;); never</code> |
| `docs/v5-agent-briefs.md:6` | — | 66, 117 | <code>tical in behaviour; update sw/pemu/model.py, asm.py, playground (docs/</code> |
| `docs/v5-agent-briefs.md:18` | — | 235 | <code>e using the artefacts from sw/pemu/nn (weights layout, bit-exact Pytho</code> |
| `docs/v5-agent-briefs.md:20` | — | 63 | <code>5, from the 128-run check, sw/pemu/nn/WIN128.md)</code> |
| `docs/v5-agent-briefs.md:23` | — | 70 | <code>ariable-length windows per sw/pemu/nn/VARLEN-PLAN.md (32..128 runs, ti</code> |
| `docs/v5-layout-notes.md:53` | — | 24 | <code>every macro output (as pemu2/wirelingo do), &#96;PNR_CORNERS&#96; inclu</code> |
| `docs/v5-plan.md:1` | 3 | — | <code># PEMU v5 plan (design memo, 5 Dec 2026)</code> |
| `docs/v5-plan.md:3` | — | 62 | <code>ree: /Users/jedd/IdeaProjects/pemu-v5). Fallback: tag &#96;v4-final&#96; / &#96;ma</code> |
| `docs/v5-plan.md:38` | — | 54, 459 | <code>sram.v (macro / behavioural / PEMU_LUTRAM→inferred BRAM), pe_engine.v,</code> |
| `docs/v5-plan.md:47` | — | 13 | <code>Round 3 (sw/pemu/nn/ROUND3.md): on the fresh real te</code> |
| `docs/v5-stage-designs.md:1` | 3 | — | <code># PEMU v5 stage designs (stages 2–7), 5 De</code> |
| `docs/v5-stage-designs.md:313` | — | 141 | <code>ore.v&#96; at &#96;HOOK:S3&#96; only, &#96;sw/pemu/nn/&#96; &#124;</code> |
| `docs/verification.md:14` | 1 | — | <code>PEMU is verified in layers. Each layer c</code> |
| `docs/verification.md:36` | — | 5 | <code>sw/pemu/model.py          src/*.v (RTL)</code> |
| `docs/verification.md:52` | — | 5 | <code>&#96;sw/pemu/model.py&#96; is a cycle-accurate model</code> |
| `docs/verification.md:83` | — | 32, 57 | <code>**On the FPGA:** &#96;python3 -m pemu.fpga lockstep&#96; (&#96;sw/pemu/hwcheck.py</code> |
| `docs/verification.md:107` | — | 19 | <code>(&#96;docs/playground/pemu.js&#96;). &#96;sw/tests/test_playground.py&#96;</code> |
| `docs/verification.md:120` | — | 31 | <code>## 3. Protocol scenarios (&#96;sw/pemu/scenarios.py&#96;)</code> |
| `docs/verification.md:123` | — | 6 | <code>(&#96;sw/pemu/periph.py&#96;): a UART terminal, a UAR</code> |
| `docs/verification.md:158` | — | 42, 61 | <code>protocols (33 scenarios, [&#96;sw/pemu/more/&#96;](../sw/pemu/more/)) &#124; LIN, D</code> |
| `docs/verification.md:160` | 606 | — | <code>g X-ray (5: path calibration, PEMU's own &#96;uart_rx&#96; predicted cell by c</code> |
| `docs/verification.md:550` | — | 20 | <code>by the host (&#96;sw/pemu/can.py&#96;), not by the program.</code> |
| `docs/verification.md:568` | — | 41 | <code>by code we did not write (&#96;sw/pemu/independent.py&#96;)</code> |
| `docs/verification.md:574` | — | 45 | <code>e protocols' specifications. &#96;pemu.independent&#96; runs 26</code> |
| `docs/verification.md:595` | — | 8, 31 | <code>[&#96;sw/pemu/sigrok.py&#96;](../sw/pemu/sigrok.py) p</code> |
| `docs/verification.md:650` | — | 27 | <code>Run: &#96;cd sw &amp;&amp; python3 -m pemu.independent&#96; (the 26 checks, 20 sec</code> |
| `docs/verification.md:651` | — | 13 | <code>&#96;python3 -m pemu.independent --timing real&#96; (the fiv</code> |
| `docs/verification.md:653` | — | 13 | <code>&#96;python3 -m pemu.sigrok_cli export-independent --tim</code> |
| `docs/verification.md:654` | — | 13 | <code>&#96;python3 -m pemu.sigrok_cli compare OUT/manifest.jso</code> |
| `docs/verification.md:1108` | — | 36 | <code>odel and co-simulation**: &#96;sw/pemu/model.py&#96; (and the playground's</code> |
| `docs/verification.md:1109` | — | 4 | <code>&#96;pemu.js&#96;, checked against it) model the</code> |
| `docs/verification.md:1158` | — | 12 | <code>build); &#96;pemu.js&#96; mirrors it and the node compari</code> |
| `docs/verification.md:1166` | — | 37 | <code>enarios** (model and RTL, &#96;sw/pemu/scenarios_s4.py&#96;):</code> |
| `docs/verification.md:1216` | — | 32 | <code>**Recogniser firmware** (&#96;sw/pemu/nn/firmware.py&#96;, seven segments on</code> |
| `docs/verification.md:1219` | — | 26 | <code>(t 32 / t_short 8, &#96;sw/pemu/nn/recogniser.json&#96;). All 80 vector</code> |
| `docs/verification.md:1230` | — | 34 | <code>*Vote rule L1** (round 7, &#96;sw/pemu/nn/ROUND7.md&#96;; owner decision 6 Dec</code> |
| `docs/verification.md:1246` | — | 23 | <code>- **End to end** (&#96;sw/pemu/nn/scenario.py&#96;, model and RTL repl</code> |
| `docs/verification.md:1277` | — | 8 | <code>(&#96;sw/pemu/scenarios_v5.py&#96;, model and RTL ove</code> |
| `docs/verification.md:1310` | — | 27 | <code>- **Model** &#96;Line&#96; in &#96;sw/pemu/model.py&#96;, mirrored in the playgrou</code> |
| `docs/verification.md:1311` | — | 4 | <code>&#96;pemu.js&#96; (the JS-vs-Python traces now wr</code> |
| `docs/verification.md:1357` | — | 21 | <code>**The test mode.** &#96;PEMU_MEMINIT&#96; picks what the memories ho</code> |
| `docs/verification.md:1363` | — | 7 | <code>&#96;sw/pemu/model.py&#96;). The co-simulation fills</code> |
| `docs/verification.md:1369` | — | 44 | <code>ion model itself also takes &#96;+pemu_meminit=&lt;seed&gt;&#96; (same words</code> |
| `docs/verification.md:1371` | — | 26 | <code>&#96;src/pe_sram.v&#96;) and &#96;+pemu_meminit_x&#96;, for runs outside cocotb</code> |
| `docs/verification.md:1409` | — | 35 | <code>test_playground.py&#96; compared &#96;pemu.js&#96; (memories at zero) with a Pytho</code> |
| `docs/writeup-v4.md:3` | — | 3 | <code># PEMU: protocols in firmware, timing in h</code> |
| `docs/writeup-v4.md:9` | — | 3 | <code>**PEMU is a chip design that speaks hardwa</code> |
| `docs/writeup-v4.md:16` | — | 7, 96 | <code>![The PEMU emu, drawn in metal on the chip's o</code> |
| `docs/writeup-v4.md:29` | — | 23 | <code>&#96;uart_tx&#96; firmware on PEMU's reference model; 882 edges, none</code> |
| `docs/writeup-v4.md:45` | — | 23 | <code>decoders agree with PEMU in all 26 cross-checks</code> |
| `docs/writeup-v4.md:60` | — | 3 | <code>![PEMU v5 block diagram: a host talks SPI</code> |
| `docs/writeup-v4.md:69` | — | 9 | <code>amount. PEMU makes **timing the one thing the ha</code> |
| `docs/writeup-v4.md:149` | — | 31, 45, 71 | <code>![A VGA frame produced by the PEMU RTL: the PEMU emu beside the words</code> |
| `docs/writeup-v4.md:176` | — | 26 | <code>datasheet gives. Because PEMU's edges cannot move, it can send a</code> |
| `docs/writeup-v4.md:179` | — | 28 | <code>from simulation.** Against PEMU's own &#96;uart_rx&#96; and sigrok's UART d</code> |
| `docs/writeup-v4.md:195` | — | 30 | <code>*The X-ray explorer painting PEMU's own &#96;uart_rx&#96; map. Simulation; th</code> |
| `docs/writeup-v4.md:212` | — | 18 | <code>([round 7](../sw/pemu/nn/ROUND7.md)). Those figures come</code> |
| `docs/writeup.md:1` | 17 | — | <code># Pin timing on PEMU v5</code> |
| `docs/writeup.md:21` | 173 | — | <code>its header and payload bytes. PEMU has no XOR instruction. The program</code> |

### Pages sources

| File and line | RENAME | KEEP | Excerpt |
| --- | --- | --- | --- |
| `docs/site/build_site.py:25` | 24 | — | <code>DESC = ("Pin timing on PEMU v5 under matched program, host acce</code> |
| `docs/site/build_site.py:42` | 51 | — | <code>/ "favicon.svg").read_text()}PEMU &lt;span&gt;v5&lt;/span&gt;&lt;/a&gt;{items}&lt;/div&gt;&lt;/n</code> |
| `docs/site/build_site.py:46` | 58 | — | <code>="foot"&gt;&lt;div class="inner"&gt;&lt;b&gt;PEMU v5&lt;/b&gt;'</code> |
| `docs/site/build_site.py:134` | — | 27 | <code>still = "media/render/pemu-v5-layout-top-2400.jpg"</code> |
| `docs/site/build_site.py:144` | 44 | — | <code>iewer.html").write_text(page("PEMU v5 layout", body, "viewer.html"))</code> |
| `docs/site/build_site.py:199` | — | 28 | <code>scripts = ["playground/pemu.js", "playground/data.js", "playgro</code> |
| `docs/site/build_site.py:200` | 57 | — | <code>rite_text(page("Pin timing on PEMU v5", body, "index.html", scripts))</code> |
| `docs/site/build_site.py:201` | 53 | — | <code>l").write_text(page("Extras · PEMU v5", extras(render_md, viewer), "ex</code> |
| `docs/site/build_site.py:202` | — | 72 | <code>midi/band-viz.js", "midi/midi2pemu.js", "midi/songs.js",</code> |
| `docs/site/build_site.py:204` | 18 | — | <code>"Explore PEMU’s music, signal recognition, test i</code> |
| `docs/site/build_site.py:205` | 47 | — | <code>rence.html").write_text(page("PEMU v5 reference", reference(viewer), "</code> |
| `docs/site/build_site.py:206` | 42 | — | <code>= {"judges": ("Pin timing on PEMU v5", "index.html"), "band": ("The b</code> |
| `docs/site/build_site.py:212` | 70, 141 | — | <code>xt(page(REFERENCE[name] + " · PEMU v5", body, f"{name}.html", ["report</code> |
| `docs/site/extras.py:9` | — | 19, 58 | <code>"media/render/pemu-v5-hero-1200.webp", "media/render/p</code> |
| `docs/site/extras.py:10` | — | 19, 64 | <code>"media/render/pemu-v5-layout-top-1200.webp", "media/re</code> |
| `docs/site/extras.py:28` | — | 33 | <code>prefix = f"media/render/pemu-v5-{name}"</code> |
| `docs/site/extras.py:46` | — | 16, 33 | <code>const song = PemuViz.songFrom(PEMU_SONGS["gut-genug"]</code> |
| `docs/site/extras.py:48` | — | 23 | <code>const preview = new PemuViz.Viz(document.getElementById("mid</code> |
| `docs/site/extras.py:49` | — | 49 | <code>3, mode: "voices", conv: Midi2Pemu.convert(song, 3),</code> |
| `docs/site/extras.py:111` | 99 | — | <code>mitter releases the bus while PEMU drives the acknowledgement bit", "C</code> |
| `docs/site/extras.py:112` | — | 73 | <code>rame.png", "Emu and the words PEMU and HELLO on a simulated VGA displa</code> |
| `docs/site/manuals.py:68` | — | 56 | <code>t the host](fpga.md#6-talk-to-pemu)"),</code> |
| `docs/site/maple_trace.py:16` | — | 6 | <code>from pemu import sigrok</code> |
| `docs/site/report.js:6` | — | 19 | <code>const example = PEMU_PLAY.EXAMPLES.find(item =&gt; item.id</code> |
| `docs/site/report.js:10` | — | 25 | <code>const session = new PEMU_PLAY.Session(example,</code> |
| `docs/site/report.js:11` | — | 37 | <code>example.engines.map(engine =&gt; PEMU_DATA.programs[engine.prog]),</code> |
| `docs/site/report.js:94` | — | 12, 22 | <code>if (window.PemuBand) PemuBand.attachAll();</code> |

### Playground sources and bundle

| File and line | RENAME | KEEP | Excerpt |
| --- | --- | --- | --- |
| `docs/playground/build.py:1` | — | 63 | <code>dex.html) from template.html, pemu.js,</code> |
| `docs/playground/build.py:19` | — | 6 | <code>from pemu import arrange, music, songs, vga</code> |
| `docs/playground/build.py:25` | — | 21 | <code>song's tick (sw/pemu/arrange.py, no arpeggio)."""</code> |
| `docs/playground/build.py:56` | — | 63 | <code>ld.py from sw/programs and sw/pemu: do not edit.\n"</code> |
| `docs/playground/build.py:59` | — | 26 | <code>"  else root.PEMU_DATA = DATA;\n"</code> |
| `docs/playground/build.py:66` | — | 34 | <code>open(os.path.join(HERE, "pemu.js")).read(), data,</code> |
| `docs/playground/build.py:67` | — | 53 | <code>oin(HERE, "..", "midi", "midi2pemu.js")).read(),</code> |
| `docs/playground/check.js:1` | — | 12 | <code>// Compare pemu.js with the Python model and assemb</code> |
| `docs/playground/check.js:6` | — | 22 | <code>const P = require("./pemu.js");</code> |
| `docs/playground/check_examples.js:4` | — | 22 | <code>const P = require("./pemu.js");</code> |
| `docs/playground/data.js:1` | — | 50 | <code>ld.py from sw/programs and sw/pemu: do not edit.</code> |
| `docs/playground/data.js:3` | — | 1074, 11773, 15261, 33641, 44715, 47029, 49952, 67790, 69878, 81106, 84803, 99806, 106143, 109723, 119241, 120930 | <code>= s[n] ^ E[n-6] ^ E[n-7]\n; (pemu.more.bert.decode_full, which also s</code> |
| `docs/playground/data.js:5` | — | 13 | <code>else root.PEMU_DATA = DATA;</code> |
| `docs/playground/index.html:6` | 8 | — | <code>&lt;title&gt;PEMU Playground&lt;/title&gt;</code> |
| `docs/playground/index.html:8` | 39 | — | <code>me="description" content="Run PEMU v5 firmware in your browser and wat</code> |
| `docs/playground/index.html:256` | 11 | — | <code>&lt;h1&gt;PEMU Playground&lt;/h1&gt;</code> |
| `docs/playground/index.html:259` | 52 | — | <code>Site"&gt;&lt;a href="../index.html"&gt;PEMU home&lt;/a&gt;&lt;a href="../judges.html"&gt;Fo</code> |
| `docs/playground/index.html:342` | 10 | — | <code>&lt;p&gt;PEMU v5 has three engines with 512 words</code> |
| `docs/playground/index.html:358` | — | 4, 42 | <code>// PEMU in JavaScript: the assembler (sw/pe</code> |
| `docs/playground/index.html:359` | — | 14 | <code>// model (sw/pemu/model.py), translated line for line</code> |
| `docs/playground/index.html:1562` | — | 13 | <code>else root.PEMU = api;</code> |
| `docs/playground/index.html:1566` | — | 50 | <code>ld.py from sw/programs and sw/pemu: do not edit.</code> |
| `docs/playground/index.html:1568` | — | 1074, 11773, 15261, 33641, 44715, 47029, 49952, 67790, 69878, 81106, 84803, 99806, 106143, 109723, 119241, 120930 | <code>= s[n] ^ E[n-6] ^ E[n-7]\n; (pemu.more.bert.decode_full, which also s</code> |
| `docs/playground/index.html:1570` | — | 13 | <code>else root.PEMU_DATA = DATA;</code> |
| `docs/playground/index.html:1574` | — | 12, 58 | <code>// MIDI -&gt; PEMU, in the browser: a port of sw/board</code> |
| `docs/playground/index.html:1575` | — | 17 | <code>// MIDI) and sw/pemu/arrange.py (sharing the notes out b</code> |
| `docs/playground/index.html:1668` | — | 27 | <code>// ----- note maths (sw/pemu/music.py) -----</code> |
| `docs/playground/index.html:1685` | — | 26 | <code>// ----- arranging (sw/pemu/arrange.py) -----</code> |
| `docs/playground/index.html:1964` | — | 31 | <code>// ----- the sound card (sw/pemu/dac.py) -----</code> |
| `docs/playground/index.html:2096` | — | 18 | <code>else root.Midi2Pemu = api;</code> |
| `docs/playground/index.html:2100` | — | 16 | <code>// Pictures of PEMU playing: a piano roll of the song (</code> |
| `docs/playground/index.html:2104` | — | 33 | <code>filter's output). Needs midi2pemu.js. No libraries: two canvases.</code> |
| `docs/playground/index.html:2107` | — | 23 | <code>const M = root.Midi2Pemu;</code> |
| `docs/playground/index.html:2114` | — | 68 | <code>&amp;&amp; !document.getElementById("pemu-viz-css")) {</code> |
| `docs/playground/index.html:2116` | — | 14 | <code>st.id = "pemu-viz-css";</code> |
| `docs/playground/index.html:2117` | — | 24 | <code>st.textContent = ".pemu-viz{margin:6px 0 4px}" +</code> |
| `docs/playground/index.html:2142` | — | 23 | <code>el.classList.add("pemu-viz");</code> |
| `docs/playground/index.html:2335` | — | 18 | <code>// A song from PEMU_SONGS (songs.js): a MIDI file, or n</code> |
| `docs/playground/index.html:2349` | — | 41 | <code>isten page: every &lt;div class="pemu-viz" data-song data-mode</code> |
| `docs/playground/index.html:2353` | — | 26 | <code>const entry = root.PEMU_SONGS[el.dataset.song];</code> |
| `docs/playground/index.html:2364` | — | 8 | <code>root.PemuViz = { Viz, attachAudio, attachAll,</code> |
| `docs/playground/index.html:2373` | — | 18, 37 | <code>const P = root.PEMU &#124;&#124; require("./pemu.js");</code> |
| `docs/playground/index.html:2374` | — | 21 | <code>const DATA = root.PEMU_DATA &#124;&#124; require("./data.js");</code> |
| `docs/playground/index.html:2491` | — | 51 | <code>om its restarted state (as sw/pemu/host.py start_writes)</code> |
| `docs/playground/index.html:2671` | — | 49 | <code>ed on flag n (voice n), as sw/pemu/music.py tone_program.</code> |
| `docs/playground/index.html:2761` | 69 | — | <code>ext to send", value: "Hi from PEMU!" }],</code> |
| `docs/playground/index.html:2802` | 166 | — | <code>1 draws a 64×32 picture (the PEMU emu, unless you turn it off) that D</code> |
| `docs/playground/index.html:2808` | 58 | — | <code>", label: "Big text", value: "PEMU" }, { id: "line2", label: "Small te</code> |
| `docs/playground/index.html:2937` | — | 13 | <code>else root.PEMU_PLAY = api;</code> |
| `docs/playground/index.html:2946` | — | 18, 37 | <code>const P = root.PEMU &#124;&#124; require("./pemu.js");</code> |
| `docs/playground/index.html:2947` | — | 21 | <code>const DATA = root.PEMU_DATA &#124;&#124; require("./data.js");</code> |
| `docs/playground/index.html:2948` | — | 19 | <code>const PL = root.PEMU_PLAY &#124;&#124; require("./play.js");</code> |
| `docs/playground/index.html:3152` | 14 | — | <code>text: "PEMU has no serial-port circuit. The six</code> |
| `docs/playground/index.html:3165` | 52 | — | <code>x.html", "The write-up", "How PEMU works and how it was checked."],</code> |
| `docs/playground/index.html:3168` | 45, 82 | — | <code>+ "midi/index.html", "MIDI to PEMU", "Turn your own MIDI file into PEM</code> |
| `docs/playground/index.html:3177` | — | 13 | <code>else root.PEMU_TOUR = api;</code> |
| `docs/playground/index.html:3183` | — | 20, 37, 60, 82 | <code>const P = window.PEMU, D = window.PEMU_DATA, PL = window.</code> |
| `docs/playground/index.html:3524` | — | 28 | <code>if (r.song &amp;&amp; window.PemuViz &amp;&amp; D.songs[r.song.key]) {   // t</code> |
| `docs/playground/index.html:3528` | — | 32 | <code>state.viz = new window.PemuViz.Viz(holder, {</code> |
| `docs/playground/index.html:3535` | 117 | — | <code>="../midi/index.html"&gt;MIDI to PEMU&lt;/a&gt; (your own MIDI file).';</code> |
| `docs/playground/pemu.js:1` | — | 4, 42 | <code>// PEMU in JavaScript: the assembler (sw/pe</code> |
| `docs/playground/pemu.js:2` | — | 14 | <code>// model (sw/pemu/model.py), translated line for line</code> |
| `docs/playground/pemu.js:1205` | — | 13 | <code>else root.PEMU = api;</code> |
| `docs/playground/play.js:6` | — | 18, 37 | <code>const P = root.PEMU &#124;&#124; require("./pemu.js");</code> |
| `docs/playground/play.js:7` | — | 21 | <code>const DATA = root.PEMU_DATA &#124;&#124; require("./data.js");</code> |
| `docs/playground/play.js:124` | — | 51 | <code>om its restarted state (as sw/pemu/host.py start_writes)</code> |
| `docs/playground/play.js:304` | — | 49 | <code>ed on flag n (voice n), as sw/pemu/music.py tone_program.</code> |
| `docs/playground/play.js:394` | 69 | — | <code>ext to send", value: "Hi from PEMU!" }],</code> |
| `docs/playground/play.js:435` | 166 | — | <code>1 draws a 64×32 picture (the PEMU emu, unless you turn it off) that D</code> |
| `docs/playground/play.js:441` | 58 | — | <code>", label: "Big text", value: "PEMU" }, { id: "line2", label: "Small te</code> |
| `docs/playground/play.js:570` | — | 13 | <code>else root.PEMU_PLAY = api;</code> |
| `docs/playground/template.html:1` | 8 | — | <code>&lt;title&gt;PEMU Playground&lt;/title&gt;</code> |
| `docs/playground/template.html:3` | 39 | — | <code>me="description" content="Run PEMU v5 firmware in your browser and wat</code> |
| `docs/playground/template.html:249` | 11 | — | <code>&lt;h1&gt;PEMU Playground&lt;/h1&gt;</code> |
| `docs/playground/template.html:252` | 52 | — | <code>Site"&gt;&lt;a href="../index.html"&gt;PEMU home&lt;/a&gt;&lt;a href="../judges.html"&gt;Fo</code> |
| `docs/playground/template.html:335` | 10 | — | <code>&lt;p&gt;PEMU v5 has three engines with 512 words</code> |
| `docs/playground/template.html:354` | — | 20, 37, 60, 82 | <code>const P = window.PEMU, D = window.PEMU_DATA, PL = window.</code> |
| `docs/playground/template.html:695` | — | 28 | <code>if (r.song &amp;&amp; window.PemuViz &amp;&amp; D.songs[r.song.key]) {   // t</code> |
| `docs/playground/template.html:699` | — | 32 | <code>state.viz = new window.PemuViz.Viz(holder, {</code> |
| `docs/playground/template.html:706` | 117 | — | <code>="../midi/index.html"&gt;MIDI to PEMU&lt;/a&gt; (your own MIDI file).';</code> |
| `docs/playground/tour.js:6` | — | 18, 37 | <code>const P = root.PEMU &#124;&#124; require("./pemu.js");</code> |
| `docs/playground/tour.js:7` | — | 21 | <code>const DATA = root.PEMU_DATA &#124;&#124; require("./data.js");</code> |
| `docs/playground/tour.js:8` | — | 19 | <code>const PL = root.PEMU_PLAY &#124;&#124; require("./play.js");</code> |
| `docs/playground/tour.js:212` | 14 | — | <code>text: "PEMU has no serial-port circuit. The six</code> |
| `docs/playground/tour.js:225` | 52 | — | <code>x.html", "The write-up", "How PEMU works and how it was checked."],</code> |
| `docs/playground/tour.js:228` | 45, 82 | — | <code>+ "midi/index.html", "MIDI to PEMU", "Turn your own MIDI file into PEM</code> |
| `docs/playground/tour.js:237` | — | 13 | <code>else root.PEMU_TOUR = api;</code> |

### MIDI and X-ray pages

| File and line | RENAME | KEEP | Excerpt |
| --- | --- | --- | --- |
| `docs/midi/band-smooth-grooves.js:1` | — | 26 | <code>// Smooth Grooves as the PEMU band plays it: made by sw/board/ban</code> |
| `docs/midi/band-smooth-grooves.js:3` | — | 8 | <code>window.PEMU_BAND = {"title":"Smooth Grooves","o</code> |
| `docs/midi/band-viz.js:21` | — | 68 | <code>&amp;&amp; !document.getElementById("pemu-band-css")) {</code> |
| `docs/midi/band-viz.js:23` | — | 14 | <code>st.id = "pemu-band-css";</code> |
| `docs/midi/band-viz.js:232` | — | 15 | <code>if (!root.PEMU_BAND) return;</code> |
| `docs/midi/band-viz.js:235` | — | 36 | <code>if (audio) new Band(el, root.PEMU_BAND, audio);</code> |
| `docs/midi/band-viz.js:239` | — | 8 | <code>root.PemuBand = { Band, attachAll };</code> |
| `docs/midi/index.html:4` | 16 | — | <code>&lt;title&gt;MIDI to PEMU&lt;/title&gt;</code> |
| `docs/midi/index.html:5` | 62 | — | <code>t="Turn a MIDI file into what PEMU plays, and hear it the way the chip</code> |
| `docs/midi/index.html:22` | — | 2 | <code>.pemu-viz { margin: 4px 0 0; }</code> |
| `docs/midi/index.html:59` | 13 | — | <code>&lt;h1&gt;MIDI to PEMU&lt;/h1&gt;</code> |
| `docs/midi/index.html:60` | 44 | — | <code>e"&gt;Turn a MIDI file into what PEMU plays (note words for its &lt;code&gt;ton</code> |
| `docs/midi/index.html:93` | 10 | — | <code>&lt;h2&gt;What PEMU would load&lt;/h2&gt;</code> |
| `docs/midi/index.html:97` | — | 85 | <code>rules as &lt;code&gt;sw/board/midi2pemu.py&lt;/code&gt;): notes are rounded to 16</code> |
| `docs/midi/index.html:102` | — | 19 | <code>&lt;script src="midi2pemu.js"&gt;&lt;/script&gt;</code> |
| `docs/midi/index.html:108` | — | 25, 42 | <code>const M = window.Midi2Pemu, V = window.PemuViz;</code> |
| `docs/midi/index.html:136` | — | 22 | <code>const s = window.PEMU_SONGS[b.dataset.song];</code> |
| `docs/midi/index.html:176` | — | 78 | <code>0 kHz after the RC filter (sw/pemu/dac.py)\n" +</code> |
| `docs/midi/midi2pemu.js:1` | — | 12, 58 | <code>// MIDI -&gt; PEMU, in the browser: a port of sw/board</code> |
| `docs/midi/midi2pemu.js:2` | — | 17 | <code>// MIDI) and sw/pemu/arrange.py (sharing the notes out b</code> |
| `docs/midi/midi2pemu.js:95` | — | 27 | <code>// ----- note maths (sw/pemu/music.py) -----</code> |
| `docs/midi/midi2pemu.js:112` | — | 26 | <code>// ----- arranging (sw/pemu/arrange.py) -----</code> |
| `docs/midi/midi2pemu.js:391` | — | 31 | <code>// ----- the sound card (sw/pemu/dac.py) -----</code> |
| `docs/midi/midi2pemu.js:523` | — | 18 | <code>else root.Midi2Pemu = api;</code> |
| `docs/midi/songs.js:4` | — | 38 | <code>ur three-part arrangement (sw/pemu/songs.py ODE_TO_JOY_3), as notes.</code> |
| `docs/midi/songs.js:5` | — | 8 | <code>window.PEMU_SONGS = {</code> |
| `docs/midi/viz.js:1` | — | 16 | <code>// Pictures of PEMU playing: a piano roll of the song (</code> |
| `docs/midi/viz.js:5` | — | 33 | <code>filter's output). Needs midi2pemu.js. No libraries: two canvases.</code> |
| `docs/midi/viz.js:8` | — | 23 | <code>const M = root.Midi2Pemu;</code> |
| `docs/midi/viz.js:15` | — | 68 | <code>&amp;&amp; !document.getElementById("pemu-viz-css")) {</code> |
| `docs/midi/viz.js:17` | — | 14 | <code>st.id = "pemu-viz-css";</code> |
| `docs/midi/viz.js:18` | — | 24 | <code>st.textContent = ".pemu-viz{margin:6px 0 4px}" +</code> |
| `docs/midi/viz.js:43` | — | 23 | <code>el.classList.add("pemu-viz");</code> |
| `docs/midi/viz.js:236` | — | 18 | <code>// A song from PEMU_SONGS (songs.js): a MIDI file, or n</code> |
| `docs/midi/viz.js:250` | — | 41 | <code>isten page: every &lt;div class="pemu-viz" data-song data-mode</code> |
| `docs/midi/viz.js:254` | — | 26 | <code>const entry = root.PEMU_SONGS[el.dataset.song];</code> |
| `docs/midi/viz.js:265` | — | 8 | <code>root.PemuViz = { Viz, attachAudio, attachAll,</code> |
| `docs/xray-explorer/app.js:5` | — | 20 | <code>const X = window.PEMU_XRAY;</code> |
| `docs/xray-explorer/check.js:1` | — | 56 | <code>JavaScript X-ray (xray.js on pemu.js) with the</code> |
| `docs/xray-explorer/index.html:7` | 35 | — | <code>a name="description" content="PEMU's timing X-ray, live in the browser</code> |
| `docs/xray-explorer/index.html:95` | 41 | — | <code>="brand" href="../index.html"&gt;PEMU&lt;/a&gt;</code> |
| `docs/xray-explorer/index.html:105` | 17 | — | <code>&lt;p class="lead"&gt;PEMU sends a UART receiver a byte of all</code> |
| `docs/xray-explorer/index.html:109` | 21 | — | <code>&lt;p class="lead"&gt;For PEMU's own receiver it runs the &lt;strong&gt;</code> |
| `docs/xray-explorer/index.html:114` | — | 30 | <code>the same as &lt;code&gt;python3 -m pemu.xray_cli self --sim&lt;/code&gt;. The lin</code> |
| `docs/xray-explorer/index.html:120` | 68 | — | <code>dev" value="uart_rx" checked&gt; PEMU &lt;code&gt;uart_rx&lt;/code&gt; (real firmware</code> |
| `docs/xray-explorer/index.html:175` | 15 | — | <code>starts on PEMU's own clock edge, so its edge is sh</code> |
| `docs/xray-explorer/index.html:186` | 77 | — | <code>hip is measured on this page. PEMU's</code> |
| `docs/xray-explorer/index.html:187` | — | 56 | <code>is the real firmware on &lt;code&gt;pemu.js&lt;/code&gt;, the playground's model o</code> |
| `docs/xray-explorer/index.html:194` | — | 10 | <code>&lt;code&gt;sw/pemu/more/xray_devices.py&lt;/code&gt;, with &lt;</code> |
| `docs/xray-explorer/index.html:196` | 12 | — | <code>edge lists PEMU plays (bit time 80 clocks, 625 kbau</code> |
| `docs/xray-explorer/index.html:200` | 9 | — | <code>&lt;footer&gt;PEMU, a programmable protocol emulator c</code> |
| `docs/xray-explorer/index.html:202` | — | 28 | <code>&lt;script src="../playground/pemu.js"&gt;&lt;/script&gt;</code> |
| `docs/xray-explorer/xray.js:4` | — | 48 | <code>tion of the Python that makes PEMU's "self" X-ray maps:</code> |
| `docs/xray-explorer/xray.js:5` | — | 47 | <code>uart_wave                 sw/pemu/more/xray.py</code> |
| `docs/xray-explorer/xray.js:6` | — | 6, 47 | <code>//   PemuLink.shot in "self" mode          sw</code> |
| `docs/xray-explorer/xray.js:7` | — | 47, 65 | <code>s host operations          sw/pemu/bench.py, sw/pemu/hostapi.py</code> |
| `docs/xray-explorer/xray.js:8` | — | 47 | <code>wave, predict_uart_rx      sw/pemu/more/xray_fit.py</code> |
| `docs/xray-explorer/xray.js:9` | — | 47 | <code>self_map, glitch_cells    sw/pemu/more/xray_study.py</code> |
| `docs/xray-explorer/xray.js:10` | — | 47 | <code>rive                       sw/pemu/more/xray_devices.py</code> |
| `docs/xray-explorer/xray.js:11` | — | 40 | <code>ip itself is the playground's pemu.js (checked clock by clock against</code> |
| `docs/xray-explorer/xray.js:15` | — | 18, 49 | <code>const P = root.PEMU &#124;&#124; require("../playground/pemu.js")</code> |
| `docs/xray-explorer/xray.js:16` | — | 21 | <code>const DATA = root.PEMU_DATA &#124;&#124; require("../playground/data</code> |
| `docs/xray-explorer/xray.js:17` | — | 21 | <code>const PLAY = root.PEMU_PLAY &#124;&#124; require("../playground/play</code> |
| `docs/xray-explorer/xray.js:122` | — | 17 | <code>// The bench: pemu.js's Core with ModelBench's clockin</code> |
| `docs/xray-explorer/xray.js:123` | — | 39 | <code>clock, a read takes two) and PemuLink's "self" mode.</code> |
| `docs/xray-explorer/xray.js:234` | — | 6 | <code>// PEMU's own uart_rx, cell by cell, as xra</code> |
| `docs/xray-explorer/xray.js:345` | — | 13 | <code>else root.PEMU_XRAY = api;</code> |

### Figures and media

| File and line | RENAME | KEEP | Excerpt |
| --- | --- | --- | --- |
| `docs/figures/can-ack.svg:261` | 164 | — | <code>rm="rotate(-0 56.7 84.02623)"&gt;PEMU TXD&lt;/text&gt;</code> |
| `docs/figures/label_layout.py:28` | — | 59 | <code>, "tap", "antenna", "dlhrq", "pemu_art")</code> |
| `docs/figures/label_layout.py:46` | — | 31 | <code>elif cell.startswith("pemu_art"):</code> |
| `docs/figures/label_layout.py:74` | 51 | — | <code>+ 45, ay + 40, "chip art: the PEMU emu",</code> |
| `docs/figures/make_figures.py:23` | — | 6 | <code>from pemu import eth  # noqa: E402</code> |
| `docs/figures/make_figures.py:24` | — | 6 | <code>from pemu.bench import ModelBench  # noqa: E4</code> |
| `docs/figures/make_figures.py:25` | — | 6 | <code>from pemu.periph_ext import CanNode  # noqa:</code> |
| `docs/figures/make_figures.py:26` | — | 6 | <code>from pemu.scenarios import ETH_TD, eth_hello,</code> |
| `docs/figures/make_figures.py:27` | — | 6 | <code>from pemu.scenarios_ext import CAN_RX_BIT, CA</code> |
| `docs/figures/make_figures.py:31` | — | 18 | <code># MODEL for pins PEMU drives, MARKET for the other device</code> |
| `docs/figures/make_figures.py:125` | — | 52 | <code>N_RX_BIT, tx_queue=[(0x123, b"PEMU")], ack=False, name="tx")</code> |
| `docs/figures/make_figures.py:129` | — | 74 | <code>erate(trace) if txd == 0)   # PEMU drives the bus</code> |
| `docs/figures/make_figures.py:136` | 46 | — | <code>ender TX", 0, 4.4, MARKET), ("PEMU TXD", 1, 2.2, MODEL), ("bus", 2, 0,</code> |
| `docs/figures/make_figures.py:145` | 45 | — | <code>cks([0.7, 2.9, 5.1], ["bus", "PEMU TXD", "sender TX"])</code> |
| `docs/figures/make_v5_figures.py:78` | 19 | — | <code>s = Svg(388, "PEMU v5 block diagram",</code> |
| `docs/figures/make_v5_figures.py:82` | 23 | — | <code>s.title(124, 30, "PEMU v5 chip  ·  IHP 130 nm  ·  50 MHz")</code> |
| `docs/figures/make_v5_figures.py:113` | — | 19 | <code># numbers: sw/pemu/nn/ROUND6.md (83-16-7), ROUND7.md (</code> |
| `docs/figures/make_v5_figures.py:144` | — | 14 | <code># sizes: pemu.nn.firmware chip_program -&gt; 477 / 4</code> |
| `docs/figures/make_v5_figures.py:186` | 97 | — | <code>cember 2026, each written for PEMU v5 by a "</code> |
| `docs/figures/make_v5_figures.py:191` | 38 | — | <code>ext(16, 52, "Each written for PEMU v5 by a fresh AI agent from the man</code> |
| `docs/figures/make_v5_figures.py:225` | 44 | — | <code>50, "How a protocol becomes a PEMU program",</code> |
| `docs/figures/make_v5_figures.py:231` | 53 | — | <code>ogram", ("2 to 64 lines of", "PEMU assembly")),</code> |
| `docs/figures/make_v5_figures.py:311` | — | 17 | <code># roles: sw/pemu/band.py, sw/programs/edges.pasm, dr</code> |
| `docs/figures/make_v5_figures.py:312` | 23 | — | <code>s = Svg(300, "The PEMU band: what each engine plays",</code> |
| `docs/figures/make_v5_figures.py:317` | 26 | — | <code>s.title(16, 30, "The PEMU band: three engines, ten pins, one</code> |
| `docs/figures/make_v5_figures.py:401` | 59 | — | <code>title"&gt;Area of the signed-off PEMU v5 layout&lt;/title&gt;'</code> |
| `docs/figures/make_v5_figures.py:410` | 19 | — | <code>s = Svg(250, "PEMU instruction encoding",</code> |
| `docs/figures/make_v5_figures.py:434` | 19 | — | <code>s = Svg(420, "PEMU pinout",</code> |
| `docs/figures/make_v5_figures.py:438` | 58 | — | <code>, "n", 6); s.title(400, 210, "PEMU", "nt", "middle", 20)</code> |
| `docs/figures/make_v5_figures.py:478` | 23 | — | <code>s = Svg(150, "Run PEMU on an FPGA in three steps", "Get th</code> |
| `docs/figures/make_v5_figures.py:479` | 27 | — | <code>"then talk to PEMU from Python over the USB serial lin</code> |
| `docs/figures/make_v5_figures.py:482` | — | 82 | <code>, ("3. Talk", ("python3 -m", "pemu.fpga")),</code> |
| `docs/figures/make_v5_figures.py:483` | 17 | — | <code>("PEMU pins", ("on the board's", "headers"</code> |
| `docs/figures/make_xray_figures.py:3` | — | 16 | <code>python3 -m pemu.more.xray_study --json build/xray/s</code> |
| `docs/figures/make_xray_figures.py:6` | 5 | — | <code>The PEMU-self, sigrok, held-out baud and lea</code> |
| `docs/figures/make_xray_figures.py:35` | — | 6 | <code>from pemu.bench import ModelBench  # noqa: E4</code> |
| `docs/figures/make_xray_figures.py:36` | — | 6 | <code>from pemu.more import xray_study as st  # noq</code> |
| `docs/figures/make_xray_figures.py:37` | — | 6, 40 | <code>from pemu.more.xray import DirectLink, PemuLi</code> |
| `docs/figures/make_xray_figures.py:38` | — | 6 | <code>from pemu.more.xray_devices import random_uar</code> |
| `docs/figures/make_xray_figures.py:39` | — | 6 | <code>from pemu.more.xray_fit import (p_pass, uart_</code> |
| `docs/figures/make_xray_figures.py:82` | — | 12 | <code>link = PemuLink(b)</code> |
| `docs/figures/make_xray_figures.py:115` | 78 | — | <code>llator slower than\none 20 ns PEMU clock seen")</code> |
| `docs/figures/make_xray_figures.py:125` | 55 | — | <code>ta out.\nLines: the threshold PEMU inferred; orange band: one tick of</code> |
| `docs/figures/make_xray_figures.py:151` | — | 12 | <code>link = PemuLink(b)</code> |
| `docs/figures/make_xray_figures.py:211` | — | 68 | <code>----------------------------- PEMU's own uart_rx, sigrok</code> |
| `docs/figures/make_xray_figures.py:250` | 20 | — | <code>fig.suptitle(f"PEMU X-rays its own uart_rx (CLKDIV {st_</code> |
| `docs/figures/measure_v5_area.py:2` | 26 | — | <code>"""Measure the submitted PEMU v5 layout. Requires gdstk (pip inst</code> |
| `docs/figures/v5-area.svg:1` | 345 | — | <code>title"&gt;Area of the signed-off PEMU v5 layout&lt;/title&gt;&lt;desc id="area-des</code> |
| `docs/figures/v5-band.svg:1` | 192, 1321 | — | <code>ze="14" role="img"&gt;&lt;title&gt;The PEMU band: what each engine plays&lt;/title</code> |
| `docs/figures/v5-block-diagram.svg:1` | 188, 1222 | — | <code>t-size="14" role="img"&gt;&lt;title&gt;PEMU v5 block diagram&lt;/title&gt;&lt;desc&gt;A hos</code> |
| `docs/figures/v5-encoding.svg:1` | 188 | — | <code>t-size="14" role="img"&gt;&lt;title&gt;PEMU instruction encoding&lt;/title&gt;&lt;desc&gt;E</code> |
| `docs/figures/v5-fpga-steps.svg:1` | 192, 300, 2901 | 2659 | <code>ze="14" role="img"&gt;&lt;title&gt;Run PEMU on an FPGA in three steps&lt;/title&gt;&lt;d</code> |
| `docs/figures/v5-pinout.svg:1` | 188, 1293 | — | <code>t-size="14" role="img"&gt;&lt;title&gt;PEMU pinout&lt;/title&gt;&lt;desc&gt;Inputs ui 0 to</code> |
| `docs/figures/v5-protocol-flow.svg:1` | 213, 1942 | — | <code>itle&gt;How a protocol becomes a PEMU program&lt;/title&gt;&lt;desc&gt;A protocol's r</code> |
| `docs/figures/v5-stranger-grid.svg:1` | 331, 1316 | — | <code>cember 2026, each written for PEMU v5 by a fresh AI agent from the man</code> |
| `docs/media/README.md:12` | 1 | — | <code>PEMU band (docs/band.md). It is rendered</code> |
| `docs/media/README.md:13` | — | 26 | <code>output by &#96;sw/board/midi2pemu.py&#96;, which also checks that every p</code> |
| `docs/media/README.md:17` | — | 27 | <code>python3 sw/board/midi2pemu.py --band --chord-part sw/board/son</code> |
| `docs/media/README.md:28` | — | 127 | <code>ure redraws; emu off; back to PEMU / HELLO &#124; Shot 8 &#124;</code> |
| `docs/media/README.md:37` | — | 40 | <code>programs/uart_tx.pasm&#96; on &#96;sw/pemu&#96;'s reference model once per byte. I</code> |
| `docs/media/README.md:83` | — | 8 | <code>D=/tmp/pemu-media; python3 docs/site/build_site</code> |
| `docs/media/print/lab-checklist.pdf:1` | 1 | — | <code>PEMU lab checklist · Basys 3 + R&amp;S RTB20</code> |
| `docs/media/print/lab-checklist.pdf:3` | 76 | — | <code>tage is REAL HARDWARE (FPGA): PEMU's design on a Basys 3, not the manu</code> |
| `docs/media/print/lab-checklist.pdf:6` | 100 | — | <code>2b · Scope decodes PEMU                               CTRL-</code> |
| `docs/media/print/lab-checklist.pdf:8` | — | 93 | <code>python3 -m pemu.fpga lab spi</code> |
| `docs/media/print/lab-checklist.pdf:15` | — | 93 | <code>python3 -m pemu.fpga lab i2c</code> |
| `docs/media/print/lab-checklist.pdf:21` | — | 93 | <code>python3 -m pemu.fpga lab uart-text</code> |
| `docs/media/print/lab-checklist.pdf:23` | 67 | — | <code>POD LEAD = PEMU PIN</code> |
| `docs/media/print/lab-checklist.pdf:24` | — | 92 | <code>Expect PEMU says hello 0001 CR LF, counting</code> |
| `docs/media/print/lab-checklist.pdf:25` | 49 | — | <code>ASYS 3                        PEMU PIN          USED</code> |
| `docs/media/print/lab-checklist.pdf:28` | 101 | — | <code>2C        2c · A laptop reads PEMU</code> |
| `docs/media/print/lab-checklist.pdf:47` | — | 97 | <code>python3 -m pemu.fpga xray uart --baud 115200</code> |
| `docs/media/print/lab-checklist.pdf:52` | — | 13 | <code>python3 -m pemu.fpga lab uart-random</code> |
| `docs/media/print/lab-checklist.pdf:55` | — | 93 | <code>python3 -m pemu.fpga lab eth</code> |
| `docs/media/src/cards.html:3` | 8 | — | <code>&lt;title&gt;PEMU video cards&lt;/title&gt;</code> |
| `docs/media/src/cards.html:54` | 10 | — | <code>&lt;h1&gt;PEMU&lt;/h1&gt;</code> |
| `docs/media/src/cards.html:60` | 9 | — | <code>&lt;p&gt;PEMU's chip design, the same Verilog tha</code> |
| `docs/media/src/cards.html:83` | 33 | — | <code>&lt;h2 style="font-size:84px"&gt;PEMU: data decides whether a pin changes</code> |
| `docs/media/src/cards.html:96` | 63 | — | <code>(HW, "Real hardware (FPGA)", "PEMU's chip design on a Basys 3 board ·</code> |
| `docs/media/src/cards.html:102` | 61 | — | <code>(HW, "Real hardware (FPGA)", "PEMU's chip design on a Basys 3 · R&amp;amp;</code> |
| `docs/media/src/gen_traces.py:1` | 37 | 71 | <code>the real uart_tx firmware on PEMU's Python reference model (sw/pemu)</code> |
| `docs/media/src/gen_traces.py:14` | — | 6 | <code>from pemu.model import Core, A_PIN_SET, A_CTR</code> |
| `docs/media/src/gen_traces.py:15` | — | 6 | <code>from pemu.host import ModelHost, EngineConfig</code> |
| `docs/media/src/gen_traces.py:16` | — | 6 | <code>from pemu.scenarios import program, UART_TX_P</code> |
| `docs/media/src/lab-checklist.html:3` | 8 | — | <code>&lt;title&gt;PEMU lab checklist&lt;/title&gt;</code> |
| `docs/media/src/lab-checklist.html:34` | 5 | — | <code>&lt;h1&gt;PEMU lab checklist · Basys 3 + R&amp;amp;S R</code> |
| `docs/media/src/lab-checklist.html:35` | 269 | — | <code>&lt;b&gt;REAL HARDWARE (FPGA)&lt;/b&gt;: PEMU's design on a Basys 3, not the manu</code> |
| `docs/media/src/lab-checklist.html:56` | 58 | — | <code>on &lt;span class="t"&gt;pod lead = PEMU pin&lt;/span&gt;&lt;/h2&gt;</code> |
| `docs/media/src/lab-checklist.html:58` | 38 | — | <code>&gt;Lead&lt;/th&gt;&lt;th&gt;Basys 3&lt;/th&gt;&lt;th&gt;PEMU pin&lt;/th&gt;&lt;th&gt;Used&lt;/th&gt;&lt;/tr&gt;</code> |
| `docs/media/src/lab-checklist.html:74` | — | 30 | <code>&lt;span class="cmd"&gt;python3 -m pemu.fpga lab uart-random&lt;/span&gt;</code> |
| `docs/media/src/lab-checklist.html:89` | 24 | — | <code>&lt;h2&gt;2b · Scope decodes PEMU &lt;span class="t"&gt;Ctrl-C between&lt;/spa</code> |
| `docs/media/src/lab-checklist.html:90` | — | 30 | <code>&lt;span class="cmd"&gt;python3 -m pemu.fpga lab spi&lt;/span&gt;</code> |
| `docs/media/src/lab-checklist.html:97` | — | 30 | <code>&lt;span class="cmd"&gt;python3 -m pemu.fpga lab i2c&lt;/span&gt;</code> |
| `docs/media/src/lab-checklist.html:104` | — | 30 | <code>&lt;span class="cmd"&gt;python3 -m pemu.fpga lab uart-text&lt;/span&gt;</code> |
| `docs/media/src/lab-checklist.html:107` | — | 18 | <code>&lt;li&gt;Expect &lt;code&gt;PEMU says hello 0001&lt;/code&gt; CR LF, count</code> |
| `docs/media/src/lab-checklist.html:113` | 25 | — | <code>&lt;h2&gt;2c · A laptop reads PEMU&lt;/h2&gt;</code> |
| `docs/media/src/lab-checklist.html:128` | — | 57 | <code>e="display:inline"&gt;python3 -m pemu.fpga xray uart --baud 115200&lt;/span&gt;</code> |
| `docs/media/src/lab-checklist.html:138` | — | 30 | <code>&lt;span class="cmd"&gt;python3 -m pemu.fpga lab eth&lt;/span&gt;</code> |
| `docs/media/src/pipeline.html:63` | 34 | — | <code>"Plug in an unknown signal. PEMU listens, guesses the protocol famil</code> |
| `docs/media/src/pipeline.html:160` | — | 11 | <code>"\"PEMU says hello…\"");</code> |
| `docs/media/src/promise.html:62` | 20 | — | <code>"Simulation · PEMU's Python reference model · real uar</code> |
| `docs/media/src/rec_play.py:60` | 35 | — | <code>type_into(b, r, "#in-line1", "PEMU")</code> |

### Tool help, usage and printed guidance

| File and line | RENAME | KEEP | Excerpt |
| --- | --- | --- | --- |
| `art/emu.py:1` | 13 | — | <code>"""Draw the PEMU emu: 184 x 179 um art, 4 strips (x</code> |
| `art/make_art.py:19` | — | 36 | <code>e_art.py IMAGE OUTDIR [--name pemu_art] [--pixel 1.0] [--panels 4]</code> |
| `art/make_art.py:147` | — | 40 | <code>d_argument("--name", default="pemu_art")</code> |
| `reproduce.sh:2` | 15 | — | <code># Rerun every PEMU check that needs no chip toolchain</code> |
| `sealed/kit/tools/pemu_asm.py:1` | — | 4 | <code>"""PEMU assembler.</code> |
| `sealed/kit/tools/pemu_asm.py:438` | — | 47 | <code>e.ArgumentParser(description="PEMU assembler")</code> |
| `sealed/kit1b/tools/pemu_asm.py:1` | — | 4 | <code>"""PEMU assembler.</code> |
| `sealed/kit1b/tools/pemu_asm.py:438` | — | 47 | <code>e.ArgumentParser(description="PEMU assembler")</code> |
| `sealed/run.py:341` | — | 51 | <code>"(kit, kit1b, ...): its tools/pemu_asm.py is compared with the assembl</code> |
| `stranger/collect.py:24` | 54 | — | <code>rogram the attempt loads into PEMU (instructions,</code> |
| `stranger/judge.py:7` | — | 45 | <code>dified, pinned commit: see sw/pemu/sigrok.py). The attempt</code> |
| `stranger/judge.py:31` | — | 37 | <code>in's annotations. &#96;python3 -m pemu.sigrok_cli compare</code> |
| `stranger/sandbox.py:19` | — | 8 | <code>sw/pemu/                              the a</code> |
| `stranger/sandbox.py:30` | — | 1 | <code>PEMU_SIGROK_DIR, which &#96;make&#96; prints; ru</code> |
| `stranger/swim/check.py:5` | — | 41 | <code>s stand-in (start() first, sw/pemu/sigrok.py _instance) crashes</code> |
| `sw/board/band2viz.py:6` | — | 40 | <code>are the band's own parts (sw/pemu/band.py build_parts), the ones</code> |
| `sw/board/drums2midi.py:2` | 9 | — | <code>for the PEMU band (kick 36, snare 38, hat 42 on</code> |
| `sw/board/midi2pemu.py:2` | 17 | — | <code>"""MIDI file -&gt; PEMU music: note words, voice parts, and</code> |
| `sw/board/midi2pemu.py:4` | 12 | — | <code># what PEMU would play (words and host writes),</code> |
| `sw/board/midi2pemu.py:5` | — | 27 | <code>python3 sw/board/midi2pemu.py song.mid --bars 1-16 --voices 2</code> |
| `sw/board/midi2pemu.py:6` | — | 41 | <code>song as a Python entry for sw/pemu/songs.py:</code> |
| `sw/board/midi2pemu.py:7` | — | 27 | <code>python3 sw/board/midi2pemu.py song.mid --bars 1-16 --module GU</code> |
| `sw/board/midi2pemu.py:8` | — | 36 | <code>preview WAVs of a song in sw/pemu/songs.py, rendered from the model's</code> |
| `sw/board/midi2pemu.py:9` | — | 27 | <code>python3 sw/board/midi2pemu.py --render GUT_GENUG --voices 2 --</code> |
| `sw/board/midi2pemu.py:13` | — | 7 | <code>by sw/pemu/arrange.py, one steady note per voi</code> |
| `sw/board/midi2pemu.py:19` | — | 40 | <code>eam (sw/programs/dac.pasm, sw/pemu/dac.py):</code> |
| `sw/board/midi2pemu.py:20` | — | 27 | <code>python3 sw/board/midi2pemu.py song.mid --dac --wav out.wav</code> |
| `sw/board/midi2pemu.py:22` | — | 39 | <code>gine 1, drums on engine 2 (sw/pemu/band.py, docs/band.md). A</code> |
| `sw/board/midi2pemu.py:27` | — | 27 | <code>python3 sw/board/midi2pemu.py song.mid --band --wav out.wav</code> |
| `sw/board/midi2pemu.py:28` | — | 27 | <code>python3 sw/board/midi2pemu.py --render GUT_GENUG --band --wav</code> |
| `sw/board/midi2pemu.py:605` | — | 70 | <code>his file, for the demo board (Pemu.dac_play)")</code> |
| `sw/board/midi2pemu.py:618` | — | 50 | <code>("--module", help="print a sw/pemu/songs.py entry with this name")</code> |
| `sw/board/midi2pemu.py:620` | — | 52 | <code>--render", help="a song in sw/pemu/songs.py to render (e.g. GUT_GENUG)</code> |
| `sw/board/pemu_board.py:1` | 4 | — | <code>"""PEMU host driver for MicroPython on the</code> |
| `sw/board/pemu_board.py:3` | — | 6, 24 | <code>Copy pemu_board.py and pemu_demos.py to the b</code> |
| `sw/board/pemu_board.py:5` | — | 16 | <code>&gt;&gt;&gt; import pemu_board</code> |
| `sw/board/pemu_board.py:6` | — | 9 | <code>&gt;&gt;&gt; pemu_board.selftest()          # on-chip</code> |
| `sw/board/pemu_board.py:7` | — | 9 | <code>&gt;&gt;&gt; pemu_board.bringup()           # every o</code> |
| `sw/board/pemu_board.py:8` | — | 16, 27, 32 | <code>&gt;&gt;&gt; chip = pemu_board.Pemu(pemu_board.TTBoardSpi())</code> |
| `sw/board/pemu_board.py:9` | 37 | — | <code>&gt; chip.uart_print("Hello from PEMU\\r\\n")</code> |
| `sw/board/pemu_board.py:16` | — | 52 | <code>been run on silicon yet; the Pemu class above it is</code> |
| `sw/board/pemu_board.py:131` | 33 | — | <code>raise RuntimeError("PEMU not found (ID read %#06x)" % ident)</code> |
| `sw/board/pemu_board.py:435` | — | 29 | <code>frame = eth.udp_frame(b"PEMU Ethernet self-test")</code> |
| `sw/board/pemu_board.py:439` | 12 | — | <code>print("PEMU Ethernet self-test", "PASSED" if ok</code> |
| `sw/board/pemu_board.py:471` | 12 | — | <code>print("PEMU USB self-test", "PASSED" if ok else</code> |
| `sw/board/pemu_board.py:509` | 12 | — | <code>print("PEMU record/replay self-test", "PASSED (</code> |
| `sw/board/pemu_board.py:524` | 12 | — | <code>print("PEMU self-test", "PASSED" if ok else "FA</code> |
| `sw/board/pemu_board.py:553` | 16 | — | <code>print("PEMU bring-up", "at %.1f MHz" % (hz / 1e</code> |
| `sw/pemu/asm.py:1` | 4 | — | <code>"""PEMU assembler.</code> |
| `sw/pemu/asm.py:509` | 47 | — | <code>e.ArgumentParser(description="PEMU assembler")</code> |
| `sw/pemu/autodetect.py:4` | 1 | — | <code>PEMU records it edge by edge with &#96;recor</code> |
| `sw/pemu/autodetect.py:53` | — | 44 | <code>l logic-analyser captures (sw/pemu/realcaptures.py:</code> |
| `sw/pemu/autodetect.py:62` | 1 | — | <code>PEMU as a logic analyser.</code> |
| `sw/pemu/autodetect.py:1939` | — | 64 | <code>"with a random signal from sw/pemu/more/autodetect.py)")</code> |
| `sw/pemu/autodetect.py:1941` | — | 21 | <code>__import__("pemu.more.autodetect", fromlist=["GENERA</code> |
| `sw/pemu/fpga.py:1` | 12 | — | <code>"""Talk to PEMU running on an FPGA board over a USB</code> |
| `sw/pemu/fpga.py:10` | 43 | — | <code>reset PEMU; returns 'R'</code> |
| `sw/pemu/fpga.py:11` | — | 47 | <code>returns b"PEMU"</code> |
| `sw/pemu/fpga.py:12` | 45 | — | <code>returns PEMU's clock in Hz (4 bytes, MSB first)</code> |
| `sw/pemu/fpga.py:16` | 4 | — | <code>of PEMU pins for the other boards.</code> |
| `sw/pemu/fpga.py:20` | — | 16 | <code>python3 -m pemu.fpga ports              list serial</code> |
| `sw/pemu/fpga.py:21` | — | 16 | <code>python3 -m pemu.fpga check              read the ch</code> |
| `sw/pemu/fpga.py:22` | — | 16 | <code>python3 -m pemu.fpga selftest           on-chip UAR</code> |
| `sw/pemu/fpga.py:23` | — | 16 | <code>python3 -m pemu.fpga uart "Hello"       115200 8N1</code> |
| `sw/pemu/fpga.py:24` | — | 16 | <code>python3 -m pemu.fpga peek 0x65 [count]  read regist</code> |
| `sw/pemu/fpga.py:25` | — | 16 | <code>python3 -m pemu.fpga poke 0x49 0x1234   write regis</code> |
| `sw/pemu/fpga.py:26` | — | 16 | <code>python3 -m pemu.fpga eth-selftest       10BASE-T on</code> |
| `sw/pemu/fpga.py:27` | — | 16 | <code>python3 -m pemu.fpga eth-send "text"    broadcast a</code> |
| `sw/pemu/fpga.py:28` | — | 16 | <code>python3 -m pemu.fpga eth-serve          answer ping</code> |
| `sw/pemu/fpga.py:29` | — | 16 | <code>python3 -m pemu.fpga usb-selftest       USB send +</code> |
| `sw/pemu/fpga.py:30` | — | 16 | <code>python3 -m pemu.fpga replay-selftest    record a si</code> |
| `sw/pemu/fpga.py:31` | — | 16 | <code>python3 -m pemu.fpga bringup            every on-ch</code> |
| `sw/pemu/fpga.py:32` | — | 16 | <code>python3 -m pemu.fpga ir-learn           record a TV</code> |
| `sw/pemu/fpga.py:34` | — | 16 | <code>python3 -m pemu.fpga usb-sniff          decode USB</code> |
| `sw/pemu/fpga.py:35` | — | 16 | <code>python3 -m pemu.fpga lockstep           compare the</code> |
| `sw/pemu/fpga.py:36` | — | 16 | <code>python3 -m pemu.fpga vga [--emu] ["TEXT"] a picture</code> |
| `sw/pemu/fpga.py:37` | — | 16 | <code>python3 -m pemu.fpga music              play a tune</code> |
| `sw/pemu/fpga.py:38` | — | 16 | <code>python3 -m pemu.fpga music --song gut-genug --voice</code> |
| `sw/pemu/fpga.py:39` | — | 16 | <code>python3 -m pemu.fpga dac --song smooth-grooves   th</code> |
| `sw/pemu/fpga.py:41` | — | 16 | <code>python3 -m pemu.fpga midi               a MIDI keyb</code> |
| `sw/pemu/fpga.py:42` | — | 16 | <code>python3 -m pemu.fpga xray self          the timing</code> |
| `sw/pemu/fpga.py:43` | — | 16 | <code>python3 -m pemu.fpga bert               bit-error-r</code> |
| `sw/pemu/fpga.py:45` | — | 16 | <code>python3 -m pemu.fpga wire               What is thi</code> |
| `sw/pemu/fpga.py:47` | — | 16 | <code>python3 -m pemu.fpga demo-all           the first h</code> |
| `sw/pemu/fpga.py:49` | — | 16 | <code>python3 -m pemu.fpga lab &lt;signal&gt;       one test si</code> |
| `sw/pemu/fpga.py:55` | 1 | — | <code>PEMU's 'I' reply. If it picks the wrong</code> |
| `sw/pemu/fpga.py:59` | — | 33 | <code>set the environment variable PEMU_PORT. pyserial (python3 -m pip inst</code> |
| `sw/pemu/fpga.py:181` | — | 37 | <code>return ser.read(4) == b"PEMU"</code> |
| `sw/pemu/fpga.py:202` | — | 66 | <code>switched on? Run  python3 -m pemu.fpga ports  to see "</code> |
| `sw/pemu/fpga.py:225` | — | 44 | <code>ort = port or os.environ.get("PEMU_PORT") or find_port(baud)</code> |
| `sw/pemu/fpga.py:266` | — | 23 | <code>if reply != b"PEMU":</code> |
| `sw/pemu/fpga.py:267` | 73 | — | <code>eply {reply!r} to 'I': is the PEMU bitstream loaded?")</code> |
| `sw/pemu/fpga.py:350` | 19 | — | <code>return (f"PEMU is clocked at {hz / 1e6:.3f} MHz on</code> |
| `sw/pemu/fpga.py:354` | 15 | — | <code>return (f"PEMU is clocked at {hz / 1e6:.3f} MHz on</code> |
| `sw/pemu/fpga.py:379` | 30 | — | <code>print(f"FPGA bridge: PEMU clocked at {clock / 1e6:.3f} MHz",</code> |
| `sw/pemu/fpga.py:380` | 13 | 44 | <code>print(f"PEMU found: chip ID {chip.read(pemu_boar</code> |
| `sw/pemu/fpga.py:381` | — | 32 | <code>f"version {chip.read(pemu_board.A_VERSION)}", file=out)</code> |
| `sw/pemu/fpga.py:402` | 58 | — | <code>} characters at 115200 8N1 on PEMU pin 12 "</code> |
| `sw/pemu/fpga.py:488` | 13 | — | <code>print(f"PEMU is {args.ip} (MAC 02:50:45:4d:55:01</code> |
| `sw/pemu/fpga.py:552` | 17 | — | <code>print(f"PEMU lockstep FAILED: {e}", file=out)</code> |
| `sw/pemu/fpga.py:555` | 13 | — | <code>print(f"PEMU lockstep PASSED: {n} ticks, every r</code> |
| `sw/pemu/fpga.py:686` | 54 | — | <code>help from the PC: speaker on PEMU pin 7 (Pmod JA10)", file=out)</code> |
| `sw/pemu/fpga.py:700` | 13 | — | <code>f"PEMU pin 7 (Pmod JA10), {'chords' if arp</code> |
| `sw/pemu/fpga.py:742` | 84 | — | <code>ud / 10):.1%} of the link) to PEMU pin 7 "</code> |
| `sw/pemu/fpga.py:760` | 35 | — | <code>print("MIDI synth: MIDI in on PEMU pin 11 (Pmod JC3), speaker on pin 7</code> |
| `sw/pemu/fpga.py:833` | 12 | — | <code>print("PEMU on the FPGA: the no-wiring checks (</code> |
| `sw/pemu/fpga.py:860` | 54 | — | <code>sults)} PASSED: the board and PEMU work.", file=out)</code> |
| `sw/pemu/fpga.py:872` | — | 50 | <code>gumentParser(prog="python3 -m pemu.fpga",</code> |
| `sw/pemu/fpga.py:873` | 54 | — | <code>description="Control PEMU on an FPGA board (Basys 3, ULX3S, "</code> |
| `sw/pemu/fpga.py:875` | — | 54 | <code>ort", default=os.environ.get("PEMU_PORT"),</code> |
| `sw/pemu/fpga.py:877` | — | 32 | <code>"(default: $PEMU_PORT, else auto-detect)")</code> |
| `sw/pemu/fpga.py:883` | 69 | — | <code>end text at 115200 8N1 out of PEMU pin 12 "</code> |
| `sw/pemu/fpga.py:930` | 75 | — | <code>a tune from the packet RAM on PEMU pin 7 "</code> |
| `sw/pemu/fpga.py:943` | 60 | — | <code>streamed as a 1-bit signal to PEMU pin 7 (Pmod JA10, through "</code> |
| `sw/pemu/fpga.py:950` | 62 | — | <code>help="MIDI synth: MIDI in on PEMU pin 11, speaker on pin 7 "</code> |
| `sw/pemu/fpga.py:958` | — | 37 | <code>"(see python3 -m pemu.fpga xray --help)", add_help=False)</code> |
| `sw/pemu/fpga.py:974` | 22 | — | <code>"PEMU input pin, in9 = ui_in[1] (default</code> |
| `sw/pemu/fpga.py:985` | 38 | — | <code>help="no wiring: PEMU's other engine sends this signal an</code> |
| `sw/pemu/independent.py:1` | 38 | — | <code>pendent protocol checks: does PEMU really speak each protocol?</code> |
| `sw/pemu/independent.py:33` | — | 25 | <code>cd sw &amp;&amp; python3 -m pemu.independent                # the 26</code> |
| `sw/pemu/independent.py:34` | — | 25 | <code>cd sw &amp;&amp; python3 -m pemu.independent --timing real  # the 5</code> |
| `sw/pemu/independent.py:35` | — | 25 | <code>cd sw &amp;&amp; python3 -m pemu.independent --timing all   # both</code> |
| `sw/pemu/instruments.py:3` | — | 16, 60 | <code>python3 -m pemu.fpga bert       bit-error-rate test</code> |
| `sw/pemu/instruments.py:4` | — | 16, 59 | <code>python3 -m pemu.fpga wire       "What is this wire?</code> |
| `sw/pemu/instruments.py:5` | — | 16 | <code>python3 -m pemu.fpga demo-all   the first hour with</code> |
| `sw/pemu/instruments.py:40` | 17, 57 | — | <code>PIN_NAME = {9: "PEMU pin 9 = ui_in[1] = Pmod JC1", 10: "</code> |
| `sw/pemu/instruments.py:41` | 18, 59 | — | <code>11: "PEMU pin 11 = ui_in[3] = Pmod JC3", 15:</code> |
| `sw/pemu/instruments.py:144` | 50 | — | <code>xternal wire: TX on Pmod JB1 (PEMU pin 8 = uo_out[0]) -&gt; "</code> |
| `sw/pemu/instruments.py:145` | 35 | — | <code>"RX on Pmod JC1 (PEMU pin 9 = ui_in[1])")</code> |
| `sw/pemu/instruments.py:147` | 46 | — | <code>"on-chip loopback (TX = RX = PEMU pin 8, nothing to wire)"</code> |
| `sw/pemu/instruments.py:155` | 74 | — | <code>external else "the loopback: PEMU is not working."),</code> |
| `sw/pemu/instruments.py:304` | 84 | — | <code>ds {DEMOS.get(demo, demo)} on PEMU pin 9 "</code> |
| `sw/pemu/lab.py:1` | — | 50 | <code>an oscilloscope: &#96;python3 -m pemu.fpga lab &lt;signal&gt;&#96;.</code> |
| `sw/pemu/lab.py:3` | 1 | — | <code>PEMU sends one known signal continuously</code> |
| `sw/pemu/lab.py:5` | 15 | — | <code>Pmod name and PEMU pin), the scope settings and what t</code> |
| `sw/pemu/lab.py:10` | — | 20 | <code>uart-text     "PEMU says hello 0001\\r\\n", "... 0002",</code> |
| `sw/pemu/lab.py:11` | — | 20, 32 | <code>spi           "PEMU0001", "PEMU0002", ... as SPI contro</code> |
| `sw/pemu/lab.py:13` | — | 30 | <code>i2c           writes of "PEMU" + a counter byte to address 0x50</code> |
| `sw/pemu/lab.py:20` | — | 35 | <code>iguration as the scenarios in pemu.scenarios. The USB link to the boar</code> |
| `sw/pemu/lab.py:21` | 60 | — | <code>o 16 ms), so the data reaches PEMU through the</code> |
| `sw/pemu/lab.py:55` | — | 20 | <code>"uart-text": "'PEMU says hello 0001' lines on JB7, 8N1</code> |
| `sw/pemu/lab.py:56` | — | 14, 26 | <code>"spi": "'PEMU0001', 'PEMU0002', ... as SPI contro</code> |
| `sw/pemu/lab.py:57` | — | 24 | <code>"i2c": "writes of 'PEMU' + counter to address 0x50 on JA7/J</code> |
| `sw/pemu/lab.py:64` | 19 | — | <code>SCK: ("JA1", "PEMU pin 0 = uio[0]", "JA5"),</code> |
| `sw/pemu/lab.py:65` | 20 | — | <code>MOSI: ("JA2", "PEMU pin 1 = uio[1]", "JA5"),</code> |
| `sw/pemu/lab.py:66` | 20 | — | <code>MISO: ("JA3", "PEMU pin 2 = uio[2]", "JA5"),</code> |
| `sw/pemu/lab.py:67` | 18 | — | <code>CS: ("JA4", "PEMU pin 3 = uio[3]", "JA5"),</code> |
| `sw/pemu/lab.py:68` | 19 | — | <code>SDA: ("JA7", "PEMU pin 4 = uio[4]", "JA11"),</code> |
| `sw/pemu/lab.py:69` | 19 | — | <code>SCL: ("JA8", "PEMU pin 5 = uio[5]", "JA11"),</code> |
| `sw/pemu/lab.py:70` | 27 | — | <code>UART_TX_PIN: ("JB7", "PEMU pin 12 = uo_out[4]", "JB5"),</code> |
| `sw/pemu/lab.py:71` | 20 | — | <code>"rx": ("JC3", "PEMU pin 11 = ui_in[3]", "JC5"),</code> |
| `sw/pemu/lab.py:72` | 24 | — | <code>"td+": ("JXADC2", "PEMU pin 0 = uio[0] (copy without the 20</code> |
| `sw/pemu/lab.py:73` | 24 | — | <code>"td-": ("JXADC8", "PEMU pin 1 = uio[1] (copy without the 20</code> |
| `sw/pemu/lab.py:134` | — | 61 | <code>c_master.pasm changed: update pemu.lab.i2c_program")</code> |
| `sw/pemu/lab.py:139` | — | 14 | <code>return b"PEMU says hello %04d\r\n" % (n % 10000)</code> |
| `sw/pemu/lab.py:143` | — | 14 | <code>return b"PEMU%04d" % (n % 10000)</code> |
| `sw/pemu/lab.py:147` | — | 14 | <code>return b"PEMU" + bytes([n &amp; 0xFF])</code> |
| `sw/pemu/lab.py:151` | — | 14 | <code>return b"PEMU eye diagram %06d" % n</code> |
| `sw/pemu/lab.py:166` | 78 | — | <code>_time(bit)} = {8 * (div + 1)} PEMU clocks")</code> |
| `sw/pemu/lab.py:194` | 48 | — | <code>: the scope's own jitter, not PEMU's). Screenshot both views.")</code> |
| `sw/pemu/lab.py:198` | — | 27 | <code>say(f"uart-text: 'PEMU says hello 0001\\r\\n', then 0002,</code> |
| `sw/pemu/lab.py:217` | 21 | — | <code>say(f"echo: PEMU receives serial on JC3 and sends ev</code> |
| `sw/pemu/lab.py:227` | 14 | — | <code>"PEMU sends back), ground lead on JC5/JB1</code> |
| `sw/pemu/lab.py:234` | 24 | — | <code>"back from PEMU). On the scope each byte on D11 is</code> |
| `sw/pemu/lab.py:236` | 26 | — | <code>"long texts: PEMU keeps 128 bytes.")</code> |
| `sw/pemu/lab.py:241` | 20 | 58, 70 | <code>say(f"spi: PEMU is the SPI controller and sends 'PE</code> |
| `sw/pemu/lab.py:265` | 20 | 59 | <code>say(f"i2c: PEMU is the I2C controller and writes 'P</code> |
| `sw/pemu/lab.py:281` | — | 83 | <code>then the bytes 50 45 4D 55 ('PEMU') and the "</code> |
| `sw/pemu/lab.py:284` | 34 | — | <code>"decodes every byte. PEMU sends the data bytes even after the</code> |
| `sw/pemu/lab.py:287` | — | 61 | <code>ernet frames (UDP broadcasts 'PEMU eye diagram 000001', ...), "</code> |
| `sw/pemu/lab.py:580` | — | 23 | <code>print("python3 -m pemu.fpga lab &lt;signal&gt;   (docs/lab-wirin</code> |
| `sw/pemu/more/__main__.py:1` | — | 15 | <code>"""python3 -m pemu.more &lt;module&gt; [&lt;module&gt; ...]: run t</code> |
| `sw/pemu/more/xray_study.py:3` | — | 16 | <code>python3 -m pemu.more.xray_study [--quick] [--json F</code> |
| `sw/pemu/more/xray_study.py:12` | 20 | — | <code>is what PEMU's pins do (replay is exact to the c</code> |
| `sw/pemu/nn/ci_search.py:10` | — | 15 | <code>python -m pemu.nn.ci_search plan --grid smoke --sh</code> |
| `sw/pemu/nn/ci_search.py:11` | — | 15 | <code>python -m pemu.nn.ci_search prepare SIGROK_DUMPS I</code> |
| `sw/pemu/nn/ci_search.py:12` | — | 15 | <code>python -m pemu.nn.ci_search run --configs ../out/c</code> |
| `sw/pemu/nn/ci_search.py:14` | — | 15 | <code>python -m pemu.nn.ci_search merge ../out/results -</code> |
| `sw/pemu/nn/r6data.py:5` | — | 19 | <code>python3 -I -m pemu.nn.r6data fetch  ROOT          # do</code> |
| `sw/pemu/nn/r6data.py:6` | — | 19 | <code>python3 -I -m pemu.nn.r6data counts ROOT [--json OUT]</code> |
| `sw/pemu/nn/r7data.py:8` | — | 22 | <code>python3 -s -E -m pemu.nn.r7data fetch  [ROOT]</code> |
| `sw/pemu/nn/r7data.py:9` | — | 22 | <code>python3 -s -E -m pemu.nn.r7data counts [ROOT] [--json OUT</code> |
| `sw/pemu/nn/retrain128.py:4` | — | 25 | <code>cd sw &amp;&amp; python3 -m pemu.nn.retrain128 SIGROK_DUMPS IRDB</code> |
| `sw/pemu/nn/round3.py:4` | — | 25 | <code>cd sw &amp;&amp; python3 -m pemu.nn.round3 SIGROK_DUMPS IRDB [UBER_I</code> |
| `sw/pemu/nn/round4.py:8` | — | 16 | <code>python3 -m pemu.nn.round4 lists  DUMPS VEVOR</code> |
| `sw/pemu/nn/round4.py:9` | — | 16 | <code>python3 -m pemu.nn.round4 train  DUMPS IRDB VEVOR [</code> |
| `sw/pemu/nn/round4.py:10` | — | 16 | <code>python3 -m pemu.nn.round4 eval   DUMPS IRDB VEVOR [</code> |
| `sw/pemu/nn/round5.py:5` | — | 16 | <code>python3 -m pemu.nn.round5 counts DUMPS VEVOR</code> |
| `sw/pemu/nn/round5.py:6` | — | 16 | <code>python3 -m pemu.nn.round5 train  DUMPS IRDB VEVOR [</code> |
| `sw/pemu/nn/round5.py:7` | — | 16 | <code>python3 -m pemu.nn.round5 eval   DUMPS IRDB VEVOR [</code> |
| `sw/pemu/nn/round6.py:6` | — | 22 | <code>python3 -s -E -m pemu.nn.round6 split  [R6ROOT]</code> |
| `sw/pemu/nn/round6.py:7` | — | 22 | <code>python3 -s -E -m pemu.nn.round6 train  DUMPS IRDB VEVOR [</code> |
| `sw/pemu/nn/round6.py:8` | — | 22 | <code>python3 -s -E -m pemu.nn.round6 eval   DUMPS IRDB VEVOR [</code> |
| `sw/pemu/nn/round7.py:6` | — | 22 | <code>python3 -s -E -m pemu.nn.round7 split</code> |
| `sw/pemu/nn/round7.py:7` | — | 22 | <code>python3 -s -E -m pemu.nn.round7 counts DUMPS VEVOR</code> |
| `sw/pemu/nn/round7.py:8` | — | 22 | <code>python3 -s -E -m pemu.nn.round7 real</code> |
| `sw/pemu/nn/round7.py:9` | — | 22 | <code>python3 -s -E -m pemu.nn.round7 eval   DUMPS IRDB VEVOR -</code> |
| `sw/pemu/nn/rules_baseline.py:2` | — | 35 | <code>gniser ("What is this wire?", pemu.autodetect) on exactly the real</code> |
| `sw/pemu/nn/rules_baseline.py:5` | — | 16 | <code>python3 -m pemu.nn.rules_baseline SIGROK_DUMPS_DIR</code> |
| `sw/pemu/nn/train.py:3` | — | 16 | <code>python3 -m pemu.nn.train            # family model</code> |
| `sw/pemu/nn/train.py:4` | — | 16 | <code>python3 -m pemu.nn.train --fine     # 17 protocols</code> |
| `sw/pemu/nn/varlen.py:8` | — | 25 | <code>cd sw &amp;&amp; python3 -m pemu.nn.varlen SIGROK_DUMPS IRDB</code> |
| `sw/pemu/nn/varlen.py:9` | — | 25 | <code>cd sw &amp;&amp; python3 -m pemu.nn.varlen SIGROK_DUMPS IRDB --emit</code> |
| `sw/pemu/nn/win128.py:6` | — | 25 | <code>cd sw &amp;&amp; python3 -m pemu.nn.win128 SIGROK_DUMPS IRDB [WEIGHT</code> |
| `sw/pemu/realcaptures.py:6` | — | 40 | <code>ly copy of the v5 branch's sw/pemu/nn/sigrok_dumps.py (loader,</code> |
| `sw/pemu/realcaptures.py:7` | — | 27 | <code>catalogue, labels) and sw/pemu/nn/rules_baseline.py (recordings on</code> |
| `sw/pemu/realcaptures.py:12` | — | 16 | <code>python3 -m pemu.realcaptures DUMPS_DIR [VAL&#124;TEST&#124;bo</code> |
| `sw/pemu/sigrok_cli.py:13` | — | 16, 76 | <code>python3 -m pemu.sigrok_cli export-independent OUT</code> |
| `sw/pemu/sigrok_cli.py:14` | — | 16 | <code>python3 -m pemu.sigrok_cli export-independent --tim</code> |
| `sw/pemu/sigrok_cli.py:16` | — | 16 | <code>python3 -m pemu.sigrok_cli compare OUT/manifest.jso</code> |
| `sw/pemu/xray_cli.py:3` | 52 | 16 | <code>ray_cli self [--clkdiv 9]     PEMU X-rays its own uart_rx:</code> |
| `sw/pemu/xray_cli.py:5` | — | 16 | <code>python3 -m pemu.xray_cli calibrate             a wi</code> |
| `sw/pemu/xray_cli.py:6` | — | 16 | <code>python3 -m pemu.xray_cli ws2812                a WS</code> |
| `sw/pemu/xray_cli.py:7` | — | 16 | <code>python3 -m pemu.xray_cli uart --baud 115200    a UA</code> |
| `sw/pemu/xray_cli.py:13` | — | 19 | <code>Wiring (Basys 3 / pemu.fpga image; on the Tiny Tapeout dem</code> |
| `sw/pemu/xray_cli.py:15` | 13 | — | <code>stimulus  PEMU pin 8 = uo_out[0] = Pmod JB1</code> |
| `sw/pemu/xray_cli.py:16` | 13 | — | <code>response  PEMU pin 9 = ui_in[1]  = Pmod JC1</code> |
| `sw/pemu/xray_cli.py:20` | 45 | — | <code>lour takes the first 24 bits; PEMU reads what it forwards.</code> |
| `sw/pemu/xray_cli.py:116` | 13 | — | <code>print(f"PEMU uart_rx at CLKDIV {div} ({CLK_HZ /</code> |
| `sw/pemu/xray_cli.py:199` | 25 | — | <code>f"relative to PEMU's clock", file=out)</code> |
| `sw/pemu/xray_cli.py:211` | — | 50 | <code>gumentParser(prog="python3 -m pemu.xray_cli",</code> |
| `sw/pemu/xray_cli.py:212` | 46 | — | <code>description="PEMU's timing X-ray: how is another chip</code> |
| `sw/pemu/xray_cli.py:220` | 44 | — | <code>dd_parser("self", help="X-ray PEMU's own uart_rx (no wiring)")</code> |
| `test/stranger_rtl.py:22` | — | 33 | <code>e): --build (default: $TMPDIR/pemu-stranger-build-&lt;sim&gt;[-gl]).</code> |
| `tools/reproduce.py:71` | — | 50 | <code>mp = tempfile.mkdtemp(prefix="pemu_repro_")</code> |
| `tools/reproduce.py:77` | — | 50 | <code>run([self.python, "-c", "from pemu import sigrok; sigrok.decoders_dir(</code> |
| `tools/reproduce.py:209` | — | 57 | <code>ys.path.insert(0, 'sw'); from pemu.scenarios import SCENARIOS;"</code> |
| `tools/reproduce.py:306` | — | 39 | <code>out = c.run([c.python, "-m", "pemu.independent"], "sw", "sigrok.log")</code> |
| `tools/reproduce.py:326` | — | 39 | <code>out = c.run([c.python, "-m", "pemu.sigrok_cli", "export-independent",</code> |
| `tools/reproduce.py:333` | — | 39 | <code>out = c.run([c.python, "-m", "pemu.sigrok_cli", "compare", "--summary"</code> |
| `tools/reproduce.py:367` | — | 44 | <code>, "sigrok decoders, stand-in (pemu.independent)", stage_sigrok, False)</code> |
| `tools/reproduce.py:383` | 53 | — | <code>mentParser(description="Rerun PEMU's checks and print the write-up's n</code> |
| `tools/reproduce.py:408` | 13 | — | <code>print(f"PEMU reproduce ({mode}): {len(only)} sta</code> |
| `tools/reproduce.py:470` | 19 | — | <code>f.write(f"PEMU reproduce ({mode})\n{text}\n")</code> |
| `tools/superopt/check_encoding.py:2` | — | 5 | <code>(sw/pemu/model.py) on random programs from s</code> |
| `tools/superopt/scenario_check.py:6` | — | 23, 45 | <code>The scenario code (sw/pemu/scenarios.py, sw/pemu/more/*.py) is</code> |
| `tools/superopt/superopt.py:1` | 4 | — | <code>"""PEMU superoptimiser: let a solver write</code> |
| `tools/superopt/superopt.py:13` | 21 | — | <code>engine.py turns one PEMU engine into a z3 formula, tick by t</code> |
| `tools/superopt/superopt.py:18` | — | 47 | <code>y checks engine.py against sw/pemu/model.py on random</code> |
| `tools/superopt/superopt.py:33` | — | 9 | <code>sw/pemu/model.py beside the shipped program</code> |
