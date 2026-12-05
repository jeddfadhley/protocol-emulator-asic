#!/usr/bin/env python3
"""Round 2 (v5): how strong are the outside tests on the v5 features? Run
them on the hand-written RTL mutants below and count how many each round
kills. The round-1/1b scorer (sealed/mutants.py on main) uses the v4
MUTATIONS of test/mutate.py; this one uses MUTANTS2, declared here
**before any round-2 outside test exists** (commit on branch v5-astra,
2026-12-05), so the list cannot have been tuned to the tests.

    python3 sealed/mutants2.py --check [--chip DIR]       # which anchors apply, which build
    python3 sealed/mutants2.py --round round2 [-j 6] [--ids 3 7] [--chip DIR]
    python3 sealed/mutants2.py --round selftest2 --received-dir sealed/build/received

Each mutant is one textual edit of one RTL file (a fault a designer could
plausibly make), tagged with the v5 stage it belongs to. Anchors: a list of
(original, mutated) pairs; the first original that occurs **exactly once**
in the chip's file is used. Several anchors exist where a later stage
rewrote the line (stage 4 changes pe_core.v and pe_dma.v), so a mutant
applies to the merged chip whatever stages it has. A mutant whose stage is
not on the chip, or whose anchors all fail, is "not applicable" and is not
counted. **Re-anchoring rule** (finalisation, before the zip is sent): an
anchor may be re-written to match the merged RTL only if the fault described
stays the same; record every such change in sealed/results/round2-mutants.md.

For each applicable mutant: a scratch copy of the chip's src/, the edit, an
Icarus build (a mutant that does not build is excluded, not "killed"), then
every test of the round on the RTL with the sealed harness (run2.py's
run_rtl), stopping at the first failure. The unmutated chip is run first as
the control: every test must pass or skip on it. The received tests are
never edited: the round's MANIFEST.sha256 is checked before and after.
"""

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run2 as sealed_run  # noqa: E402

WALL_TIMEOUT = 3600

