"""bench.html: the 14 Dec 2026 real-device test matrix on the Basys 3.

Everything on the page is read at build time from the files of record, so nothing is typed twice:
  test/board/declarations/2026-12-14-matrix.md   the declared rows (frozen; never edited)
  test/board/declarations/<row>.md               each row's declaration; "declared at" is the UTC commit time of the
                                                 commit that first added the file (git log --diff-filter=A)
  test/board/2026-12-14-lab/README.md            every run of record and every off-record diagnostic
  test/board/2026-12-14-lab/*/witness.json       each run's verdict as the tool wrote it
  docs/lab-2026-12-14.md                         the rows that had no peer, and why
  docs/figures/data/nine-protocols.md            the nine protocols in the brief (roles, peer, rate, result)
The build stops if a declaration does not predate its first run, or if a README verdict disagrees with its witness.
"""
import json
import posixpath
import re
import subprocess
from datetime import datetime, timezone
from html import escape, unescape as html_unescape

from components import DOCS, REPO, ROOT
from sitenums import BRIEF_PS2, N

LAB = "test/board/2026-12-14-lab"
DECL = "test/board/declarations"
MATRIX = f"{DECL}/2026-12-14-matrix.md"
NINE = "docs/figures/data/nine-protocols.md"
LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]+)\)")
KINDS = {"pass": ("PASS", "✓"), "fail": ("FAIL", "✕"), "fault": ("TEST RIG FAULT", "!"), "none": ("NOT RUN", "–")}


def tables(text):
    """Every markdown table in text as (header cells, rows of cells)."""
    out, block = [], []
    for line in text.splitlines() + [""]:
        if line.startswith("|"):
            block.append([c.strip() for c in line.strip().strip("|").split("|")])
        elif block:
            if len(block) > 2:
                out.append((block[0], block[2:]))
            block = []
    return out


def table_with(text, first_header):
    found = [t for t in tables(text) if t[0][0] == first_header]
    if not found:
        raise ValueError(f"No table starting with '{first_header}'")
    return found


def plain(md):
    """Markdown cell to plain text: links keep their text, emphasis and code marks go."""
    return re.sub(r"[*`]", "", LINK.sub(lambda m: m[1], md)).strip()


def blob(path):
    return f"{REPO}/blob/main/{path}"


def kind_of(verdict):
    v = verdict.upper()
    for key, word in (("fault", "HARNESS FAULT"), ("pass", "PASS"), ("fail", "FAIL")):
        if v.startswith(word):
            return key
    raise ValueError(f"Unknown verdict {verdict!r}")


