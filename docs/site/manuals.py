"""Build the on-site programming references from the repository manuals."""
import re
from html import escape

from components import DOCS, REPO, REV, source


def excerpt(text, heading):
    """Body of a Markdown section, including any nested subsections."""
    depth = len(heading) - len(heading.lstrip("#"))
    body = text.split("\n" + heading + "\n", 1)[1]
    return re.split(r"^#{1," + str(depth) + r"} ", body, maxsplit=1, flags=re.M)[0].strip()


def manuals(render):
    isa = (DOCS / "isa.md").read_text()
    programming = (DOCS / "programming.md").read_text()
    crc = excerpt(isa, "### 2.3 CRC unit").split("**v5: 32-bit CRC.**")[0]
    encoding = excerpt(isa, "## 3. Instruction encoding").split("Opcodes 000")[0]
    topics = [
        ("overview", "Overview", "Three engines drive seven output pins and eight bidirectional pins. Each engine has a "
         "512-word instruction memory. The host loads programs and data over SPI. [Architecture](isa.md#overview)"),
        ("2-engines", "Engine timing", "With `CLKDIV = N`, an engine tick takes N + 1 clocks. An instruction takes "
         "one tick plus its encoded delay and any stalls. A blocking pull can wait for host data. "
         "[Engine timing](isa.md#21-ticks-and-timing)"),
        ("3-instruction-encoding", "Instruction encoding", encoding),
        ("23-crc-unit", "CRC configuration", crc),
        ("4-host-interface", "Host interface", "SPI uses mode 0. A host access to instruction memory can freeze "
         "the selected engine. [Register map](isa.md#register-map) · [Instruction memory](isa.md#overview)"),
    ]
    tutorial = [(anchor, name, excerpt(programming, "## " + name)) for anchor, name in [
        ("assembler", "Assembler"), ("worked-example-uart-transmitter", "Worked example: UART transmitter"),
        ("host-side", "Host side")]]
    docs = {}
    # One Manual page (site review, 15 Dec): the instruction set, the assembly guide and the pinout, each section keeping the
    # anchors its old page had (isa.html, programming.html and info.html redirect here with their hash).
    body = ('<header class="extra-title"><h1>Manual</h1><p class="intro">The instruction set, how to write and load a program, '
            'and the pins. Each section links the complete manual on GitHub.</p></header>')
    for section, title, name, items in [("instruction-set", "Instruction set and registers", "isa", topics),
                                        ("programming", "Assembly programming", "programming", tutorial)]:
        body += f'<article class="manual" id="{section}"><h2>{title}</h2>'
        for anchor, label, content in items:
            body += (f'<details id="{anchor}"><summary>{escape(label)}</summary>'
                     f'<div class="manual-content">{render(content)}</div></details>')
        body += '<p>' + source(f"docs/{name}.md", "Complete manual on GitHub") + '</p></article>'
    inventory = (DOCS / "new-protocols.md").read_text()
    lines = inventory.split("| **Protocols** |", 1)[1].split("\n")[1:]
    rows = []
    for line in lines:
        if not line.startswith("|"):
            break
        if line.startswith("| **"):  # a section row inside the table (e.g. "Beyond protocols")
            rows.append(f"|{line.split('|')[1]}| | |")
            continue
        _, firmware, size, role, _, _ = line.split("|")
        role = role.split(" (2 until the read fix")[0]
        rows.append(f"|{firmware}|{size}|{role}|")
    table = "| Firmware | Words | Protocol |\n|---|---|---|\n" + "\n".join(rows)
    # The superoptimiser's shorter variants: their own table in new-protocols.md, kept whole.
    short = inventory.split("Shorter versions found with the superoptimiser", 1)[1].split("\n## ", 1)[0]
    table += "\n\nShorter versions found with the superoptimiser" + short
    docs["new-protocols"] = ('<header class="extra-title"><h1>Programs</h1><p class="intro">Every program the chip ships, '
                             'with its size in instruction words.</p></header>'
                             '<article class="manual" id="every-program-with-its-size"><p>'
                             + source("docs/new-protocols.md#every-program-with-its-size", "Inventory and program sizes")
                             + '</p>' + render(table) + '</article>')
    pin_table = excerpt((DOCS / "info.md").read_text(), "### Pins").replace(" (v4)", "")
    specs = {
        "ethernet": ("Ethernet firmware", excerpt((DOCS / "ethernet.md").read_text(),
                     "## What the chip does, and what the host does")),
        "fpga": ("FPGA setup", "The Basys 3 bitstream builds in CI ([run 48274166148](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48274166148)). <span class=\"num\" data-num=\"fpga\">The design runs on the board: bring-up and self-test pass, and the timing was measured with a 5 ns probe ([board results](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html#on-the-board)).</span> "
                 
                 "[Rerun scope](../stranger/README.md#rule-8-reruns-on-the-rtl)\n\n"
                 "[Download a bitstream](fpga.md#4-get-the-fpga-design-file-the-bitstream) · "
                 "[Load the board](fpga.md#5-load-the-design-onto-the-board) · "
                 "[Connect the host](fpga.md#6-talk-to-pemu)\n\n"
                 "[Printable bench checklist (PDF)](media/print/lab-checklist.pdf) · "
                 "[Bench plan](bench-plan.md) · [Wiring and scope settings](lab-wiring.md)"),
    }
    for name, (title, contents) in specs.items():
        docs[name] = (f'<header class="extra-title"><h1>{title}</h1></header><article class="manual">'
                      + render(contents, {"media/print/lab-checklist.pdf": "media/print/lab-checklist.pdf"})
                      + '<p>' + source(f"docs/{name}.md", "Complete technical record on GitHub")
                      + '</p></article>')
    body += ('<article class="manual" id="pinout"><h2>Pinout</h2>' + render(pin_table)
             + '<p>' + source("docs/info.md", "Complete datasheet on GitHub") + '</p></article>')
    docs["manual"] = body
    docs["ai-usage"] = ai_usage(render)
    return {name: re.sub(r"<table>.*?</table>", card_table, body, flags=re.S) for name, body in docs.items()}