# (stage, file, [(original, mutated), ...], description)
MUTANTS2 = [
    # ---------------- S1: memories, single-port RAM
    ("S1", "pe_core.v",
     [("always @(posedge clk) freeze <= {iwe2, iwe1, iwe0};", "always @(posedge clk) freeze <= {iwe2, iwe1, 1'b0};"),
      ("always @(posedge clk) freeze <= {iwe1, iwe0};", "always @(posedge clk) freeze <= {iwe1, 1'b0};")],
     "an IMEM write does not stop engine 0 for a clock"),
    ("S1", "pe_core.v",
     [("wire       iwe1    = imem_we && imem_sel[1];", "wire       iwe1    = imem_we;")],
     "IMEM_SEL bit 1 ignored: every IMEM write also reaches engine 1"),
    ("S1", "pe_core.v",
     [("wire [8:0] iwa     = {imem_page, bus_addr[5:0]};", "wire [8:0] iwa     = {3'd0, bus_addr[5:0]};")],
     "IMEM_PAGE ignored: the window always writes page 0"),
    ("S1", "pe_core.v",
     [("A_RAM_ADDR: ram_addr <= bus_wdata[9:0];", "A_RAM_ADDR: ram_addr <= {1'b0, bus_wdata[8:0]};")],
     "a RAM_ADDR write drops bit 9"),
    # ---------------- S1b: pages, wide DMA, BANK
    ("S1b", "pe_engine.v",
     [("jump_addr = {jpage, data[5:0]};", "jump_addr = {pc[8:6], data[5:0]};")],
     "OUT PC ignores an armed page"),
    ("S1b", "pe_engine.v",
     [("page_n = (!annul && op == 3'd7 && instr[7:5] == 3'd7) ? {1'b1, instr[2:0]} : 4'd0;",
       "page_n = (op == 3'd7 && instr[7:5] == 3'd7) ? {1'b1, instr[2:0]} : 4'd0;")],
     "a page cancelled by skip still arms"),
    ("S1b", "pe_engine.v",
     [("        pc <= 9'd0;\n        page <= 4'd0;\n", "        pc <= 9'd0;\n")],
     "restart keeps an armed page"),
    ("S1b", "pe_engine.v",
     [("wire [8:0] pc_inc1 = (pc == wrap_top) ? wrap_bottom : pc + 9'd1;",
       "wire [8:0] pc_inc1 = (pc == wrap_top) ? wrap_bottom : {pc[8:6], pc[5:0] + 6'd1};")],
     "PC does not step into the next page (63 wraps to 0 of the same page)"),
    ("S1b", "pe_engine.v",
     [("wire [8:0] wrap_top    = {trap[11:9], prog[15:10]};", "wire [8:0] wrap_top    = {3'b000, prog[15:10]};")],
     "WRAP_TOP's page bits (TRAP[11:9]) ignored"),
    ("S1b", "pe_engine.v",
     [("      fa = {a[8:6], a[5:0] + o};", "      fa = a + {3'd0, o};")],
     "ORIGIN offset carries into the page instead of wrapping inside it"),
    ("S1b", "pe_engine.v",
     [("wire [8:0] trap_addr   = trap[8:0];", "wire [8:0] trap_addr   = {3'd0, trap[5:0]};")],
     "trap address limited to page 0"),
    ("S1b", "pe_dma.v",
     [("(c[20:10] > 11'd254) ? 8'd254 : c[17:10]", "c[17:10]")],
     "legacy DMAn read shows COUNT's low 8 bits instead of saturating at 254"),
    ("S1b", "pe_dma.v",
     [("      else hostw = {c[22:21], w[10:0], c[9:0]};", "      else hostw = {1'b0, c[21], w[10:0], c[9:0]};")],
     "a DMAn_COUNT write moves a legacy channel to the wide window"),
    ("S1b", "pe_dma.v",
     [("if (hw) ch <= hostw(go[g] ? advance(ch) : ch, leg_we[g], addr_we[g], wdata);",
       "if (hw) ch <= hostw(ch, leg_we[g], addr_we[g], wdata);"),
      ("if (reg_we0 || addr_we0 || count_we0) ch0 <= hostw(go0 ? advance(ch0) : ch0, reg_we0, addr_we0, wdata);",
       "if (reg_we0 || addr_we0 || count_we0) ch0 <= hostw(ch0, reg_we0, addr_we0, wdata);")],
     "a DMAn_ADDR/COUNT write in the clock of a transfer loses the other field's advance"),
    ("S1b", "pe_core.v",
     [("wire        hfifo        = bank == 2'b00;", "wire        hfifo        = !bank[0];")],
     "with BANK.EXT the FIFO ports 0x4F/0x5F still push and pop"),
    # ---------------- S2: CRC-32, sticky-bit race
    ("S2", "pe_engine.v",
     [("crc_step32[31:16] = {c[14:0], w32 & h[15]} ^ (fb ? poly : 16'h0000);",
       "crc_step32[31:16] = {c[14:0], w32 & h[14]} ^ (fb ? poly : 16'h0000);")],
     "32-bit CRC: the bit carried from H into V is H[14], not H[15]"),
    ("S2", "pe_engine.v",
     [("crc_step32[15:0]  = w32 ? ({h[14:0], 1'b0} ^ (fb ? polyx : 16'h0000)) : h;",
       "crc_step32[15:0]  = ({h[14:0], 1'b0} ^ (fb ? polyx : 16'h0000));")],
     "H shifts in 16-bit mode too (CRC32 = 0)"),
    ("S2", "pe_engine.v",
     [("wire [15:0] crc_view   = crc_fcs ? bitrev16(~crc) : crc;", "wire [15:0] crc_view   = crc_fcs ? bitrev16(crc) : crc;")],
     "CRC_FCS view not complemented"),
    ("S2", "pe_engine.v",
     [("                      crc_x_n = crc;\n", "")],
     "mov crc, crc swap copies H into V but loses V"),
    ("S2", "pe_engine.v",
     [("rx_ovf    <= (rx_ovf & ~(host_w && off == R_STATUS && wdata[13])) | ev_rx_ovf;",
       "rx_ovf    <= (rx_ovf | ev_rx_ovf) & ~(host_w && off == R_STATUS && wdata[13]);")],
     "RX_OVERFLOW: a same-clock clear still wins (the v4 race, not fixed)"),
    ("S2", "pe_engine.v",
     [("if (sel && ext && we && off == R_CRC) crc_x <= wdata;", "if (sel && we && off == R_CRC) crc_x <= wdata;")],
     "a host write to CRC (offset 8, BANK.EXT = 0) also overwrites CRC_X"),
    # ---------------- S3: MAC
    ("S3", "pe_core.v",
     [("wire [1:0]  own = {mac_en && mac_owner == 2'd1, mac_en && mac_owner == 2'd0};",
       "wire [1:0]  own = {mac_en, mac_en && mac_owner == 2'd0};")],
     "engine 1 uses the MAC whatever OWNER says"),
    ("S3", "pe_engine.v",
     [("              done = cop_ready;", "              done = 1'b1;")],
     "mput/mget do not wait while the MAC is busy"),
    ("S3", "pe_mac.v",
     [("      t = $signed(a) >>> s;", "      t = a >> s;")],
     "RES shifts in zeros (logical, not arithmetic, shift)"),
    ("S3", "pe_mac.v",
     [("      else if (t[39]) res = 16'd0;", "      else if (t[39]) res = 16'd255;")],
     "CLAMP8 turns a negative result into 255"),
    ("S3", "pe_mac.v",
     [("T_INC: tmp <= (ram_rdata == 16'hFFFF) ? ram_rdata : ram_rdata + 16'd1;", "T_INC: tmp <= ram_rdata + 16'd1;")],
     "INC wraps 0xFFFF to 0 instead of saturating"),
    ("S3", "pe_mac.v",
     [("C_MULA: opa <= ext16(cmd_data, cUA);", "C_MULA: opa <= ext16(cmd_data, 1'b0);")],
     "MULA ignores CFG.UA (always sign-extends)"),
    ("S3", "pe_mac.v",
     [("if (!cA8 || ab || cnt == 10'd1) pa <= pa + 10'd1;", "if (!cA8 || ab) pa <= pa + 10'd1;")],
     "RUN with A8 and odd n does not skip the half-used word"),
    ("S3", "pe_mac.v",
     [("        en    <= ctrl_wdata[2];\n        ph    <= P_IDLE;\n", "        en    <= ctrl_wdata[2];\n")],
     "a MAC_CTRL write does not abandon the running command"),
    # ---------------- S4: third engine
    ("S4", "pe_core.v",
     [("ov_a = merge(ov01, om2, ov2)", "ov_a = merge(ov2, om01, ov01)")],
     "engine 1 wins over engine 2 on a pin both write"),
    ("S4", "pe_core.v",
     [("restart <= {(ctrl_w && bus_wdata[10]) || (ctrl2_w && bus_wdata[4]),", "restart <= {(ctrl2_w && bus_wdata[4]),")],
     "CTRL[10] RESTART2 ignored"),
    ("S4", "pe_core.v",
     [("flush   <= {ctrl2_w && bus_wdata[8],", "flush   <= {1'b0,")],
     "CTRL2 FLUSH2 ignored"),
    ("S4", "pe_dma.v",
     [("assign go[g] = ok[g] && ok[g-1:0] == {g{1'b0}};", "assign go[g] = ok[g] && !ok[0];")],
     "DMA channel 2 can move in the same clock as channel 1"),
    ("S4", "pe_core.v",
     [("wire        dreg  = bus_we && !bank[0];", "wire        dreg  = bus_we;")],
     "with BANK.ENG, DMA0_ADDR/COUNT writes also reach channel 0"),
    # ---------------- S5: line decoders
    ("S5", "pe_line.v",
     [("default: begin accept = edg && (!sync_fall || fall);  resync = 16'h0000; end",
       "default: begin accept = edg;  resync = 16'h0000; end")],
     "SYNC_FALL ignored: NRZ/NRZI re-sync on rising edges too"),
    ("S5", "pe_line.v",
     [("C_MAN:   begin accept = edg && (in_win || unlocked);  resync = 16'h8000; end",
       "C_MAN:   begin accept = edg && (!in_win || unlocked);  resync = 16'h8000; end")],
     "Manchester accepts boundary edges instead of mid-bit edges"),
    ("S5", "pe_line.v",
     [("wire raw      = (code == C_NRZI || code == C_BIPH) ? (lvl == prev_lvl) : lvl;",
       "wire raw      = (code == C_NRZI || code == C_BIPH) ? (lvl != prev_lvl) : lvl;")],
     "NRZI/biphase-mark decode inverted (a transition is a 1)"),
    ("S5", "pe_line.v",
     [("wire       pend_n   = stuffing && len_n == stuff_n && (!ones || raw) && !(hold && raw);",
       "wire       pend_n   = stuffing && len_n == stuff_n && !(hold && raw);")],
     "destuffing with ONES also counts runs of 0s"),
    ("S5", "pe_line.v",
     [("wire lvl  = pin_in[rx_pin] ^ inv;", "wire lvl  = pin_in[rx_pin];")],
     "LINECFG.INV ignored"),
    ("S5", "pe_line.v",
     [("wire        sample = (base < thr[15:0]) ? (nxt >= thr) : (nxt >= thr + 17'h10000);",
       "wire        sample = (base < thr[15:0]) ? (nxt > thr) : (nxt > thr + 17'h10000);")],
     "sample taken one clock late when the phase lands exactly on SAMPLE"),
]