def declared_at(path):
    """UTC commit time of the commit that first added path."""
    if (ROOT / ".git").exists() and subprocess.run(["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT,
                                                   capture_output=True, text=True).stdout.strip() == "true":
        raise SystemExit("bench.py needs the full git history for declaration times (checkout with fetch-depth: 0)")
    out = subprocess.run(["git", "log", "--diff-filter=A", "--format=%H %ct", "--", path], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout.split()
    if not out:
        raise SystemExit(f"bench.py: no commit adds {path}")
    sha, stamp = out[-2], out[-1]   # oldest adding commit
    return sha, datetime.fromtimestamp(int(stamp), timezone.utc)


def lab_time(hms):
    return datetime.fromisoformat(f"2026-12-14T{hms}+00:00")


def started(folder):
    """The run's start time from its run.json (started_utc), or None if it wrote no witness or no start time."""
    path = ROOT / LAB / folder / "run.json" if folder else None
    if not (path and path.is_file()):
        return None
    stamp = json.loads(path.read_text()).get("started_utc")
    return stamp and datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def witness_verdict(folder):
    return json.loads((ROOT / LAB / folder / "witness.json").read_text())["verdict"]


def runs_of_record(readme):
    (head, rows), _ = table_with(readme, "Time (UTC)")
    runs = []
    for time, protocol, decl, label, verdict, witness in rows:
        decl_file = LINK.search(decl)[2].rsplit("/", 1)[-1]
        folder = LINK.search(witness)
        folder = folder and folder[2].strip("/")
        kind = kind_of(verdict)
        if folder:
            recorded = witness_verdict(folder)
            note = re.search(r"\((witness records \w+)\)", verdict)
            if kind_of(recorded) != kind and not (note and note[1].endswith(recorded)):
                raise ValueError(f"README says {verdict} for {folder}, its witness says {recorded}")
        start = started(folder)
        runs.append(dict(time=time, at=lab_time(time), start=start or lab_time(time), logged=start is None,
                         protocol=protocol, decl=decl_file, label=label, verdict=verdict, kind=kind, folder=folder))
    return runs


def diagnostics(readme):
    _, (head, rows) = table_with(readme, "Time (UTC)")
    groups = []
    for time, protocol, decl, label, verdict, witness in rows:
        folder = LINK.search(witness)[2].strip("/")
        base = ROOT / LAB / folder
        if (base / "witness.json").is_file():
            members = [folder]
        else:
            members = sorted((p.parent.relative_to(ROOT / LAB).as_posix() for p in base.glob("*/witness.json")),
                             key=lambda f: int(f.rsplit("/", 1)[-1].split("-")[0]))
        chips = [(f, kind_of(witness_verdict(f))) for f in members]
        stated = re.match(r"(\d+) (\w+)", verdict)
        want = (int(stated[1]), kind_of(stated[2])) if stated else (1, kind_of(verdict))
        if (len(chips), {k for _, k in chips}) != (want[0], {want[1]}):
            raise ValueError(f"Diagnostic {folder}: README says {verdict}, witnesses say {[k for _, k in chips]}")
        groups.append(dict(time=time, protocol=plain(protocol), label=label, folder=folder, chips=chips))
    return groups


def matrix_rows():
    (head, rows), = table_with((ROOT / MATRIX).read_text(), "Order")
    return [dict(order=int(o), row=re.sub(r"\s*\([^()]*\badded [^()]*\)$", "", plain(r)), decl=LINK.search(d)[2],
                 cell=plain(c)) for o, r, d, tool, image, c in rows]


def unpeered():
    """Rows the lab doc lists as not run, with the intended peer and the doc's reason."""
    text = (DOCS / "lab-2026-12-14.md").read_text()
    part = re.split(r"^## ", text, flags=re.M)
    section = next(p for p in part if p.startswith("Declared tests without a peer"))
    reasons = [s.strip() for s in re.split(r"(?<=\.)\s+", section.split("\n\n")[1].strip())]
    (head, rows), = table_with(section, "Row")
    out = {}
    for row, test, peer, result in rows:
        first = re.split(r",| with ", plain(peer))[0]
        words = [w for w in re.findall(r"[A-Za-z0-9]+", first) if len(w) > 2]
        def score(sentence):
            return sum(any(w.startswith(s) for w in words) for s in re.findall(r"[A-Za-z0-9]+", sentence) if len(s) > 2)
        reason = max(reasons, key=score)
        reason = re.sub(r"\balso ", "", reason)
        out[int(row)] = dict(peer=plain(peer), reason=reason, result=plain(result))
    return out


def peer_of(decl_text, readme_protocol):
    found = re.search(r"\*\*Peer:\*\*\s*(.+)", decl_text)
    if found:
        text = plain(found[1])
        text = re.sub(r"^(the same|an|a|the)\s+", "", text)
        return re.split(r",|;| \(| as the | lent | with ", text)[0].strip()
    # No peer line: the README's protocol column names the device after the protocol.
    parts = [p.strip() for p in readme_protocol.split(",")]
    return parts[1] if len(parts) > 1 else readme_protocol


def absolute(target, base=NINE.rsplit("/", 1)[0]):
    """A link from a markdown file under base as a GitHub URL (anchors and outside links unchanged)."""
    if re.match(r"https?:", target):
        return target
    path, _, frag = target.partition("#")
    return blob(posixpath.normpath(posixpath.join(base, path))) + (f"#{frag}" if frag else "")


def html_cell(md):
    """One markdown table cell as HTML: links made absolute, code marks kept."""
    out = escape(re.sub(r"\*", "", md))
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    return LINK.sub(lambda m: f'<a href="{escape(absolute(html_unescape(m[2])))}">{m[1]}</a>', out)


# One line per protocol for the write-up's tiles (site cards and the SVG): each says what nine-protocols.md says.
# A row whose result of record is a FAIL says so first, then the rerun that passed (the declarations' record rule).
# One line per tile in figures/wu-nine-real.svg (about 39 characters fit). Each says what docs/lab-2026-12-14.md records;
# the squares under it carry the 14 Dec runs, harness faults included.
SHORT = {"UART": "TX 3 rates; RX 2 rates, FAIL at 1.56 MBd", "SPI": "Controller FAIL, then passed on rerun 2",
         "I²C": "Both devices answered (10 Dec)", "USB": "Typed into a Mac (10 Dec)",
         "Ethernet": "lwIP answered 10 of 10 pings (10 Dec)", "JTAG": "Passed once scans were split",
         "SWD": "Port IDs and a boot ROM word, first run", "PS/2": "FAIL (typo, LED errors), rerun 2 passed",
         "CAN": "TX FAIL, then passed; RX Teensy, C2000"}

# Why the passing rerun was allowed, for each row whose result of record is a FAIL. Each cause is in that run's LOG.md
# line (checked at build time by the words in the second field).
RERUN_CAUSE = {"2026-12-14-spi-controller.md": ("Pico reset after the bitstream load", "Pico reset"),
               "2026-12-14-can-tx-teensy.md": ("breadboard rows rewired", "breadboard rows shifted"),
               "2026-12-14-ps2-basys-hid.md": ("typo fixed; the LED command errors were not explained, so the rerun "
                                               "rule was only partly met", "LED glitch cause not found"),
               "2026-12-14-jtag-esp32-chunked.md": ("ESP32 wired up", "not wired")}


# 7x7 pixel-art marks for pass, FAIL and harness fault (write-up cards and figures/wu-nine-real.svg).
PIXEL_MARKS = {"pass": [".......", "......#", ".....##", "#...##.", "##.##..", ".###...", "..#...."],
               "fail": ["#.....#", ".#...#.", "..#.#..", "...#...", "..#.#..", ".#...#.", "#.....#"],
               "fault": ["..###..", "..###..", "..###..", "...#...", ".......", "..###..", "..###.."]}


def pixel_mark(kind, px=2, x0=0, y0=0, fill=None):
    """One mark as SVG rects on a px grid at (x0, y0)."""
    paint = f' fill="{fill}"' if fill else ""
    return "".join(f'<rect x="{x0 + x * px}" y="{y0 + y * px}" width="{px}" height="{px}"{paint}/>'
                   for y, row in enumerate(PIXEL_MARKS[kind]) for x, c in enumerate(row) if c == "#")


def run_link(run):
    """(href, label) for one run of record: its witness README, or LOG.md if it wrote none."""
    label = f"{run['label']}, {run['protocol']}, {run['time']} UTC, {run['verdict']}"
    if run["folder"]:
        return blob(f"{LAB}/{run['folder']}/README.md"), label + f", witness {run['folder']}/"
    return blob(f"{LAB}/LOG.md"), label + ", no witness written: see LOG.md"


def nine_protocols(rows):
    """The brief's nine protocols (docs/figures/data/nine-protocols.md, the table the write-up's figure replaced),
    each with its 14 Dec rows and runs of record."""
    (head, table), = table_with((ROOT / NINE).read_text(), "Protocol")
    tiles = []
    for name, roles, peer, rate, result, timing in table:
        mine = [r for r in rows if r["proto"] == name]
        passed = [r for r in mine if r["kind"] == "pass"]
        link = LINK.search(result)
        target = link and absolute(link[2])
        # Outside this matrix, a protocol counts only if the table links a board record for it.
        tiles.append(dict(name=name, roles=plain(roles), peer=plain(peer), rate=plain(rate), result=plain(result),
                          result_md=result, timing=plain(timing), rows=mine, passed=passed, evidence=target,
                          real=bool(passed) or bool(target and "/test/board/" in target)))
    return tiles


def nine_table(nine):
    heads = ["Protocol", "Roles", "Peer", "Rate", "Result", "Timing tool"]
    body = "".join("<tr>" + f'<th scope="row" id="p-{re.sub(r"[^a-z0-9]+", "", p["name"].lower())}">{escape(p["name"])}</th>'
                   + "".join(f'<td data-label="{h}">{c}</td>' for h, c in zip(heads[1:], [escape(p["roles"]), escape(p["peer"]),
                             escape(p["rate"]), html_cell(p["result_md"]), escape(p["timing"])])) + "</tr>" for p in nine)
    return ('<div class="tw"><table class="stack bench-nine"><thead><tr>' + "".join(f'<th scope="col">{h}</th>' for h in heads)
            + f'</tr></thead><tbody>{body}</tbody></table></div>')


def chip(kind, label, href, text=None):
    word, icon = KINDS[kind]
    shown = text or ("FAULT" if kind == "fault" else word)
    return (f'<a class="bchip {kind}" href="{escape(href)}" title="{escape(label)}">'
            f'<span aria-hidden="true">{icon}</span>{escape(shown)}<span class="vh">: {escape(label)}</span></a>')


def fmt(dt):
    return dt.strftime("%-d Dec %H:%M")


def log_line(time):
    """The LOG.md row text for one run's logged time (first row at that time whose verdict is GO)."""
    for line in (ROOT / LAB / "LOG.md").read_text().splitlines():
        if line.startswith(f"| {time} |") and "**GO**" in line:
            return line
    raise SystemExit(f"bench.py: no GO row at {time} in LOG.md")


def lead(first, declared):
    minutes = int((first - declared).total_seconds() // 60)
    hours, mins = divmod(minutes, 60)
    return (f"{hours} h {mins} min" if hours else f"{mins} min" if mins else f"{int((first - declared).total_seconds())} s")


def build():
    readme = (ROOT / LAB / "README.md").read_text()
    runs = runs_of_record(readme)
    diags = diagnostics(readme)
    absent = unpeered()
    rows = []
    for m in matrix_rows():
        path = f"{DECL}/{m['decl']}"
        sha, at = declared_at(path)
        mine = [r for r in runs if r["decl"] == m["decl"]]
        decl_text = (ROOT / path).read_text()
        if mine:
            main = [r for r in mine if not r["label"].lower().startswith("exact-id")]
            last = [r for r in main if r["at"] == main[-1]["at"]]
            kinds = {r["kind"] for r in last}
            kind = kinds.pop() if len(kinds) == 1 else "fail"
            # Result of record: the first complete run (a harness fault is not complete). Runs at the same time are
            # one run of record per rate; any FAIL among them makes the record a FAIL.
            complete = [r for r in main if r["kind"] != "fault"]
            if complete:
                same = {r["kind"] for r in complete if r["at"] == complete[0]["at"]}
                record = "fail" if "fail" in same else same.pop()
            else:
                record = "fault"
            then = None
            if record == "fail" and kind == "pass":
                if m["decl"] not in RERUN_CAUSE:
                    raise SystemExit(f"bench.py: row {m['order']} passed on a rerun; add its cause to RERUN_CAUSE")
                cause, words = RERUN_CAUSE[m["decl"]]
                if words not in log_line(last[0]["time"]):
                    raise SystemExit(f"bench.py: LOG.md line for row {m['order']}'s passing rerun lacks '{words}'")
                then = f"then GO on {last[0]['label']} ({cause})"
            first_run = min(mine, key=lambda r: r["start"])
            first, logged = first_run["start"], first_run["logged"]
            if not at < first:
                raise SystemExit(f"bench.py: row {m['order']} declared {at} but first ran {first}")
            peer = peer_of(decl_text, mine[0]["protocol"])
        else:
            if m["order"] not in absent:
                raise SystemExit(f"bench.py: row {m['order']} has no run and no not-run entry in the lab doc")
            kind, record, then, first, logged, peer = "none", "none", None, None, False, absent[m["order"]]["peer"].split(",")[0]
        proto = re.split(r"[ ,]", m["row"])[0]
        rows.append(dict(m, path=path, sha=sha, at=at, runs=mine, kind=kind, record=record, then=then, first=first,
                         logged=logged, peer=peer, proto=proto, reason=absent.get(m["order"], {}).get("reason")))
    return rows, runs, diags


def matrix_table(rows):
    heads = ["Row", "Test and peer", "Declared, then first run (UTC)", "Runs in order", "Result of record"]
    body = []
    for r in rows:
        chips = []
        for run in r["runs"]:
            href, label = run_link(run)
            text = ("ID " if run["label"].lower().startswith("exact-id") else "") + ("FAULT" if run["kind"] == "fault" else KINDS[run["kind"]][0])
            chips.append(chip(run["kind"], label, href, text))
        if not chips:
            chips.append(f'<span class="bchip none"><span aria-hidden="true">–</span>NOT RUN</span>')
        decl = (f'<span class="d">Declared '
                f'<a href="{REPO}/commit/{r["sha"]}" title="Commit {r["sha"][:8]}">{fmt(r["at"])}</a></span>')
        if r["first"]:
            verb = "was logged" if r["logged"] else "started"
            when = (f'{decl}<span class="r"><span aria-hidden="true">→ </span><span class="vh">First run </span>{fmt(r["first"])}</span>'
                    f'<span class="gap">Committed {lead(r["first"], r["at"])} before the first run {verb}</span>')
        else:
            when = f'{decl}<span class="r"><span aria-hidden="true">→ </span>not run</span>'
        word, icon = KINDS[r["record"]]
        if r["kind"] == "pass":
            effect = f'<span class="cell">{escape(r["cell"])}</span>'
        elif r["kind"] == "none":
            effect = f'<span class="cell">{escape(r["reason"])}</span>'
        else:
            effect = '<span class="cell">Cell unchanged</span>'
        then = f'<span class="then">{escape(r["then"])}</span>' if r["then"] else ""
        outcome = (f'<span class="boutcome {r["record"]}"><span aria-hidden="true">{icon}</span>{word}</span>'
                   f'{then}{effect}')
        cells = [f'<span class="rowno">{r["order"]}</span>',
                 f'<b><a href="{blob(r["path"])}">{escape(r["row"])}</a></b><span class="peer">{escape(r["peer"])}</span>',
                 when, f'<span class="chips">{"".join(chips)}</span>', outcome]
        body.append(f'<tr id="row-{r["order"]}" class="k-{r["kind"]}">'
                    + "".join(f'<td data-label="{h}">{c}</td>' for h, c in zip(heads, cells)) + '</tr>')
    return ('<div class="tw"><table class="stack bench-matrix"><caption>Declared rows of 14 December 2026, in declared order. '
            'Each chip is one run and opens its witness folder.</caption><thead><tr>'
            + "".join(f'<th scope="col">{h}</th>' for h in heads) + '</tr></thead><tbody>' + "".join(body) + '</tbody></table></div>')


def legend():
    return ('<ul class="bench-legend" aria-label="Chip key">' + "".join(
        f'<li><span class="bchip {k}"><span aria-hidden="true">{icon}</span>{"FAULT" if k == "fault" else word}</span>{say}</li>'
        for k, (word, icon), say in [("pass", KINDS["pass"], "the tool's checks all passed (the log says GO)"),
                                     ("fail", KINDS["fail"], "the tool completed and rejected the run"),
                                     ("fault", KINDS["fault"], "the rig stopped before a verdict"),
                                     ("none", KINDS["none"], "no peer at the lab")]) + '</ul>')


def diag_table(diags):
    rows = []
    for d in diags:
        chips = "".join(chip(k, f"{d['label']}: {f}/, {KINDS[k][0]}", blob(f"{LAB}/{f}/README.md")) for f, k in d["chips"])
        rows.append(f'<tr><td data-label="Time (UTC)">{escape(d["time"])}</td><td data-label="What was checked">{escape(d["protocol"])}</td>'
                    f'<td data-label="Runs">{len(d["chips"])}</td><td data-label="Verdicts"><span class="chips">{chips}</span></td></tr>')
    return ('<div class="tw"><table class="stack bench-diag"><thead><tr><th scope="col">Time (UTC)</th><th scope="col">What was checked</th>'
            '<th scope="col">Runs</th><th scope="col">Verdicts</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>')


def tiles(nine):
    out = []
    for p in nine:
        if p["passed"]:
            where = ", ".join(f'<a href="#row-{r["order"]}">row {r["order"]}</a>' for r in p["passed"])
            where = f"14 Dec: {where}"
        else:
            where = f'<a href="{escape(p["evidence"])}">earlier bench run</a>'
        anchor = re.sub(r"[^a-z0-9]+", "", p["name"].lower())
        out.append(f'<li class="ptile"><a class="lab" href="#p-{anchor}">{escape(p["name"])}</a>'
                   f'<span class="boutcome pass"><span aria-hidden="true">✓</span>Real device</span>'
                   f'<span class="peer">{escape(p["peer"])}</span><span class="where">{where}</span></li>')
    return f'<ul class="ptiles" aria-label="The nine protocols in the brief">{"".join(out)}</ul>'


def bench_page(doc, chapter, stat):
    rows, runs, diags = build()
    nine = nine_protocols(rows)
    real = sum(p["real"] for p in nine)
    ran = [r for r in rows if r["runs"]]
    # Run counts are sitenums' (one definition for every page): a run of record wrote a witness folder. The matrix below
    # also shows the starts that faulted before writing one, and the evening's three runs are in the lab index.
    published = sum(1 for r in runs if r["folder"])
    n_diag = sum(len(d["chips"]) for d in diags)
    assert published == int(N["lab14-record-matrix"]) and len(runs) - published == int(N["lab14-nowitness"]), "matrix runs"
    assert n_diag == int(N["lab14-diag-matrix"]), "matrix-session diagnostics"
    assert real == len(nine) == int(N["brief-board"].split()[0]), "nine protocols"
    index = blob(f"{LAB}/README.md") + "#evening-runs-outside-the-matrix"
    # Site review, 15 Dec: lead with the nine-protocol outcome; the row and run tallies belong with the matrix.
    outcome = ('<div class="stats bench-stats">'
               + stat(f"{real} of {len(nine)}", "protocols in the brief exchanged data with real devices on the Basys 3, an FPGA board, not silicon. " + BRIEF_PS2)
               + '</div>')
    stats = ('<div class="stats bench-stats">'
             + stat(f"{len(rows)} rows", f"declared and committed before they ran. {len(ran)} ran and {len(rows) - len(ran)} had no peer at the lab.")
             + stat(f"{N['lab14-record-runs']} runs", f"of record on 14 December, each with a witness folder: {N['lab14-record-pass']} PASS and {N['lab14-record-fail']} FAIL. "
                    f"{N['lab14-record-matrix']} are in the matrix below and {N['lab14-record-evening']} ran that evening. "
                    f"{N['lab14-nowitness']} more starts were test rig faults that wrote no witness, so they are not counted.")
             + '</div>')
    # Owner's footage from the session, re-encoded with all camera metadata stripped (no location, make or model).
    # The clip was filmed at 13:43:38 UTC; the passing JTAG rerun ran 13:43:29 to 13:43:32 and was logged at 13:43:35.
    media = ('<div class="bench-media">'
             '<figure><video data-autoloop data-toggle muted loop playsinline preload="none" width="1280" height="720" '
             'poster="media/board/bench-jtag-esp32-poster.jpg" src="media/board/bench-jtag-esp32.mp4" '
             'aria-label="clip of the Basys 3 wired to an ESP32 dev board for JTAG"></video>'
             '<figcaption>The Basys 3 wired to an ESP32-WROOM-32 dev board for JTAG, filmed seconds after the rerun that passed (row 20).</figcaption></figure>'
             '<figure><img src="media/board/bench-overview.jpg" width="1600" height="1200" loading="lazy" '
             'alt="The bench: a Basys 3, a breadboard with the CAN bus, a Seeed XIAO, a Teensy audio shield, a small dev board and a red TI C2000 LaunchPad">'
             '<figcaption>The bench on 14 December. The red TI C2000 LaunchPad at the back later sent the chosen CAN frames in the evening receive run.</figcaption></figure>'
             '</div>')
    glance = chapter("at-a-glance", "At a glance", outcome + tiles(nine) + media
                     + f'<p class="grid-note">Each tile names the peer device. Each name opens its row of the full table below.</p>')
    protocols = chapter("protocols", "The nine protocols in the brief", nine_table(nine)
                        + '<p class="grid-note">“No” in the last column means the timing tool cannot rule out data moving an edge.</p>')
    matrix = chapter("matrix", "The matrix", stats + legend() + matrix_table(rows)
                     + f'<p class="grid-note">“Declared” is the commit that first added the row’s declaration. “First run” is the start time in that run’s '
                       f'<code>run.json</code>. A run that wrote no witness has only its log time, which is later than its start. '
                       f'The first complete run is the result of record. A later GO is shown after it, with the rerun’s cause. '
                       f'Exact-ID runs (ID) add a check to row 17 and do not replace its first run.</p>')
    diag = chapter("diagnostics", "Off-record diagnostics",
                   f'<details class="bench-more"><summary>{N["lab14-diag-runs"]} diagnostic runs, published but not results of record</summary>'
                   f'<p>These runs looked for the cause of a FAIL or brought a test up. They are not declared rows. Each witness says it is off-record in its notes. '
                   f'The {n_diag} from the matrix session are below. The other {N["lab14-diag-swap3"]} are the evening’s '
                   f'<a href="{index}">swap3 smoke runs, negative controls and filming repeat</a>.</p>'
                   + diag_table(diags) + '</details>'
                   + f'<p><a href="{blob(f"{LAB}/LOG.md")}">The session log</a> · <a href="{blob(f"{LAB}/README.md")}">Every run, with notes</a> · '
                     f'<a href="{blob(MATRIX)}">The declarations</a> · <a href="{blob("docs/lab-2026-12-14.md")}">The full lab record</a></p>')
    return doc("Real devices, 14 December",
               f"All nine protocols in the brief met a real device on the FPGA board; eight passed under the declared rule. "
               "Each test was declared and committed before it ran, and every run is published, the failures included.",
               "", [("at-a-glance", "At a glance"), ("protocols", "The nine protocols"), ("matrix", "The matrix"), ("diagnostics", "Diagnostics")],
               glance + protocols + matrix + diag)
