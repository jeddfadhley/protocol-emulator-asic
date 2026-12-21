#!/usr/bin/env python3
"""Release self-check: nothing unfinished ships, and README numbers match docs/site/sitenums.py.

    python3 tools/selfcheck.py                   # exit 0 when clean; prints every problem otherwise
    python3 tools/selfcheck.py --legacy-writeup  # also the fixed write-up phrase patterns (until the E rewrite lands)

1. No template or to-do text in the public pages: {{NAME}}, TODO, LOCK: comments, "pending",
   "still running", "had not finished when", or wording the release replaced.
2. Every number README.md states for a sitenums key equals that key's value (README_NUMS phrases; read in the README
   and in the sections that moved out of it on 18 Dec, sitenums.README_MOVED). In docs/writeup.md
   every number a reader sees (prose, tables, headings, captions) must be a sitenums value, whole or as a small count with
   its context word in the same sentence, or sit in an allowed phrase (sitenums WRITEUP_NUM_*; check_writeup_numbers).
   Wording is free. --legacy-writeup also runs the fixed phrase patterns of the 14 Dec text (WRITEUP_NUMS). The openings
   of both are checked for their numbers, not their wording (sitenums WRITEUP_LEAD_NUMS, README_LEAD_NUMS).
3. Every workflow run README.md or one of those sections links is a value in sitenums.py (one run per claim).
4. Superseded numbers do not appear on any public page.
5. No merge-conflict markers (<<<<<<<, =======, >>>>>>> at line start) in any tracked file.
6. Every tracked .js file passes `node --check`.
7. Commit links on public pages point at commits in this branch's history, or on a pushed branch (a record not yet on main).
8. docs/board-soak.md's counts equal the sitenums soak-* keys, and docs/verification.md links it.
9. The write-up stays short: at most WRITEUP_PROSE_MAX words of prose (tables, captions, code, headings and pictures
   are not counted), and in its opening (everything above the first "## " heading, the first figure's caption
   included) no sentence over WRITEUP_LEAD_SENTENCE_MAX words, no parenthesis and no semicolon.
10. tools/check_numbers.py: the scorecard is current, every headline number has a source and basis in sitenums.SOURCES,
   and every ratio on the README, write-up, judges page and the site's landing and judges pages is a sitenums value.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "docs" / "site"))
from sitenums import (BLIND_HEADLINE, BLIND_SUBLINE, INFO_DESCRIPTION, LIMITS, N, QUALIFYING, README_DETAIL_LEAD_NUMS, README_LEAD_NUMS,  # noqa: E402
                      STORY_CONDITION, STORY_SENTENCE, WRITEUP_LEAD_NUMS, WRITEUP_LEAD_SENTENCE_MAX, WRITEUP_NUM_ALLOW, WRITEUP_NUM_ALLOW_LEGACY,
                      WRITEUP_NUM_CONTEXT, WRITEUP_NUM_SKIP, WRITEUP_NUM_WINDOW, WRITEUP_PROSE_MAX, WRITEUP_READER_MAX, readme_moved)

# Public pages: what the site, the README and a judge read.
PUBLIC = ["README.md", "docs/power.md", "docs/writeup.md", "docs/verification.md", "docs/judges.md", "docs/info.md",
          "docs/new-protocols.md", "docs/extras.md", "docs/programming.md", "docs/fpga.md",
          "docs/ai-usage.md", "docs/verification-details.md", "stranger/README.md", "docs/board-probe.md", "docs/tt-demoboard.md", "docs/timing-table.md",
          "test/board/2026-12-09-suite/README.md", "stranger/SWEEP-RESULTS.md", "stranger/ROUND3-RESULTS.md",
          "tools/reproduce.py", "docs/site/scrolly.py", "docs/site/results.py", "docs/layout-eq.md", "docs/v5-layout-notes.md",
          "docs/site/front.py", "docs/site/components.py", "docs/site/manuals.py", "docs/site/build_site.py",
          "docs/site/sitenums.py", "docs/judges.md", "docs/board-soak.md"]

BANNED = [r"\{\{[A-Z_ ]+\}\}", r"\bTODO\b", r"TODO-LOCK", r"<!--\s*LOCK:", r"^LOCK:", r"todo-lock", r"\bpending\b", r"still running",
          r"had not finished when", r"gate level running", r"given only the manual", r"cannot enumerate",
          r"(agents|programmers)[^.]*from the manual alone"]

# Numbers that were superseded; each must not appear anywhere public.
SUPERSEDED = [r"64 for a CAN receiver", r"`eth_tx` 16, `eth_rx` 15", r"4\.6 hours", r"about 45 min",
              r"635 of 635", r"two timings measured once", r"47858421343", r"48057862405", r"48280309590",
              r"47921036859", r"47897966685", r"47708336149", r"branch board-probe",
              r"126/126 at three", r"No timed gate-level run of v5 is recorded", r"one engine can test the other",
              r"tells an observer nothing", r"That is the pre-declared score", r"0\.40 mV"]

# README phrase -> sitenums key. Each regex captures the number the README states, or (from 18 Dec) that one of the
# sections moved out of it states (sitenums.README_MOVED): the phrases are read in the README and those sections together.
README_NUMS = [
    (r"setup (\+[\d.]+) ns slow", "signoff-slack", lambda v: v.replace(" ns", "")),
    (r"(\d+ of \d+) tests pass at the slow, typical and fast", "gl-timed-count", None),
    (r"\*\*(\d+ of \d+)\*\*: sigrok logic-level decoders accept", "blind-total", None),
    (r"(\d+) of 68 at the first attempt", "blind-first", None),
    (r"program for (\d+) of the 68; (\d+) of those pass", "blind-new-pass", lambda v: tuple(reversed(v.split(" of ")))),
    (r"decoders accepted (\d+), counting second attempts", "blind-new-pass", lambda v: v.split(" of ")[0]),
    (r"and (\d+) of those also decode on the RTL", "rtl-new-pass", lambda v: v.split(" of ")[0]),
    (r"had a program for the other (\d+)\.", "blind-shipped", None),
    (r"`can_rx_line`\]\([^)]*\) (\d+)", "can-rx-line", None),
    (r"board made (\d+) runs of record", "board-record-runs", None),
    (r"real devices, (\d+) PASS and \d+ FAIL; \d+ of them", "board-record-pass", None),
    (r"real devices, \d+ PASS and (\d+) FAIL; \d+ of them", "board-record-fail", None),
    (r"FAIL; (\d+) of them were on 14 December", "lab14-record-runs", None),
    (r"with (\d+) more off-record diagnostic runs", "lab14-diag-runs", None),
    (r"did not drive (\d+ of) the 73 far enough", "timing-unexercised", lambda v: v + " of"),
    (r"typical corner only, added the SDF's wire delays and setup/hold checks: (\d+ of \d+) pass", "glw-count", None),
    (r"The 68 are (\d+ protocols and \d+ measurement decoders)\.", "blind-split", None),
    (r"Of the (\d+) shipped programs that drive pins", "timing-writers", None),
    (r"programs that drive pins, (\d+) qualify", "timing-fixed", None),
    (r"qualify for the all-data guarantee and (\d+) are flagged", "timing-flagged", None),
    (r"(\d+ of \d+) decode and the RTL equals", "rtl-all68", None),
    (r"`eth_tx_fcs`\]\([^)]*\) (\d+)", "eth-tx-fcs", None),
    (r"`eth_rx_line`\]\([^)]*\) (\d+)", "eth-rx-line", None),
    (r"USB low-speed device \((\d+) instructions\)", "usb-dev", None),
    (r"USB device: (enumerates as .*?) \(\[", "usb-status", None),
    (r"USB HID keyboard \((\d+)\)", "usb-hid", None),
    (r"(\d+) protocols in all", "protocols", None),
    (r"Lockstep co-simulation every clock: (.*?) in every CI run", "lockstep-ci", None),
    (r"in every CI run, (.*?) random clocks in the long run", "long-clocks", None),
    (r"Sequential equivalence, ([\d,]+) comparison points", "eq-points", None),
    (r"\[(\d+)\]\([^)]*\) \(the `formal-pads` workflow name", "isa-run", None),
    (r"Run Chronium at \*\*(\d+ MHz)\*\*", "run-clock", None),
    (r"passes the template STA at (\d+ MHz) \(", "signoff-clock", None),
]

# Wordings of the claim that earlier review rounds found wrong or too strong; none may come back on a public page.
# docs/writeup.md is checked by check_writeup below.
STORY_VARIANTS = [r"but not when", r"\bsuppress(es)? an edge", r"can suppress", r"except through a branch",
                  r"decide the same way for every input", r"decide the same way for any data",
                  r"whose pin timing you can calculate", r"almost any wire protocol",
                  r"data cannot move (its|an) output edge", r"while the program's branches and waits",
                  r"never when", r"(?i)data cannot move an? (pin )?edge", r"tells an observer nothing about the data",
                  r"real gate delays"]
STORY_FIRST = ["docs/info.md"]   # must contain STORY_SENTENCE verbatim (README and write-up: numbers only, check_lead)
LIMITS_PAGES = ["docs/verification.md"]   # must list the LIMITS verbatim (section 4; they were in the README until 18 Dec; the write-up words its own six bullets)

# docs/writeup.md phrase -> sitenums key, as for the README. Each pattern holds a number and the few words that say
# which number it is; none pins a sentence. The opening is checked in check_lead.
WRITEUP_NUMS = [
    (r"fills (8 × 4 tiles)", "tile", None),
    (r"The (\d+) new targets comprised", "blind-new-count", None),
    (r"design clock is (\d+ MHz)", "run-clock", None),
    (r"on all (\d+) protocol output pins", "pad-outputs", None),
    (r"Of the \d+ shipped programs that drive pins, (\d+) qualify", "timing-fixed", None),
    (r"Of the (\d+) shipped programs that drive pins", "timing-writers", None),
    (r"of the (\d+) flagged programs", "timing-flagged", None),
    (r"tried ([\d,]+) program variants", "enum-variants", None),
    (r"\[(\d+ of \d+)\]\([^)]*\) pass with wire delays", "glw-count", None),
    (r"The (\d+) full programs ran with cell delays", "glp-programs", None),
    (r"and (\d+) on the final RTL, with 5 tests added", "mutate-yosys", lambda v: v.split(" of ")[0]),
    (r"misses by ([\d.]+ ns)\]", "sdc-60-miss", None),
    # Round 6 on the board, in the new-protocols section.
    (r"FPGA board ran (\d+) unchanged transmitters", "round6", lambda v: v.split(" of ")[1]),
    (r"prediction of (\d+) passes", "round6-predicted-pass", None),
    (r"The first decoded (\d+) waveforms", "round6", lambda v: v.split(" of ")[0]),
    (r"waveforms and rejected (\d+)", "round6-fail", None),
    (r"Another (\d+) hit faults", "round6-harness", None),
    (r"host read took (\d+ ms)", "round6-link-ms", None),
    (r"for (\d+) of the \d+ predicted passes that failed", "round6-shown", None),
    (r"for \d+ of the (\d+) predicted passes that failed", "round6-unexpected", None),
    # The one count table (model / RTL / board x new 50 / rewritten 18 / all 68): every cell follows from sitenums.
    (r"\| Python model, first attempt \| (\d+) \| \d+ \| \d+ \|", "blind-first", lambda v: str(int(v) - int(N["blind-shipped"]))),
    (r"\| Python model, first attempt \| \d+ \| (\d+) \| \d+ \|", "blind-shipped", None),
    (r"\| Python model, first attempt \| \d+ \| \d+ \| (\d+) \|", "blind-first", None),
    (r"\| Python model, after retries \| (\d+) \| \d+ \| \d+ \|", "blind-new-pass", lambda v: v.split(" of ")[0]),
    (r"\| Python model, after retries \| \d+ \| (\d+) \| \d+ \|", "blind-shipped", None),
    (r"\| Python model, after retries \| \d+ \| \d+ \| (\d+) \|", "blind-total", lambda v: v.split(" of ")[0]),
    (r"\| RTL through the SPI pins \| (\d+) \| \d+ \| \d+ \|", "rtl-new-decoded", lambda v: v.split()[0]),
    (r"\| RTL through the SPI pins \| \d+ \| (\d+) \| \d+ \|", "blind-shipped", None),
    (r"\| RTL through the SPI pins \| \d+ \| \d+ \| (\d+) \|", "rtl-all68", lambda v: v.split(" of ")[0]),
    (r"\| FPGA board, both judges, Round 7c \| (\d+ of \d+) \|", "round7c-new", None),
    (r"\| FPGA board, both judges, Round 7c \| [^|]+\| (\d+ of \d+) \|", "round7c-shipped", None),
    (r"\| FPGA board, both judges, Round 7c \| [^|]+\| [^|]+\| (\d+ of \d+) \|", "round7c", None),
    (r"\| New (\d+) \| Rewritten \d+ \|", "blind-new-count", None),
    (r"\| New \d+ \| Rewritten (\d+) \|", "blind-shipped", None),
    (r"The (\d+) new RTL successes include `ir_irmp`", "rtl-new-decoded", lambda v: v.split()[0]),
    (r"That leaves (\d+) new targets that passed both", "rtl-new-pass", lambda v: v.split()[0]),
    (r"\| All (\d+) \|", "blind-counted", lambda v: v.split()[-1]),
    (r"tool passed ([\d,]+) variants", "enum-qualified", None),
    (r"left ([\d,]+) unfinished", "enum-incomplete", None),
    (r"MHz\]\([^)]*\), (\d+ of \d+) do\.", "gl60-count", None),
    (r"\[(\d+) violations\]", "glw-violations", None),
    (r"Of the (\d+) left", "mutate-survivors", None),
    (r"\[(\d+) change no output", "mutate-equivalent", None),
    (r"and (\d+) were test gaps", "mutate-gaps", None),
    (r"as low as (-[\d.]+ ns)", "input-hold", None),
    (r"output at ([\d,]+ to [\d,]+ clocks)", "bridge-window", None),
    (r"new targets comprised (\d+ protocols and \d+ measurement decoders)\.", "blind-new", None),
    (r"Placed cells take ([\d.]+%) of the core", "area-util", None),
    (r"All ([\d,]+) edges of shipped programs fell on a tick", "timing-edges", None),
    (r"one clock \(([\d.]+ ns)\) wide", "reflex-band", None),
    (r"\[\d+ of the (\d+) published board records\]", "witness-folders", None),
    (r"\[(\d+) of the \d+ published board records\]", "witness-recorded-fail", None),
    (r"\| Python model, after retries \| \d+ \| \d+ \| (\d+) \|", "blind-counted", lambda v: v.split()[0]),
    (r"(\d+ of \d+) sigrok decoders accepted", "blind-new-pass", None),
    (r"\[(\d+ of \d+)\]\([^)]*\) qualifying programs end to end", "ni-all-pass", None),
    (r"proved \[the other (\d+)\]\([^)]*\) with helper invariants", "ni-all-unknown", None),
    (r"Across ([\d,]+) FPGA frames", "bridge-board", lambda v: v.split()[0]),
    (r"(20 million) random clocks", "long-clocks", None),
    (r"([\d,]+) comparison points", "eq-points", None),
    (r"\[(\d+ of \d+)\]\([^)]*\) pass at three corners", "gl-timed-count", None),
    (r"caught (\d+ of \d+)\]", "mutate-blind", None),
    (r"worst setup slack is (\+[\d.]+ ns)", "sdc-50-worst", None),
    # The receive round (stranger/RECEIVE-RESULTS.md)
    (r"before a random draw of (\d+) protocols", "receive-drawn", None),
    (r"\[All (\d+) first hand-ins\]", "receive-pass", None),
    (r"I predicted (\d+)\.", "receive-predicted", None),
]

# Records the write-up leaves to docs/verification.md ("Records behind the write-up"): same check, other file.
VERIFICATION_NUMS = [
    (r"\| Other buffers and clock tree \| ([\d,]+) \|", "area-otherbuf", None),
    # The area table left the write-up with the rewrite of 11 Dec (the write-up links this section).
    (r"the core is ([\d,]+) µm²", "area-core", None),
    (r"\| SRAM macros [^|]*\| 4 \| ([\d,]+) \|", "area-macros", None),
    (r"\| Logic [^|]*\| ([\d,]+) \|", "area-logic", None),
    (r"\| Flip-flops and latches \| ([\d,]+) \|", "area-flops", None),
    (r"\| Timing-repair buffers [^|]*\| ([\d,]+) \|", "area-repair", None),
    (r"\*\*Placed total\*\* \| \*\*([\d,]+)\*\*", "area-cells", None),
    (r"\*\*Placed total\*\* \| \*\*[\d,]+\*\* \| \*\*[\d,]+\*\* \| \*\*([\d.]+%)\*\*", "area-util", None),
    (r"all (\d+) planted errors are caught", "isa-mutations", lambda v: v.split()[0]),
    (r"put (5,000 of 5,000) frames", "bridge-board", None),
    (r"every reply starts (\d+) clocks", "usb-reply-clocks", None),
    (r"(\d+) strict and \d+ raw after Round 3", "round3-strict", None),
    (r"Round 4, (\d+ of \d+) \(", "round4", None),
    (r"The 68 are (\d+ protocols and \d+ measurement decoders)\.", "blind-split", None),
    (r"(\d+ protocols) and the (\d+ measurement decoders) were new", "blind-new", lambda v: tuple(v.replace(" and ", "|").split("|"))),
    (r"; (\d+) it already ships", "blind-shipped", None),
    (r"agrees in (\d+ of \d+) runs", "cleanroom", None),
    (r"The (\d+) surviving mutants", "mutate-survivors", None),
    (r"one by one: (\d+) cannot change", "mutate-equivalent", None),
    (r"and (\d+) were real test gaps", "mutate-gaps", None),
    (r"leaving (\d+) open", "mutate-open", None),
    (r"and ([\d.]+%) of the area the macros leave", "area-util-std", None),
    (r"programs of two to four instructions, in ([\d,]+) variants", "timing-enum-variants", None),
    (r"(Fresh AI agents had [^.]*\.)", "blind-access", None),
    # Moved out of the write-up by the rewrite of 10 Dec (the write-up links this section).
    (r"Of the (\d+) witness folders", "witness-folders", None),
    (r"folders, (\d+) record a FAIL", "witness-recorded-fail", None),
    (r"±150 ns: ([\d,]+ to [\d,]+ ns) and", "ws2812-t0l", None),
    (r"ns and ([\d,]+ to [\d,]+ ns)\s", "ws2812-t1l", None),
    (r"commit/([0-9a-f]{8})\)\);\s+that run.s verdict stays FAIL", "ws2812-fix-rev", None),
    (r"template STA at (\d+ MHz)", "signoff-clock", None),
    (r"with (\+[\d.]+ ns) of setup slack", "signoff-slack", None),
    (r"miss by up to ([\d.]+ ns) with 5 ns pad", "sdc-66-miss", None),
    (r"at 60 MHz by ([\d.]+ ns) if", "sdc-60-miss", None),
    (r"a\s+(\d+)-instruction USB device fit", "usb-dev", None),
]

# Records the write-up leaves to other sections of docs/verification.md: same check, whole file.
VERIFICATION_PAGE_NUMS = [
    (r"(\d+ of \d+) chip tests pass at both corners", "gl-slow66-count", None),
    (r"(\d+ of \d+) random programs equal the Python model", "gl-slow66-random", None),
    (r"timed netlist\*\* \([^)]*\)\): (\d+) jobs", "glp-jobs", None),
    (r"jobs, ([\d,]+) clocks, every output pin equal", "glp-clocks", None),
    (r"ran on 10 Dec: (\d+ agree, \d+ differ)", "judge-replays", None),
    # Moved out of the write-up by the rewrite of 10 Dec.
    (r"for all (\d+) shipped program configurations", "timing-configs", None),
    (r"(\d+) negative checks \(\[formal/ni_pad_sanity", "pad-neg", None),
    (r"Of the \d+, (\d+) write no output pin", "timing-nowrite", None),
    (r"listed tick \((\d+) mismatches\)", "timing-mismatches", None),
    (r"(\d+) of the \d+ shipped programs as they stand", "glp-programs", None),
    (r"\d+ of the (\d+) shipped programs as they stand", "programs-gl", None),
    (r"(\d+ of \d+) at all three corners, with a later test list", "gl-timed-66-count", None),
    (r"and (\d+ of \d+) on the lock commit, after 5 tests", "mutate-yosys", None),
]


# docs/board-soak.md phrase -> sitenums key: the soak's counts (its result table) equal sitenums.
SOAK_NUMS = [
    (r"\| (\d+) runs, [\d,]+ ticks, \d+ mismatches \|", "soak-lockstep-runs"),
    (r"\| \d+ runs, ([\d,]+) ticks, \d+ mismatches \|", "soak-ticks"),
    (r"\| \d+ runs, [\d,]+ ticks, (\d+) mismatches \|", "soak-mismatches"),
    (r"\| (\d+) runs, [\d,]+ bits, \d+ errors \|", "soak-bert-runs"),
    (r"\| \d+ runs, ([\d,]+) bits, \d+ errors \|", "soak-bert-bits"),
    (r"\| \d+ runs, [\d,]+ bits, (\d+) errors \|", "soak-bert-errors"),
    (r"\| Programs rerun after a lost USB reply \| (\d+),", "soak-reruns"),
]


def check_soak(bad):
    """docs/board-soak.md's result table equals sitenums, its rerun table has soak-reruns rows,
    and docs/verification.md links it."""
    text = (ROOT / "docs" / "board-soak.md").read_text()
    for pat, key in SOAK_NUMS:
        hits = re.findall(pat, text)
        if not hits:
            bad.append(f"board-soak: no match for {key} ({pat})")
        for got in hits:
            if got != str(N[key]):
                bad.append(f"board-soak: {key} says {got!r}, sitenums has {N[key]!r}")
    rows = re.findall(r"^\| \d\d:\d\d:\d\d \| \d+ \| \d+ \| `raw/", text, flags=re.M)
    if str(len(rows)) != str(N["soak-reruns"]):
        bad.append(f"board-soak: {len(rows)} rerun rows, sitenums soak-reruns is {N['soak-reruns']}")
    if "(board-soak.md)" not in (ROOT / "docs" / "verification.md").read_text():
        bad.append("verification: docs/verification.md does not link board-soak.md")


def check_why_video(bad):
    """docs/judges.md: one <!-- video --> marker. With sitenums.WHY_VIDEO_ID set, the next line is the plain link that
    GitHub readers see; with no id yet, there is no link (the site's poster says "Video coming soon")."""
    import sitenums
    text = (ROOT / "docs" / "judges.md").read_text()
    if text.count("<!-- video -->") != 1:
        bad.append("docs/judges.md: needs exactly one <!-- video --> marker")
        return
    after = text.split("<!-- video -->", 1)[1].split("\n", 2)
    line = after[1] if len(after) > 1 else ""
    vid = sitenums.WHY_VIDEO_ID
    want = f"[Watch the video: {sitenums.WHY_VIDEO_CAPTION.lower()}](https://www.youtube.com/watch?v={vid})"
    if vid and line != want:
        bad.append(f"docs/judges.md: under <!-- video --> put the line {want}")
    if not vid and "youtube.com" in text:
        bad.append("docs/judges.md: a YouTube link, but sitenums.WHY_VIDEO_ID is not set")


def check_chip3d(bad):
    """The 3D layer view: its data and the vendored three.js match their SHA256SUMS, the data comes from the signed-off
    GDS (the file docs/layout-eq.md reads back), and no site page loads a script from another host."""
    import hashlib
    import json
    for d in (ROOT / "docs/media/chip3d", ROOT / "docs/site/vendor"):
        sums = (d / "SHA256SUMS").read_text().splitlines()
        listed = set()
        for line in sums:
            m = re.match(r"([0-9a-f]{64})  (\S+)$", line)
            if not m:
                continue
            listed.add(m.group(2))
            f = d / m.group(2)
            if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != m.group(1):
                bad.append(f"chip3d: {f.relative_to(ROOT)} does not match {d.relative_to(ROOT)}/SHA256SUMS")
        for f in d.iterdir():
            if f.name != "SHA256SUMS" and f.name not in listed:
                bad.append(f"chip3d: {f.relative_to(ROOT)} is not in SHA256SUMS")
    meta = json.loads((ROOT / "docs/media/chip3d/chip3d.json").read_text())
    if meta["gds_sha256"][:8] not in (ROOT / "docs/layout-eq.md").read_text():
        bad.append("chip3d: chip3d.json gds_sha256 is not the GDS that docs/layout-eq.md reads back")
    for f in sorted((ROOT / "docs/site").glob("*.py")):
        for i, line in enumerate(f.read_text().splitlines(), 1):
            if re.search(r"<script[^>]*\ssrc=[\"'](https?:)?//", line):
                bad.append(f"{f.relative_to(ROOT)}:{i}: loads a script from another host")


POWER_ROWS = [("idle after reset", "power-idle"), ("UART TX 115200", "power-uart"), ("VGA on engines", "power-vga"),
              ("Ethernet loopback", "power-eth")]


def check_power(bad):
    """docs/power.md table totals and run equal sitenums."""
    text = (ROOT / "docs" / "power.md").read_text()
    for label, key in POWER_ROWS:
        m = re.search(rf"^\| {re.escape(label)}[^|]*\| ([\d.]+) \|", text, flags=re.M)
        if not m or m.group(1) != N[key]:
            bad.append(f"power: {key} row says {m.group(1) if m else None!r}, sitenums has {N[key]!r}")
    if f"workflow run {N['power-run']}" not in text:
        bad.append("power: docs/power.md does not cite sitenums power-run")


def plain(md):
    """Markdown as a reader sees it: no comments, link targets, emphasis marks or code ticks."""
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    md = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", md)
    md = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", md)
    return re.sub(r"[*`]", "", md)


def prose_words(md):
    """The words of a markdown page's prose: paragraphs and list items. Not counted: comments, headings, tables,
    pictures, captions (an italic paragraph right after a picture) and code blocks."""
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    md = re.sub(r"^```.*?^```", "", md, flags=re.S | re.M)
    words, after_picture = [], False
    for para in re.split(r"\n\s*\n", md):
        para = para.strip()
        picture, caption = para.startswith("!["), after_picture and re.match(r"\*(?!\*)", para)
        after_picture = picture
        if picture or caption:
            continue
        lines = [l for l in para.splitlines() if not l.startswith(("|", "#"))]
        words += [w for w in plain("\n".join(lines)).split() if re.search(r"\w", w)]
    return words


def sentences(md):
    """The prose sentences of a markdown passage (headings, tables and pictures left out)."""
    lines = [l for l in re.sub(r"<!--.*?-->", "", md, flags=re.S).splitlines() if not l.startswith(("|", "#", "!["))]
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+", plain("\n".join(lines))) if re.search(r"\w", x)]


def check_lead(bad, name, lead, keys):
    """An opening states its headline numbers: every number of each sitenums key appears in it. Wording is free."""
    have = set(re.findall(r"\d[\d,.]*\d|\d", plain(lead)))
    for key in keys:
        for number in re.findall(r"\d[\d,.]*\d|\d", str(N[key])):
            if number not in have:
                bad.append(f"{name}: the opening does not state {number} (sitenums {key} is {N[key]!r})")


NUM_TOKEN = r"(?<![\w.,/#-])[+\-−]?\d+(?:,\d{3})*(?:\.\d+)?(?![\w]|[.,]\d)"


def writeup_reader_text(md):
    """The write-up as a reader meets it, for the number check: prose, tables, headings and captions. Left out: the
    header comment, code blocks, picture alt text, link targets, HTML tags and the WRITEUP_NUM_SKIP sections. Inline
    code becomes the placeholder ‹code› so that the words around it keep their places."""
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    md = re.sub(r"^```.*?^```", "", md, flags=re.S | re.M)
    for head in WRITEUP_NUM_SKIP:
        md = re.sub(rf"^## {re.escape(head)}\n.*?(?=^## |\Z)", "", md, flags=re.S | re.M)
    md = re.sub(r"`[^`\n]*`", "‹code›", md)
    md = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", md)
    md = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", md)
    md = re.sub(r"<[^>]+>", "", md)
    return re.sub(r"\*", "", md)


def number_problems(text):
    """Every number token in text that is not a sitenums value (whole, or a small count with its context word near it)
    and not inside an allowed phrase. Returns (token, excerpt) pairs."""
    ok = bytearray(len(text))

    def mark(a, b):
        ok[a:b] = b"\x01" * (b - a)

    # 1. Whole values: "65 of 68" (and "65 of the 68", "65/68"), values with units, large or decimal numbers.
    for key, value in N.items():
        v = str(value)
        if len(v) > 60 or not re.search(r"\d", v):
            continue
        if re.fullmatch(r"\d+", v) and int(v) < 1000:
            continue  # a small bare count needs its context word (2.)
        forms = [v]
        m = re.fullmatch(r"(\S+) of (\S+)", v)
        if m:
            forms += [f"{m[1]} of the {m[2]}", f"{m[1]}/{m[2]}"]
        for f in forms:
            for hit in re.finditer(r"(?<![\w.])" + re.escape(f) + r"(?![\w]|[.,]\d)", text):
                mark(hit.start(), hit.end())
    # 3. Allowed phrases.
    for pat in WRITEUP_NUM_ALLOW + WRITEUP_NUM_ALLOW_LEGACY:
        for hit in re.finditer(pat, text, flags=re.M):
            mark(hit.start(), hit.end())
    # 2. Small bare counts and ratio sides, with the key's context word in the window (prose) or the row and header (tables).
    table_ctx = {}  # row start -> (row end, header row + row)
    pos, header, prev_table = 0, "", False
    for line in text.splitlines(keepends=True):
        is_row = line.startswith("|")
        if is_row and not prev_table:
            header = line
        if is_row:
            table_ctx[pos] = (pos + len(line), header + " " + line)
        prev_table = is_row
        pos += len(line)
    parts = {}
    for key, rx in WRITEUP_NUM_CONTEXT.items():
        v = str(N[key])
        for n in (v.split(" of ") if re.fullmatch(r"[\d,]+ of [\d,]+", v) else [v] if re.fullmatch(r"[\d,]+", v) else []):
            parts.setdefault(n, []).append(rx)
    row_starts = sorted(table_ctx)
    for hit in re.finditer(NUM_TOKEN, text):
        a, b = hit.span()
        if all(ok[a:b]) or hit.group() not in parts:
            continue
        row = next((s for s in reversed(row_starts) if s <= a < table_ctx[s][0]), None)
        if row is not None:
            ctx = table_ctx[row][1]
        else:
            # The token's own sentence (or list item, caption or heading), at most WRITEUP_NUM_WINDOW characters each side.
            ends = [m.end() for m in re.finditer(r"[.!?](?=\s)|\n\s*\n|\n[-#|]", text[:a])]
            start = max([0] + ends)
            stop = re.search(r"[.!?](?=\s|$)|\n\s*\n|\n[-#|]", text[b:])
            stop = b + stop.start() if stop else len(text)
            ctx = text[max(start, a - WRITEUP_NUM_WINDOW):min(stop, b + WRITEUP_NUM_WINDOW)]
        if any(re.search(rx, ctx, flags=re.I) for rx in parts[hit.group()]):
            mark(a, b)
    out = []
    for hit in re.finditer(NUM_TOKEN, text):
        a, b = hit.span()
        if not all(ok[a:b]):
            out.append((hit.group(), re.sub(r"\s+", " ", text[max(0, a - 50):b + 30]).strip()))
    return out


def check_writeup_numbers(bad):
    """Every number docs/writeup.md shows a reader is a sitenums value or an allowed phrase (sitenums WRITEUP_NUM_*)."""
    text = writeup_reader_text((ROOT / "docs" / "writeup.md").read_text())
    for token, excerpt in number_problems(text):
        bad.append(f"writeup: {token} is not a sitenums value (with its unit or context word) or an allowed phrase: …{excerpt}…")


def check_writeup(bad, legacy=False):
    """The write-up's opening states its headline numbers and stays short; the page states sitenums numbers; every run
    it links is a sitenums value. legacy=True also runs the fixed WRITEUP_NUMS patterns of the 14 Dec text."""
    text = (ROOT / "docs" / "writeup.md").read_text()
    # Include headings, captions and table cells in the reader's count. Exclude code blocks and image alt text.
    visible = plain(re.sub(r"^```.*?^```", "", text, flags=re.M | re.S))
    count = sum(bool(re.search(r"\w", word)) for word in re.split(r"[\s|]+", visible))
    if count > WRITEUP_READER_MAX:
        bad.append(f"writeup: {count} words including tables, limit {WRITEUP_READER_MAX}")
    lead = text.split("-->", 1)[-1].split("\n## ", 1)[0]
    check_lead(bad, "writeup", lead, WRITEUP_LEAD_NUMS)
    words = len(prose_words(text))
    if words > WRITEUP_PROSE_MAX:
        bad.append(f"writeup: {words} words of prose, the limit is {WRITEUP_PROSE_MAX} (sitenums.WRITEUP_PROSE_MAX): cut before adding")
    for sentence in sentences(lead):
        n = len(sentence.split())
        if n > WRITEUP_LEAD_SENTENCE_MAX:
            bad.append(f"writeup: a {n}-word sentence in the opening (limit {WRITEUP_LEAD_SENTENCE_MAX}): {sentence[:80]}")
    for mark, name in (("(", "parenthesis"), (";", "semicolon")):
        if mark in plain(lead):
            bad.append(f"writeup: a {name} in the opening; put the aside in its own sentence or in Limits")
    check_writeup_numbers(bad)
    for pat, key, norm in (WRITEUP_NUMS if legacy else []):
        hits = re.findall(pat, text)
        if not hits:
            bad.append(f"writeup: no match for {key} ({pat})")
            continue
        want = str(N[key]) if norm is None else norm(str(N[key]))
        for got in hits:
            if got != want:
                bad.append(f"writeup: {key} says {got!r}, sitenums has {N[key]!r}")
    values = {str(v) for v in N.values()}
    for run in sorted(set(re.findall(r"actions/runs/(\d+)", text))):
        if run not in values:
            bad.append(f"writeup cites run {run}, which is not a sitenums value")
    page = (ROOT / "docs" / "verification.md").read_text()
    records = page.split("## Records behind the write-up", 1)[-1].split("\n## ", 1)[0]
    for nums, where in ((VERIFICATION_NUMS, records), (VERIFICATION_PAGE_NUMS, page)):
        for pat, key, norm in nums:
            hits = re.findall(pat, where)
            if not hits:
                bad.append(f"verification records: no match for {key} ({pat})")
                continue
            want = str(N[key]) if norm is None else norm(str(N[key]))
            for got in hits:
                if got != want:
                    bad.append(f"verification records: {key} says {got!r}, sitenums has {N[key]!r}")


def check_program_sizes(bad):
    """Every instruction count in docs/new-protocols.md equals the assembler's word count."""
    import sys
    sys.path.insert(0, str(ROOT / "sw"))
    from pemu import asm
    def words(name):
        try:
            r = asm.assemble((ROOT / "sw" / "programs" / f"{name}.pasm").read_text())  # name may be added/<program>
        except Exception:
            return None  # needs host constants (e.g. vga_scene); not checkable alone
        w = r.words if hasattr(r, "words") else (r[0] if isinstance(r, tuple) else r)
        return len(w)
    col = None
    for i, line in enumerate((ROOT / "docs" / "new-protocols.md").read_text().splitlines(), 1):
        if not line.startswith("|"):
            col = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if col is None:
            col = cells.index("Instructions") if "Instructions" in cells else -1
            continue
        if col < 0 or col >= len(cells):
            continue
        names = re.findall(r"\(\.\./sw/programs/((?:added/)?\w+)\.pasm\)", " ".join(cells[:col]))
        sizes = re.findall(r"\d+", cells[col])
        if names and len(names) == len(sizes):
            for n, z in zip(names, sizes):
                w = words(n)
                if w is not None and w != int(z):
                    bad.append(f"new-protocols.md:{i}: {n} is {w} instructions, table says {z}")


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--legacy-writeup", action="store_true",
                    help="also run the fixed write-up phrase patterns (WRITEUP_NUMS) of the 14 Dec text; drop with the E rewrite")
    args = ap.parse_args(argv)
    bad = []
    check_program_sizes(bad)
    check_why_video(bad)
    for rel in PUBLIC:
        p = ROOT / rel
        if not p.exists():
            bad.append(f"missing public page {rel}")
            continue
        for i, line in enumerate(p.read_text().splitlines(), 1):
            # stranger/README.md is the dated rules record: its grading commands keep their runs.
            for pat in BANNED + ([] if rel == "stranger/README.md" else SUPERSEDED):
                if re.search(pat, line) and not (rel.endswith("sitenums.py") and pat == r"\bpending\b"):
                    bad.append(f"{rel}:{i}: '{pat}' in: {line.strip()[:120]}")
    # No merge-conflict markers anywhere in the tracked tree.
    import subprocess
    out = subprocess.run(["git", "grep", "-nE", r"^(<<<<<<<|=======|>>>>>>>)( |$)"], cwd=ROOT,
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if not line.split(":", 1)[0].endswith((".rst", ".adoc")):
            bad.append(f"conflict marker: {line[:120]}")
    # Every tracked JavaScript file parses (node --check), if node is installed.
    import shutil
    if shutil.which("node"):
        js = subprocess.run(["git", "ls-files", "*.js", "*.mjs"], cwd=ROOT, capture_output=True, text=True).stdout.split()
        for f in js:
            r = subprocess.run(["node", "--check", f], cwd=ROOT, capture_output=True, text=True)
            if r.returncode:
                bad.append(f"node --check {f}: {(r.stderr.strip().splitlines() or ['?'])[-1][:120]}")
    else:
        print("selfcheck: node not installed, JavaScript syntax not checked")
    # Commit links on public pages must point at commits in this branch's history.
    for rel in PUBLIC:
        p = ROOT / rel
        if not p.exists():
            continue
        for sha in set(re.findall(r"protocol-emulator-asic/(?:blob|tree|commit)/([0-9a-f]{7,40})", p.read_text())):
            r = subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"], cwd=ROOT, capture_output=True)
            # A permalink into a record kept on a pushed branch (a pre-registration not yet on main) is also stable.
            pushed = r.returncode and subprocess.run(["git", "branch", "-r", "--contains", sha], cwd=ROOT,
                                                     capture_output=True, text=True).stdout.strip()
            if r.returncode and not pushed:
                bad.append(f"{rel}: commit {sha} is not in this branch's history or on a pushed branch")
    for rel in PUBLIC + ["info.yaml", "docs/playground/template.html"]:
        if rel == "docs/writeup.md" or not (ROOT / rel).exists() or rel.endswith("selfcheck.py"):
            continue
        for i, line in enumerate((ROOT / rel).read_text().splitlines(), 1):
            for pat in STORY_VARIANTS:
                if re.search(pat, line):
                    bad.append(f"{rel}:{i}: claim worded differently ('{pat}'): {line.strip()[:100]}")
    # info.yaml's one-line description is the claim with its condition (owner decision, 11 Dec).
    if f'description:  "{INFO_DESCRIPTION}"' not in (ROOT / "info.yaml").read_text():
        bad.append("info.yaml: the description is not sitenums.INFO_DESCRIPTION verbatim")
    for rel in STORY_FIRST + ["docs/playground/template.html"]:
        text = (ROOT / rel).read_text()
        if STORY_SENTENCE not in text:
            bad.append(f"{rel}: does not contain sitenums.STORY_SENTENCE verbatim")
        if STORY_CONDITION not in text:
            bad.append(f"{rel}: does not contain sitenums.STORY_CONDITION (the claim's condition) verbatim")
    # The one statement of what the timing proofs cover (sitenums.THEOREM, owner OK 21 Dec): word for word on each page.
    from sitenums import THEOREM, THEOREM_PAGES
    for rel in THEOREM_PAGES:
        if THEOREM not in re.sub(r"\s+", " ", plain((ROOT / rel).read_text())):
            bad.append(f"{rel}: does not state sitenums.THEOREM word for word")
    # What the guarantee covers today (owner, 10 Dec, headline option A): one sentence, driven by docs/timing-table.md,
    # right after the claim's condition on the README and write-up (the landing page builds it from sitenums).
    if str(len(QUALIFYING)) != str(N["timing-fixed"]):
        bad.append(f"docs/timing-table.md qualifies {len(QUALIFYING)} configurations, sitenums timing-fixed is {N['timing-fixed']}")
    # The README's opening (everything above its first picture) states the headline numbers; its wording is free.
    check_lead(bad, "README", (ROOT / "README.md").read_text().split("\n![", 1)[0], README_LEAD_NUMS)
    # The sections that moved out of the README on 18 Dec, read where they now live. A missing one is a problem.
    try:
        moved = readme_moved(ROOT)
    except KeyError as e:
        bad.append(e.args[0])
        moved = {}
    # The README's old opening (its result bullets and scope paragraph) still states the numbers it had to.
    check_lead(bad, "README detail (docs/verification.md, Headline results)", moved.get("docs/verification.md, Headline results", ""),
               README_DETAIL_LEAD_NUMS)
    readme_detail = "\n".join(moved.values())
    # Those sections were README text, so they keep the README's public-page checks wherever they live (two of the
    # pages they moved to are not on PUBLIC as a whole): no to-do text, no superseded number, no reworded claim, and
    # commit links that resolve.
    for where, text in moved.items():
        for line in text.splitlines():
            for pat in BANNED + SUPERSEDED:
                if re.search(pat, line):
                    bad.append(f"README detail ({where}): '{pat}' in: {line.strip()[:120]}")
            for pat in STORY_VARIANTS:
                if re.search(pat, line):
                    bad.append(f"README detail ({where}): claim worded differently ('{pat}'): {line.strip()[:100]}")
        for sha in set(re.findall(r"protocol-emulator-asic/(?:blob|tree|commit)/([0-9a-f]{7,40})", text)):
            if subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"], cwd=ROOT, capture_output=True).returncode:
                bad.append(f"README detail ({where}): commit {sha} is not in this branch's history")
    # The headline sentence was in the README's claims table, which moved to docs/verification.md; the full sub-line is
    # in docs/verification.md ("Blind tests: rounds and counts"), which the write-up links. The write-up states the same
    # counts in its own words (WRITEUP_NUMS).
    for rel, names in (("README detail", ("BLIND_HEADLINE",)), ("docs/verification.md", ("BLIND_SUBLINE",))):
        text = moved.get("docs/verification.md, Claims, evidence, rerun", "") if rel == "README detail" else (ROOT / rel).read_text()
        for name, value in (("BLIND_HEADLINE", BLIND_HEADLINE), ("BLIND_SUBLINE", BLIND_SUBLINE)):
            if name not in names:
                continue
            if value not in text:
                bad.append(f"{rel}: does not contain sitenums.{name} verbatim")
    for rel in LIMITS_PAGES:
        text = (ROOT / rel).read_text()
        for lim in LIMITS:
            if f"- {lim}" not in text:
                bad.append(f"{rel}: canonical limit missing: {lim[:60]}")
    readme = (ROOT / "README.md").read_text() + "\n" + readme_detail
    for pat, key, norm in README_NUMS:
        hits = re.findall(pat, readme)
        if not hits:
            bad.append(f"README: no match for {key} ({pat})")
            continue
        want = str(N[key]) if norm is None else norm(str(N[key]))
        for got in hits:
            if got != want:
                bad.append(f"README: {key} says {got!r}, sitenums has {N[key]!r}")
    values = {str(v) for v in N.values()}
    for run in sorted(set(re.findall(r"actions/runs/(\d+)", readme))):
        if run not in values:
            bad.append(f"README cites run {run}, which is not a sitenums value")
    # The landing page says plainly what the chip is first; the short brand line comes after the problem, the fix, the
    # results and the limits (judge panel round 7, judge 4). Its unit is "programs", as in the write-up.
    front = (ROOT / "docs" / "site" / "front.py").read_text()
    hero = front.split("def hero():", 1)[-1].split("\ndef ", 1)[0]
    # From 21 Dec (owner) the video fills the hero; the timing figure with STORY_SHORT left the front page.
    if not 0 <= hero.find("escape(LANDING_WHAT)") < hero.find("hero-limits"):
        bad.append("front.py hero(): LANDING_WHAT first, then the limits line")
    if "configurations" in hero:
        bad.append('front.py hero(): says "configurations"; the landing page and the write-up say "programs"')
    check_writeup(bad, legacy=args.legacy_writeup)
    import check_numbers  # the scorecard, the sources and every ratio on the headline pages (tools/check_numbers.py)
    check_numbers.check(bad)
    check_power(bad)
    check_soak(bad)
    check_chip3d(bad)
    for b in bad:
        print(b)
    wu = len(re.findall(NUM_TOKEN, writeup_reader_text((ROOT / "docs" / "writeup.md").read_text())))
    print(f"selfcheck: {len(bad)} problem(s); {len(README_NUMS)} README phrases and {wu} write-up numbers checked against sitenums.py"
          + (f", plus {len(WRITEUP_NUMS)} legacy write-up phrases" if args.legacy_writeup else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