STAGES = ("S1", "S1b", "S2", "S3", "S4", "S5")


def chip_stages(chip):
    """The stages the chip's RTL has (from the files and FEATURES localparam)."""
    src = os.path.join(chip, "src")
    core = open(os.path.join(src, "pe_core.v")).read()
    have = {"S1", "S1b"}
    if "crc_step32" in open(os.path.join(src, "pe_engine.v")).read():
        have.add("S2")
    if os.path.exists(os.path.join(src, "pe_mac.v")):
        have.add("S3")
    if "A_CTRL2" in core:
        have.add("S4")
    if os.path.exists(os.path.join(src, "pe_line.v")):
        have.add("S5")
    return have


def anchor(chip, m):
    """(orig, new) of the first anchor that occurs exactly once, or None."""
    stage, fname, pairs, _ = m
    path = os.path.join(chip, "src", fname)
    if not os.path.exists(path):
        return None
    text = open(path).read()
    for orig, new in pairs:
        if text.count(orig) == 1:
            return orig, new
    return None


def build(src_dir, out):
    """Icarus build of a src/ copy (run2's source list); 'ok' or the error."""
    files = [os.path.join(src_dir, s) for s in sealed_run.RTL_SOURCES
             if os.path.exists(os.path.join(src_dir, s))]
    r = subprocess.run(["iverilog", "-g2012", "-DNO_DUMP", "-I", src_dir, "-o", os.path.join(out, "chk.vvp"),
                        "-s", "tb", *files, os.path.join(sealed_run.CHIP, "test", "tb.v")],
                       capture_output=True, text=True)
    return "ok" if r.returncode == 0 else (r.stderr.strip().splitlines() or ["error"])[-1]


