#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Mutation testing with hand-written bugs: does the verification catch them?

Each mutation edits one line of RTL in a scratch copy of the repo (src/ is
never touched). These 59 bugs were written by the same people (and AI) who
wrote the tests, so they show the tests catch the bugs we thought of; the
automated campaign in test/mutate_auto.py samples bugs nobody chose.

    python3 test/mutate.py              # CI: every mutation must be caught
    python3 test/mutate.py 3 7          # selected ones
    python3 test/mutate.py --matrix     # which check catches each one (slow:
                                        # every check on every mutation)
    python3 test/mutate.py --matrix --shard 3/20 --json s3.json
                                        # every 20th mutation from #3 (CI shards;
                                        # .github/workflows/mutation.yaml)
    python3 test/mutate.py --merge s*.json --out all.json
                                        # the shards' rows as one run's table

CI mode runs the lockstep co-simulation (and, for SPI mutations, the
SPI-level tests). A mutation that does not build is reported as a BUILD
ERROR and fails the run: it is not counted as caught.

--matrix runs every check on every mutation, independently:
    cosim     lockstep co-simulation (test_cosim.py), 12 seeds x 1500 clocks
    protocol  all chip tests through the SPI pins (test.py)
    formal    the BMC + k-induction proofs of formal/run.sh (depth 16, as CI),
              for mutations in files those proofs read