def card_table(m):
    """A manual table of three or more columns shows each row as a labelled card on phones (report.css, "manual-cards"):
    in 354 px its columns broke program names and header words mid-word (phone check, 15 Dec). Cells keep their
    attributes, so the wide layout is unchanged. Left as tables: two-column tables, which fit, and a table whose headers
    are numbers (the side-set matrix), which reads as a grid and scrolls sideways in its wrapper if it must."""
    table = m[0]
    heads = [escape(re.sub(r"<[^>]+>", "", h).strip(), quote=True) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    rows = re.findall(r"<tr>\s*<td\b.*?</tr>", table, re.S)
    if len(heads) < 3 or any(h.isdigit() for h in heads) or any(len(re.findall(r"<td\b", r)) != len(heads) for r in rows):
        return table
    def label(row):
        names = iter(heads)
        return re.sub(r"<td\b", lambda _: f'<td data-label="{next(names)}"', row[0])
    return re.sub(r"<tr>\s*<td\b.*?</tr>", label, table, flags=re.S).replace("<table>", '<table class="stack manual-cards">', 1)


def ai_usage(render):
    """Plain AI disclosure: who did what and what checked the AI's work. The full account is on GitHub."""
    glance = excerpt((DOCS / "ai-usage.md").read_text(), "## At a glance")
    glance = "\n".join(line for line in glance.splitlines() if not line.startswith("!["))
    # The paragraph after the bullets restated them (site review, 15 Dec): keep its first sentence only.
    glance = re.sub(r"(The competition allows AI tools if the write-up says how they were used\.)\s+This page is that account\..*?test, a proof or a CI run has not checked\.",
                    r"\1", glance, flags=re.S)
    assert "This page is that account" not in glance
    # The excerpt's in-page links point at sections of the full document, which this page does not carry.
    glance = re.sub(r"\]\((#[a-z0-9-]+)\)", lambda m: f"]({REPO}/blob/{REV}/docs/ai-usage.md{m[1]})", glance)
    checked = """The AI's claims are not accepted on its word. They rest on checks that anyone can rerun from the repository:

- a Python reference model, compared with the RTL on every clock;
- formal proofs, each with negative checks that must fail;
- mutation testing: planted bugs that the tests must catch;
- sigrok's protocol decoders, written by other people, judging the pin traces;
- tests written by an outside AI from the specification alone, without the code;
- separate reviewer agents that attack the claims before they are published.

Mistakes the AI made, and the check that caught each one, are listed in the full account."""
    return ('<header class="extra-title"><h1>How AI was used</h1></header><article class="manual">'
            '<h2>At a glance</h2>' + render(glance) + '<h2>How its work was checked</h2>' + render(checked)
            + '<p>' + source("docs/ai-usage.md", "Full account on GitHub") + ' · '
            + source("docs/ai-usage.md#where-the-ai-was-wrong-and-what-caught-it", "Where the AI was wrong") + '</p></article>')
