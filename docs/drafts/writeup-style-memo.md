# Write-up style memo (Fable, 2026-12-05)

Basis: our writeup.md / judges.md / writeup-v5-outline.md, the competition page, and rival write-ups (Escapement, Wirelingo, MarcosAsh, Plumb, Nuntius, Tave La Rocque, Loom).

## Key findings
- Random-draw flexibility tests are now table stakes (Nuntius 3/3, Escapement 8/8, Tave 18/18, MarcosAsh 6+8). Differentiators for PEMU: the scope "ladder" photo of the promise, the timing X-ray, the data-independence proof, the on-chip recogniser.
- Best practice: plain-language opening (Nuntius), "three new techniques" each as What / Why / How / Evidence, headings that are claims, one memorable sentence, honest predictions before results (Tave), splitting proved / tool-checked / tested (Plumb), a short front page (~1,600 words).
- Avoid: receipts/hashes on the first screen, wall-of-text paragraphs, internal bookkeeping IDs, version archaeology, protocol-name lists as prose, raw-signal screenshots, number-dense bullets (our own risk).

## Recommended structure (~1,950 words)
0 First screen (150): one sentence, hero figure (real hardware), four tagged highlights, status line, tour + video links
1 The idea in one minute (150)
2 Protocols nobody chose (350): stranger draw first, failures + prior prediction; protocol table with an evidence column
3 The promise: data cannot move an edge (250): precise wording, photo vs proof
4 How it works (250): block diagram + annotated UART program
5 Three new techniques (350): two-copy timing proof, timing X-ray, SRAM fetch trick or the recogniser — What/Why/How/Evidence
6 How we know, and what each check would miss (200): one table
7 The chip, and its limits (150)
8 Built with AI; try it (100)
No standalone v5 section: describe one chip; history is one sentence + link.

## Ten writing rules
1 First screen: one sentence, one real-hardware photo, four bullets. 2 Tag every result: Real hardware / Proven / Simulated. 3 ≤2 numbers per sentence; no hashes/run IDs/versions in the body. 4 Paragraphs ≤80 words, sentences ≤25. 5 Headings are claims. 6 Define each term once; never switch words. 7 Each section opens with a figure or table. 8 Techniques use What/Why/How/Evidence. 9 Failures and predictions beside successes. 10 One chip, present tense; cold-reader test with a non-engineer before 18 Jan.

## Three 30-second figures
1 Scope ladder, two panels: many data bytes overlaid with infinite persistence (coarse + fine timebase). Caption "Different data, same edges."
2 Program to waveform: the UART program beside its waveform, tick counts joining each line to its edge.
3 Annotated X-ray map of a real chip ("flat floor = 3-sample vote", "shift = clock error"); simulated map labelled if the bench run fails.