def worker(src_dir, out_dir, tests_json, chip):
    sealed_run.CHIP = chip
    tests = json.load(open(tests_json))
    os.makedirs(out_dir, exist_ok=True)
    res = sealed_run.run_rtl(tests, out_dir, src_dir=src_dir, build=os.path.join(out_dir, "build"),
                             extra_env={"SEALED_STOP_ON_FAIL": "1"}, quiet=True)
    json.dump(res, open(os.path.join(out_dir, "result.json"), "w"))


def check(i, m, tests, tests_json, chip, keep):
    t0 = time.time()
    row = {"id": i}
    work = tempfile.mkdtemp(prefix=f"mut2_{i}_")
    try:
        shutil.copytree(os.path.join(chip, "src"), os.path.join(work, "src"))
        if m is None:
            row.update(stage="-", file="-", desc="control: unmutated chip")
        else:
            stage, fname, _, desc = m
            row.update(stage=stage, file=fname, desc=desc)
            a = anchor(chip, m)
            if a is None:
                row["verdict"] = "not-applicable"
                return row
            p = os.path.join(work, "src", fname)
            text = open(p).read()
            open(p, "w").write(text.replace(a[0], a[1], 1))
        b = build(os.path.join(work, "src"), work)
        if b != "ok":
            row.update(verdict="build-error", build=b)
            return row
        out = os.path.join(work, "run")
        with open(os.path.join(work, "worker.log"), "w") as lg:
            try:
                subprocess.run([sys.executable, os.path.abspath(__file__), "--worker",
                                os.path.join(work, "src"), out, tests_json, chip],
                               stdout=lg, stderr=subprocess.STDOUT, timeout=WALL_TIMEOUT, check=False)
                timed_out = False
            except subprocess.TimeoutExpired:
                timed_out = True
        results = {}
        rp = os.path.join(out, "result.json")
        if os.path.exists(rp):
            results = json.load(open(rp))
        killer = next((t for t in tests if results.get(t, {}).get("status") in ("fail", "error")), None)
        row["tests_run"] = sum(1 for t in tests if results.get(t, {}).get("status") not in (None, "notrun"))
        if killer:
            r = results[killer]
            row.update(verdict="killed", by=os.path.basename(killer), status=r["status"],
                       message=r.get("message", "")[:300])
            if "no result" in r.get("message", ""):
                row["verdict"] = "crash"
        elif timed_out:
            row["verdict"] = "hang"
        else:
            row["verdict"] = "survived"
        return row
    finally:
        row["seconds"] = round(time.time() - t0)
        if keep:
            row["work"] = work
        else:
            shutil.rmtree(work, ignore_errors=True)