"""

import argparse
import json
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor

import mutkit

# (file, original text, mutated text, description)
MUTATIONS = [
    ("pe_engine.v", "3'd5: cond = (x != y);", "3'd5: cond = (x == y);", "JMP x!=y inverted"),
    ("pe_engine.v", "if (instr[7:5] == 3'd2) x_n = x - 16'd1;", "", "JMP x-- forgets to decrement"),
    ("pe_engine.v", "3'd7: cond = (osr_cnt < pull_thresh);".replace("3'd7", "default"),
     "default: cond = (osr_cnt <= pull_thresh);", "!OSRE off by one"),
    ("pe_engine.v", "if (autopush && cnt_sum >= {1'b0, push_thresh}) begin",
     "if (autopush && cnt_sum > {1'b0, push_thresh}) begin", "autopush threshold off by one"),
    ("pe_engine.v", "if (!done && p != instr[7]) armed_n = 1'b1;", "", "edge wait never arms"),
    ("pe_engine.v", "          pc_n = trap;", "          pc_n = pc;", "trap does not jump"),
    ("pe_engine.v", "trapped = !done && instr[4] && (to_cnt == timeout);",
     "trapped = !done && (to_cnt == timeout);", "every wait can trap"),
    ("pe_engine.v", "crc_step = {c[14:0], 1'b0} ^ ((c[15] ^ b) ? poly : 16'h0000);",
     "crc_step = {c[14:0], 1'b0} ^ ((c[14] ^ b) ? poly : 16'h0000);", "CRC feedback tap wrong"),
    ("pe_engine.v", "          delay_n = dly;", "          delay_n = dly - (dly != 0);", "delay one tick short"),
    ("pe_engine.v", "div_hit <= divcnt_d >= clkdiv_d;",
     "div_hit <= divcnt_d > clkdiv_d;", "clock divider off by one"),
    ("pe_engine.v", "wire [5:0] pc_inc1 = (pc == wrap_top) ? wrap_bottom : pc + 6'd1;",
     "wire [5:0] pc_inc1 = (pc == wrap_top) ? wrap_bottom + 6'd1 : pc + 6'd1;", "wrap lands one late"),
    ("pe_engine.v", "                  osr_n = x;\n", "                  osr_n = y;\n", "non-blocking PULL copies Y"),
    ("pe_engine.v", "          oe_val   = (i_oe_val & ~smask) | sval;", "          oe_val   = i_oe_val | sval;",
     "side-set pindirs do not override"),
    ("pe_engine.v", "if (done && instr[7]) flag_clr[instr[2:0]] = 1'b1;", "", "WAIT flag does not auto-clear"),
    ("pe_engine.v", "3'd5: source = time_cnt;", "3'd5: source = time_n;", "TIME read after increment"),
    ("pe_engine.v", "      if (host_load) pop_armed <= (rx_count != 3'd0);", "      if (host_load) pop_armed <= 1'b1;",
     "FIFO read pops a word it never showed"),
    ("pe_engine.v", "              if (instr[6] && isr_cnt < push_thresh) begin",
     "              if (instr[6] && isr_cnt <= push_thresh) begin", "PUSH iffull off by one"),
    ("pe_engine.v", "                  isr_cnt_n = n_ins;", "                  isr_cnt_n = 5'd0;", "OUT ISR count wrong"),
    ("pe_core.v", "  wire [15:0] out_e1 = (out_e0 & ~om1) | (ov1 & om1);",
     "  wire [15:0] out_e1 = (out_e0 & ~om1) | (ov1 & om1) | (pin_out & om0);", "engine priority broken"),
    ("pe_core.v", "  wire [7:0]  lb_low = (pin_out[7:0] & pin_oe[7:0]) | ~pin_oe[7:0];",
     "  wire [7:0]  lb_low = pin_out[7:0];", "loopback ignores pull-ups"),
    ("pe_core.v", "      sync2   <= sync1;", "      sync2   <= pins_ext;", "one synchronizer stage missing"),
    ("pe_core.v", "            pin_out  <= out_e1 & ~bus_wdata;", "            pin_out  <= pin_out & ~bus_wdata;",
     "PIN_CLR drops engine writes"),
    ("pe_fifo.v", "      count <= count + {2'b00, push} - {2'b00, pop};", "      count <= count + {2'b00, push};",
     "FIFO count ignores pops"),
    ("pe_spi.v", "      if (bus_we && !is_port) bus_addr <= bus_addr + 7'd1;",
     "      if (bus_we) bus_addr <= bus_addr + 7'd1;", "SPI bursts walk off the FIFO port"),
    ("pe_spi.v", "  assign bus_rc = !cs_n && data_phase && rw && sck_rise && bitcnt == 4'd15;",
     "  assign bus_rc = !cs_n && data_phase && rw && sck_fall && bitcnt == 4'd0;", "SPI pops on the trailing edge"),
    # v2: any-edge waits, differential pairs, packet RAM and DMA
    ("pe_engine.v", "done = armed && (p != edge_lvl);", "done = armed && (p != instr[7]);",
     "any-edge wait compares with the polarity bit"),
    ("pe_engine.v", "edge_lvl_n = p;", "edge_lvl_n = ~p;", "any-edge wait records the wrong level"),
    ("pe_engine.v", "(((out_val & mb) != 16'h0000) ? 16'h0000 : mm);", "(((out_val & mb) != 16'h0000) ? mm : 16'h0000);",
     "differential pin not inverted"),
    ("pe_engine.v", "            oe_mask = oe_mask | mm;\n", "", "differential pin direction not mirrored"),
    ("pe_dma.v", "  wire go1 = ok1 && !ok0;", "  wire go1 = ok1;", "both DMA channels move in one clock"),
    ("pe_dma.v", "(tx_level0 != 3'd4 && !host_push0 && !host_ram_re)", "(tx_level0 != 3'd3 && !host_push0 && !host_ram_re)",
     "TX DMA stops one word early"),
    ("pe_dma.v", "(tx_level0 != 3'd4 && !host_push0 && !host_ram_re)", "(tx_level0 != 3'd4 && !host_push0)",
     "TX DMA takes the read port during a host RAM read"),
    ("pe_dma.v", "(rx_level0 != 3'd0 && !host_commit0 && !host_ram_we)", "(rx_level0 != 3'd0 && !host_commit0)",
     "RX DMA ignores host RAM writes"),
    ("pe_dma.v", "8'd255 : d[14:7] - 8'd1, d[6:0] + 7'd1};", "8'd255 : d[14:7] - 8'd1, d[6:0]};",
     "DMA address does not advance"),
    ("pe_dma.v", "(d[14:7] == 8'd255) ? 8'd255 : d[14:7] - 8'd1", "d[14:7] - 8'd1", "ring-buffer DMA runs out"),
    ("pe_core.v", "      if (bus_rc && bus_addr == A_RAM_DATA) ram_addr <= ram_addr + 7'd1;\n", "",
     "RAM read does not advance"),
    ("pe_core.v", "A_FLAG_SET: flags <= fl_e1 | bus_wdata[7:0];", "A_FLAG_SET: flags <= bus_wdata[7:0];",
     "FLAG_SET overwrites the flags"),
    ("pe_core.v", "host_ram_we ? bus_wdata : dma_sel1 ? rxw1 : rxw0;", "host_ram_we ? bus_wdata : rxw0;",
     "RX DMA stores the wrong engine's word"),
    ("pe_core.v", "wire       open_w = sel_p[w] && sel_n[w];", "wire       open_w = sel_n[w];",
     "latch memory opens half a clock early, before the data arrives"),
    ("pe_core.v", "assign pram_rdata = (pq_we && pq_wa == pram_ra) ? pq_wd : pram_lat;",
     "assign pram_rdata = pram_lat;", "packet RAM read misses a write still waiting to be stored"),
    ("pe_spi.v", " || bus_addr == 7'h69;", ";", "SPI bursts walk off RAM_DATA"),
    # timing work: half-clock pins, registered CTRL pulses, precomputed tick
    ("pe_core.v", "assign pin_pad = (pin_late & pin_neg) | (~pin_late & pin_out);",
     "assign pin_pad = pin_out;", "late pin writes are not late"),
    ("pe_core.v", "pin_out  <= out_e1 | bus_wdata;\n            pin_late <= lt_e1 & ~bus_wdata;",
     "pin_out  <= out_e1 | bus_wdata;\n            pin_late <= lt_e1;", "PIN_SET keeps the late flag"),
    ("pe_engine.v", "late_val = (late_val & ~mm) | (((late_val & mb) != 16'h0000) ? mm : 16'h0000);", "",
     "differential mirror drops the late flag"),
    # (a "precomputed divider compare off by one" was listed here until
    # December 2026; it had become the same edit as "clock divider off by one")
    ("pe_core.v", "step    <= ctrl_w ? bus_wdata[7:6] : 2'b00;", "step    <= ctrl_w ? bus_wdata[5:4] : 2'b00;",
     "STEP pulse wired to the RESTART bits"),
    ("pe_engine.v", "wire [5:0] pc_d     = restart ? 6'd0 : pc_n;",
     "wire [5:0] pc_d     = pc_n;", "fetch address misses RESTART"),
    ("pe_engine.v", "wire [5:0] origin_d = (sel && we && off == R_PROG) ? {wdata[3:0], 2'b00} : origin;",
     "wire [5:0] origin_d = origin;", "fetch address misses a PROG write"),
    # v4: skip, wake, add, reset strap
    ("pe_engine.v", "4'd0: cc_raw = (x < y);", "4'd0: cc_raw = (x <= y);", "condition x<y is x<=y"),
    ("pe_engine.v", "wire cc_true = cc_raw ^ cc[4];", "wire cc_true = cc_raw;", "negated conditions not negated"),
    ("pe_engine.v", "4'd4: cc_raw = !tx_empty;", "4'd4: cc_raw = tx_empty;", "txdata condition inverted"),
    ("pe_engine.v", "default: cc_raw = flags[cc[2:0]];", "default: cc_raw = flags[cc[3:1]];",
     "flag condition tests the wrong flag"),
    ("pe_engine.v", "          annul_n = skip;", "          annul_n = 1'b0;", "skip never skips"),
    ("pe_engine.v", "        if (!annul) case (op)", "        case (op)", "a skipped instruction still runs"),
    ("pe_engine.v", "          wake_n = (!annul && op == 3'd7", "          wake_n = (op == 3'd7",
     "a skipped wake still arms"),
    ("pe_engine.v", "if (!done && wake[5] && cc_true) done = 1'b1;", "", "wake never wakes a wait"),
    ("pe_engine.v", "wake_n = (!annul && op == 3'd7 && instr[7:5] == 3'd5) ? {1'b1, instr[4:0]} : 6'd0;",
     "if (!annul && op == 3'd7 && instr[7:5] == 3'd5) wake_n = {1'b1, instr[4:0]};",
     "wake stays armed after its wait"),
    ("pe_engine.v", "3'd1: x_n = (instr[4:3] == 2'd3) ? x + v : v;", "3'd1: x_n = v;", "add to X overwrites X"),
    ("pe_engine.v", "3'd2: y_n = (instr[4:3] == 2'd3) ? y + v : v;", "3'd2: y_n = (instr[4:3] == 2'd3) ? x + v : v;",
     "add to Y adds to X"),
    ("pe_core.v", "pin_out <= {1'b0, {7{pins_ext[15]}}, 8'h00};", "pin_out <= 16'h0000;", "reset strap ignored"),
]


SPI_TESTS = ["test_spi_registers", "test_fifo_port_burst", "test_uart_rx", "test_eth_loopback"]


def apply(work, fname, orig, mutant):
    path = os.path.join(work, "src", fname)
    text = open(path).read()
    if text.count(orig) != 1:
        return False
    open(path, "w").write(text.replace(orig, mutant))
    return True


def check_ci(i):
    """CI mode: build, then co-simulation (or the SPI tests for pe_spi.v)."""
    fname, orig, mutant, desc = MUTATIONS[i]
    work = mutkit.workdir()
    try:
        if not apply(work, fname, orig, mutant):
            return i, "SKIP", "original text not found exactly once"
        b, log = mutkit.build(work)
        if b != "ok":
            return i, "BUILD-ERROR", b + ": " + log.strip().splitlines()[-1] if log.strip() else b
        if fname == "pe_spi.v":
            v, failed, _ = mutkit.protocol(work, SPI_TESTS)
        else:
            v, failed, _ = mutkit.cosim(work)
        return i, {"killed": "KILLED", "survived": "SURVIVED"}.get(v, v.upper()), ",".join(failed)[:200]
    finally:
        shutil.rmtree(work, ignore_errors=True)


def check_matrix(i):
    """Every check, independently, on one mutation."""
    fname, orig, mutant, desc = MUTATIONS[i]
    work = mutkit.workdir()
    row = {"id": i, "file": fname, "desc": desc}
    try:
        if not apply(work, fname, orig, mutant):
            row["build"] = "skip"
            return row
        row["build"], _ = mutkit.build(work)
        if row["build"] != "ok":
            return row
        row["cosim"], f, _ = mutkit.cosim(work)
        row["protocol"], f, secs = mutkit.protocol(work)
        row["protocol_failed"] = f
        row["formal"] = mutkit.formal(work, [fname])
        return row
    finally:
        shutil.rmtree(work, ignore_errors=True)


def summarise(rows):
    """Kill matrix summary: which checks catch which mutations."""
    c = mutkit.caught
    built = [r for r in rows if r.get("build") == "ok"]
    by = {k: {r["id"] for r in built if c(r[k])} for k in ("cosim", "protocol", "formal")}
    anyk = by["cosim"] | by["protocol"] | by["formal"]
    lines = [f"{len(rows)} mutations, {len(built)} build "
             f"({len(rows) - len(built)} build errors or skips, not counted)",
             f"caught by any check:        {len(anyk)}/{len(built)}",
             f"caught by protocol tests:   {len(by['protocol'])}",
             f"caught by co-simulation:    {len(by['cosim'])}",
             f"caught by formal proofs:    {len(by['formal'])} "
             f"(of {sum(r['formal'] != 'n/a' for r in built)} in files the proofs read)",
             f"only the protocol tests:    {len(by['protocol'] - by['cosim'] - by['formal'])}",
             f"only co-simulation:         {len(by['cosim'] - by['protocol'] - by['formal'])}",
             f"only formal:                {len(by['formal'] - by['protocol'] - by['cosim'])}",
             f"missed by every check:      {len(built) - len(anyk)}"]
    return "\n".join(lines)


def mark(v):
    return {"killed": "X", "hang": "H", "survived": ".", "n/a": "-", "crash": "C"}.get(v, v)


def matrix_line(r):
    return (f"[{r['id']:2}] build={r['build']:5} cosim={mark(r.get('cosim', '')):2} "
            f"protocol={mark(r.get('protocol', '')):2} formal={mark(r.get('formal', '')):2} {r['desc']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ids", nargs="*", type=int)
    ap.add_argument("--matrix", action="store_true", help="every check on every mutation")
    ap.add_argument("-j", "--jobs", type=int, default=1)
    ap.add_argument("--json", help="write matrix rows to this file")
    ap.add_argument("--shard", metavar="I/N", help="only mutations I, I+N, I+2N, ... (0 <= I < N)")
    ap.add_argument("--merge", nargs="+", metavar="JSON", help="combine --matrix shard results and report")
    ap.add_argument("--out", help="with --merge: write the combined rows here")
    a = ap.parse_args()
    if a.merge:
        rows = mutkit.merge_rows(a.merge, len(MUTATIONS))
        for r in rows:
            print(matrix_line(r))
        if a.out:
            json.dump(rows, open(a.out, "w"), indent=1)
        hangs = [r for r in rows if "hang" in (r.get("cosim"), r.get("protocol"), r.get("formal"))]
        print("\n" + summarise(rows))
        print("hangs (counted as caught): " + ("; ".join(f"[{r['id']}] {r['desc']}" for r in hangs) or "none"))
        return 0
    mutkit.snapshot()
    ids = mutkit.shard(a.ids or list(range(len(MUTATIONS))), a.shard)

    if not a.matrix:
        bad = 0
        with ThreadPoolExecutor(a.jobs) as ex:
            for i, verdict, info in ex.map(check_ci, ids):
                print(f"[{i:2}] {verdict:11} {MUTATIONS[i][3]}" + (f"  ({info})" if verdict != "KILLED" else ""),
                      flush=True)
                bad += verdict != "KILLED"
        print(f"\n{len(ids) - bad}/{len(ids)} mutations killed"
              + (f"; {bad} survived, did not build, or did not apply" if bad else ""))
        return 1 if bad else 0

    rows = []
    with ThreadPoolExecutor(a.jobs) as ex:
        for r in ex.map(check_matrix, ids):
            rows.append(r)
            print(matrix_line(r), flush=True)
            if a.json:   # after every row, so a run cut short keeps what it did
                json.dump(rows, open(a.json, "w"), indent=1)
    if a.json:
        json.dump(rows, open(a.json, "w"), indent=1)
    print("\n" + summarise(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