def write_report(rnd, rows, control, manifest, path_md, chip):
    valid = [r for r in rows if r["verdict"] in ("killed", "survived", "hang", "crash")]
    killed = [r for r in valid if r["verdict"] in ("killed", "hang")]
    pct = 100.0 * len(killed) / len(valid) if valid else 0.0
    L = [f"# Sealed tests ({rnd}) against the v5 hand-written mutants (MUTANTS2)", "",
         f"- Run: {datetime.datetime.now().isoformat(timespec='seconds')}, chip `{os.path.basename(chip)}` "
         f"revision `{sealed_run.chip_revision()}`, stages {sorted(chip_stages(chip))}",
         f"- Tests: {control.get('n_tests', '?')} of {rnd}, unmodified (manifest "
         f"`{os.path.relpath(manifest, sealed_run.REPO)}` verified before and after)",
         "- Mutants: MUTANTS2 in `sealed/mutants2.py`, declared before any round-2 outside test existed",
         f"- Control (unmutated chip): {control['verdict']} ({control.get('tests_run')} tests run)", "",
         f"## Mutation score: {len(killed)} / {len(valid)} applicable mutants killed ({pct:.0f}%)", "",
         "| Stage | Valid | Killed | Score |", "|---|---|---|---|"]
    for s in STAGES:
        v = [r for r in valid if r["stage"] == s]
        if v:
            k = [r for r in v if r in killed]
            L.append(f"| {s} | {len(v)} | {len(k)} | {100 * len(k) // len(v)}% |")
    L += ["", "| # | Stage | File | Mutant | Verdict | Killed by | Message |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['id']} | {r.get('stage', '')} | {r['file']} | {sealed_run._cell(r['desc'])} | {r['verdict']} "
                 f"{sealed_run._cell(r.get('build', ''))} | {('`' + r['by'] + '`') if r.get('by') else ''} | "
                 f"{sealed_run._cell(r.get('message', ''))[:140]} |")
    with open(path_md, "w") as f:
        f.write("\n".join(L) + "\n")
    return len(killed), len(valid)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        worker(*sys.argv[2:6])
        return 0
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--round", help="round name (its received/<round>/ is scored)")
    ap.add_argument("--check", action="store_true", help="only list anchors and build each mutant")
    ap.add_argument("--chip", help="checkout whose src/ is mutated (default: this one); read only")
    ap.add_argument("--received-dir", help="default sealed/received")
    ap.add_argument("--ids", nargs="*", type=int)
    ap.add_argument("-j", "--jobs", type=int, default=6)
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    chip = os.path.abspath(a.chip) if a.chip else sealed_run.REPO
    sealed_run.CHIP = chip
    have = chip_stages(chip)
    ids = a.ids if a.ids else list(range(len(MUTANTS2)))

    if a.check:
        n_ok = 0
        for i in ids:
            m = MUTANTS2[i]
            an = anchor(chip, m) if m[0] in have else None
            if an is None:
                print(f"[{i:2}] {m[0]:4} n/a          {m[3]}")
                continue
            work = tempfile.mkdtemp(prefix="mut2chk_")
            shutil.copytree(os.path.join(chip, "src"), os.path.join(work, "src"))
            p = os.path.join(work, "src", m[1])
            text = open(p).read()
            open(p, "w").write(text.replace(an[0], an[1], 1))
            b = build(os.path.join(work, "src"), work)
            shutil.rmtree(work, ignore_errors=True)
            n_ok += b == "ok"
            print(f"[{i:2}] {m[0]:4} {'builds' if b == 'ok' else 'BUILD: ' + b:12} {m[3]}")
        print(f"{n_ok} applicable and building on {chip} (stages {sorted(have)})")
        return 0

    if not a.round:
        ap.error("--round is required unless --check")
    rroot = os.path.abspath(a.received_dir) if a.received_dir else os.path.join(HERE, "received")
    files_dir = os.path.join(rroot, a.round, "files")
    manifest = os.path.join(rroot, a.round, "MANIFEST.sha256")
    sealed_run.verify(files_dir, manifest)
    tests = sealed_run.find_tests(files_dir)
    stage_dir = tempfile.mkdtemp(prefix="mut2_tests_")
    tests_json = os.path.join(stage_dir, "tests.json")
    json.dump(tests, open(tests_json, "w"))

    control = check(-1, None, tests, tests_json, chip, a.keep)
    control["n_tests"] = len(tests)
    print(f"control: {control['verdict']} ({control.get('tests_run')} run)", flush=True)
    if control["verdict"] != "survived":
        sys.exit(f"the unmutated chip does not pass every test: {control}")
    rows = []
    with ThreadPoolExecutor(a.jobs) as ex:
        futs = [ex.submit(check, i, MUTANTS2[i] if MUTANTS2[i][0] in have else None, tests, tests_json,
                          chip, a.keep) if MUTANTS2[i][0] in have else None for i in ids]
        for i, f in zip(ids, futs):
            if f is None:
                m = MUTANTS2[i]
                r = {"id": i, "stage": m[0], "file": m[1], "desc": m[3], "verdict": "not-applicable"}
            else:
                r = f.result()
            rows.append(r)
            print(f"[{r['id']:2}] {r['verdict']:14} {r.get('by', ''):50} {r['desc']}", flush=True)
    shutil.rmtree(stage_dir, ignore_errors=True)
    sealed_run.verify(files_dir, manifest)
    name = a.round + ("" if chip == sealed_run.REPO else "-on-" + os.path.basename(chip))
    out_json = os.path.join(HERE, "results", f"{name}-mutants2.json")
    out_md = os.path.join(HERE, "results", f"{name}-mutants2.md")
    json.dump({"round": a.round, "chip": chip, "control": control, "rows": rows}, open(out_json, "w"), indent=1)
    k, v = write_report(a.round, rows, control, manifest, out_md, chip)
    print(f"mutation score: {k}/{v}; {out_md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
