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
    ("pe_engine.v", "if (iq[7:5] == 3'd2) x_n = x - 16'd1;", "", "JMP x-- forgets to decrement"),
    ("pe_engine.v", "3'd7: cond = (osr_cnt < pull_thresh);".replace("3'd7", "default"),
     "default: cond = (osr_cnt <= pull_thresh);", "!OSRE off by one"),
    ("pe_engine.v", "if (autopush && cnt_sum >= {1'b0, push_thresh}) begin",
     "if (autopush && cnt_sum > {1'b0, push_thresh}) begin", "autopush threshold off by one"),
    ("pe_engine.v", "armed_n = p != iq[7];", "armed_n = 1'b0;", "edge wait never arms"),
    ("pe_engine.v", "          pc_n = trap_addr;", "          pc_n = pc;", "trap does not jump"),
    ("pe_engine.v", "trapped = !done && iq[4] && (to_cnt == timeout);",
     "trapped = !done && (to_cnt == timeout);", "every wait can trap"),
    ("pe_engine.v", "      fb = c[15] ^ b;", "      fb = c[14] ^ b;", "CRC feedback tap wrong"),
    # v5 S2
    ("pe_engine.v", "      timed_out <= (timed_out & ~(hw[R_STATUS] && wdata[12])) | ev_timed_out;",
     "      timed_out <= (timed_out | ev_timed_out) & ~(hw[R_STATUS] && wdata[12]);",
     "S2: a write-1 clear beats a new TIMED_OUT event (v4 race)"),
    ("pe_engine.v", "                      crc_x_n = crc;", "                      crc_x_n = crc_x;",
     "S2: mov crc, crc swap loses V"),
    ("pe_engine.v", "  wire [15:0] crc_view   = crc_fcs ? bitrev16(~crc) : crc;",
     "  wire [15:0] crc_view   = crc_fcs ? ~crc : crc;", "S2: FCS view not bit-reversed"),
    # v5 S5
    ("pe_line.v", "  wire in_win = phase[15] ^ phase[14];", "  wire in_win = phase[15];",
     "S5: Manchester mid-bit window wrong"),
    ("pe_line.v", "  wire       drop     = stuffing && stuff_pend && !hold;",
     "  wire       drop     = 1'b0;", "S5: no destuffing"),
    ("pe_core.v", "  wire [15:0] pin_e1 = len1 ? {pin_in[15], lrx1, pin_in[11:0]} : pin_in;",
     "  wire [15:0] pin_e1 = len0 ? {pin_in[15], lrx1, pin_in[11:0]} : pin_in;",
     "S5: engine 1's pin overlay keyed on line 0"),
    ("pe_engine.v", "delay_n = retire_delay;",
     "delay_n = retire_delay - (retire_delay != 0);", "delay one tick short"),
    ("pe_engine.v", "div_hit <= divcnt_d >= clkdiv_d;",
     "div_hit <= divcnt_d > clkdiv_d;", "clock divider off by one"),
    ("pe_engine.v", "wire [8:0] pc_inc1 = (pc == wrap_top) ? wrap_bottom : pc + 9'd1;",
     "wire [8:0] pc_inc1 = (pc == wrap_top) ? wrap_bottom + 9'd1 : pc + 9'd1;", "wrap lands one late"),
    ("pe_engine.v", "                  osr_n = x;\n", "                  osr_n = y;\n", "non-blocking PULL copies Y"),
    ("pe_engine.v", "          oe_val   = (i_oe_val & ~smask) | sval;", "          oe_val   = i_oe_val | sval;",
     "side-set pindirs do not override"),
    ("pe_engine.v", "if (done && iq[7]) flag_clr[iq[2:0]] = 1'b1;", "", "WAIT flag does not auto-clear"),
    ("pe_engine.v", "3'd5: source = time_cnt;", "3'd5: source = time_n;", "TIME read after increment"),
    ("pe_engine.v", "      if (host_load) pop_armed <= (rx_count != 3'd0);", "      if (host_load) pop_armed <= 1'b1;",
     "FIFO read pops a word it never showed"),
    ("pe_engine.v", "              if (iq[6] && isr_cnt < push_thresh) begin",
     "              if (iq[6] && isr_cnt <= push_thresh) begin", "PUSH iffull off by one"),
    ("pe_engine.v", "                  isr_cnt_n = n_ins;", "                  isr_cnt_n = 5'd0;", "OUT ISR count wrong"),
    ("pe_core.v", "ov01 = merge(ov0, om1, ov1)", "ov01 = merge(ov1, om0, ov0)", "engine priority broken"),
    # v5 stage 4: engine 2 in the pin/flag tree, its control, registers and DMA channel
    ("pe_core.v", "ov_a = merge(ov01, om2, ov2)", "ov_a = merge(ov2, om01, ov01)",
     "v5: engine 2 loses to engines 0/1 on a pin"),
    ("pe_core.v", "fs_a = (fs01 & ~fc2) | fs2;", "fs_a = fs01 | fs2;",
     "v5: engine 2's flag clear loses to an earlier set"),
    ("pe_core.v", "restart <= {(ctrl_w && bus_wdata[10]) || (ctrl2_w && bus_wdata[4]),",
     "restart <= {(ctrl2_w && bus_wdata[4]),", "v5: CTRL[10] does not restart engine 2"),
    # Was a change to esel, which Yosys shows has no functional fanout (an
    # equivalent mutant no test can kill). This puts the same alias in the
    # live write decoder: engine 2's write data also takes the high word.
    ("pe_core.v", "  wire [15:0] hw2  = (bank == 2'b01) ? wlo : 16'h0000;",
     "  wire [15:0] hw2  = (bank == 2'b01) ? (wlo | whi) : 16'h0000;", "v5: engine 3's absent block reaches engine 2"),
    ("pe_core.v", "  wire        dreg2 = bank[0];", "  wire        dreg2 = 1'b1;",
     "v5: DMA0_ADDR/COUNT also set channel 2"),
    ("pe_core.v", "  always @(posedge clk) freeze <= {iwe2, iwe1, iwe0};",
     "  always @(posedge clk) freeze <= {1'b0, iwe1, iwe0};",
     "v5: engine 2 runs on a clock its instruction was not fetched"),
    ("pe_core.v", "pram_wd = dma_sel == 2'd0 ? rxw0 : dma_sel == 2'd1 ? rxw1 : rxw2;",
     "pram_wd = dma_sel == 2'd0 ? rxw0 : rxw1;", "v5: RX DMA channel 2 stores engine 1's word"),
    ("pe_core.v", "  wire [7:0]  lb_low = (pin_out[7:0] & pin_oe[7:0]) | ~pin_oe[7:0];",
     "  wire [7:0]  lb_low = pin_out[7:0];", "loopback ignores pull-ups"),
    ("pe_core.v", "      sync2   <= sync1;", "      sync2   <= pins_ext;", "one synchronizer stage missing"),
    ("pe_core.v", "      pin_out <= next_out;",
     "      pin_out <= w_pin_clr ? (pin_out & pout_keep) : (out_e & pout_keep) | pout_set;",
     "PIN_CLR drops engine writes"),
    ("pe_fifo.v", "      count <= count + {2'b00, push} - {2'b00, pop};", "      count <= count + {2'b00, push};",
     "FIFO count ignores pops"),
    ("pe_spi.v", "    if (bus_we && !is_port) bus_addr_d = bus_addr + 7'd1;",
     "    if (bus_we) bus_addr_d = bus_addr + 7'd1;", "SPI bursts walk off the FIFO port"),
    ("pe_spi.v", "  assign bus_rc = !cs_n && data_phase && rw && sck_rise && bitcnt == 4'd15;",
     "  assign bus_rc = !cs_n && data_phase && rw && sck_fall && bitcnt == 4'd0;", "SPI pops on the trailing edge"),
    # v2: any-edge waits, differential pairs, packet RAM and DMA
    ("pe_engine.v", "done = edge_armed && (p != edge_lvl);", "done = edge_armed && (p != iq[7]);",
     "any-edge wait compares with the polarity bit"),
    ("pe_engine.v", "edge_lvl_n = p;", "edge_lvl_n = ~p;", "any-edge wait records the wrong level"),
    ("pe_engine.v", "(~{out_val[14:0], out_val[15]} & mm);", "({out_val[14:0], out_val[15]} & mm);",
     "differential pin not inverted"),
    ("pe_engine.v", "            oe_mask = oe_mask | mm;\n", "", "differential pin direction not mirrored"),
    ("pe_dma.v", "assign go[g] = ok[g] && ok[g-1:0] == {g{1'b0}};", "assign go[g] = ok[g];",
     "two DMA channels move in one clock"),
    ("pe_dma.v", "((txl == 3'd3) && !(pending[g] || push[g]))",
     "1'b0", "TX DMA stops one word early"),
    ("pe_dma.v", "((txl == 3'd3) && !(pending[g] || push[g]))",
     "(txl == 3'd3)", "v5: TX room test forgets the word in flight"),
    ("pe_dma.v", "  wire         host_ram = host_ram_we || host_ram_pre;", "  wire         host_ram = host_ram_we;",
     "v5: DMA takes the RAM during a host pre-read"),
    ("pe_dma.v", "  wire         host_ram = host_ram_we || host_ram_pre;", "  wire         host_ram = host_ram_pre;",
     "v5: DMA ignores host RAM writes"),
    ("pe_core.v", "  always @(posedge clk) freeze <= {iwe2, iwe1, iwe0};", "  always @(posedge clk) freeze <= 3'b000;",
     "v5: engine runs on the clock its instruction was not fetched"),
    ("pe_engine.v", "                         (freeze || (bubble && div_hit)) ? divcnt : divcnt + 16'd1;",
     "                         (bubble && div_hit) ? divcnt : divcnt + 16'd1;", "v5: a freeze lets the divider run on"),
    ("pe_dma.v", "c[22] ? {c[9:7], c[6:0] + 7'd1} : c[9:0] + 10'd1", "c[9:0]",
     "DMA address does not advance"),
    ("pe_dma.v", "(c[20:10] == FOREVER) ? FOREVER : c[20:10] - 11'd1", "c[20:10] - 11'd1", "ring-buffer DMA runs out"),
    ("pe_core.v", "      if (`WC(A_RAM_DATA) || (bus_rc && a69)) ram_addr <= ram_addr + 10'd1;",
     "      if (`WC(A_RAM_DATA)) ram_addr <= ram_addr + 10'd1;",
     "RAM read does not advance"),
    ("pe_core.v", "  wire [7:0]  flag_keep  = ~(({8{w_flags}}) |",
     "  wire [7:0]  flag_keep  = ~(({8{w_flags || w_flag_set}}) |",
     "FLAG_SET overwrites the flags"),
    ("pe_core.v", "    pram_wd = dma_sel == 2'd0 ? rxw0 : dma_sel == 2'd1 ? rxw1 : rxw2;", "    pram_wd = rxw0;",
     "RX DMA stores the wrong engine's word"),
    ("pe_core.v", "      pram_re = 1'b1;\n      pram_a  = ram_addr;", "      pram_re = 1'b1;",
     "v5: host pre-read reads the DMA's word"),
    ("pe_engine.v", "  wire [2:0] jpage   = page[3] ? page[2:0] : pc[8:6];", "  wire [2:0] jpage   = pc[8:6];",
     "v5: page prefix ignored"),
    ("pe_engine.v", "          page_n = 4'd0;\n", "", "v5: a trap keeps the armed page"),
    ("pe_dma.v", "c[22] ? {c[9:7], c[6:0] + 7'd1} : c[9:0] + 10'd1", "c[9:0] + 10'd1",
     "v5: legacy DMA leaves the 128-word window"),
    ("pe_engine.v", "                      done ? (jump ? f_taken : refetch_op ? f_inc : f_inc2) :",
     "                      done ? (refetch_op ? f_inc : f_inc2) :", "v5: next fetch ignores jumps"),
    ("pe_spi.v", "bus_pre <= rst_n && !cs_n && sck_rise &&", "bus_pre <= rst_n && !cs_n && sck_fall &&",
     "SPI read-ahead issued at the wrong SCK edge"),
    ("pe_spi.v", " || bus_addr == 7'h69;", ";", "SPI bursts walk off RAM_DATA"),
    # timing work: half-clock pins, registered CTRL pulses, precomputed tick
    ("pe_core.v", "assign pin_pad[15:8] = pad_if_low | (pad_if_high & pin_neg[15:8]);",
     "assign pin_pad[15:8] = pin_out[15:8];", "dedicated late pin writes are not late"),
    ("pe_core.v", "  wire [15:0] plate_keep = ~(({16{w_pin_out}}) | ({16{w_pin_set || w_pin_clr}} & bus_wdata));",
     "  wire [15:0] plate_keep = ~(({16{w_pin_out}}) | ({16{w_pin_clr}} & bus_wdata));", "PIN_SET keeps the late flag"),
    ("pe_engine.v", "late_val = (late_val & ~mm) | ({late_val[14:0], late_val[15]} & mm);", "",
     "differential mirror drops the late flag"),
    # (a "precomputed divider compare off by one" was listed here until
    # December 2026; it had become the same edit as "clock divider off by one")
    ("pe_core.v", "step    <= {ctrl2_w && bus_wdata[6], ctrl_w ? bus_wdata[7:6] : 2'b00};",
     "step    <= {ctrl2_w && bus_wdata[6], ctrl_w ? bus_wdata[5:4] : 2'b00};",
     "STEP pulse wired to the RESTART bits"),
    ("pe_engine.v", "restart ? {3'b000, origin_d} : bottom_fill ? f_hold :",
     "bottom_fill ? f_hold :", "fetch address misses RESTART"),
    ("pe_engine.v", "wire [5:0] origin_d = hw[R_PROG] ? {wdata[3:0], 2'b00} : origin;",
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
    ("pe_engine.v", "wake_n = (!annul && op == 3'd7 && iq[7:5] == 3'd5) ? {1'b1, iq[4:0]} : 6'd0;",
     "if (!annul && op == 3'd7 && iq[7:5] == 3'd5) wake_n = {1'b1, iq[4:0]};",
     "wake stays armed after its wait"),
    ("pe_engine.v", "3'd1: x_n = (iq[4:3] == 2'd3) ? x + v : v;", "3'd1: x_n = v;", "add to X overwrites X"),
    ("pe_engine.v", "3'd2: y_n = (iq[4:3] == 2'd3) ? y + v : v;", "3'd2: y_n = (iq[4:3] == 2'd3) ? x + v : v;",
     "add to Y adds to X"),
    ("pe_core.v", "pin_out <= {1'b0, {7{pins_ext[15]}}, 8'h00};", "pin_out <= 16'h0000;", "reset strap ignored"),
    # v5 stage 3 after stage 4: engine 2 can own the MAC
    ("pe_core.v", "  wire [2:0]  own = {mac_en && mac_owner == 2'd2, mac_en && mac_owner == 2'd1,",
     "  wire [2:0]  own = {mac_en && mac_owner == 2'd1, mac_en && mac_owner == 2'd1,",
     "S3: engine 2 owns the MAC with engine 1's OWNER"),
    # v5 stage 5 after stage 4: engine 2's line decoder
    ("pe_core.v", "  wire [15:0] pin_e2 = len2 ? {pin_in[15], lrx2, pin_in[11:0]} : pin_in;",
     "  wire [15:0] pin_e2 = len1 ? {pin_in[15], lrx2, pin_in[11:0]} : pin_in;",
     "S5: engine 2's pin overlay keyed on line 1"),
    # Fetch timing (docs/isa.md §2.1)
    ("pe_engine.v", "(en ? div_hit && !freeze && !bubble : step && !bubble)", "(en ? div_hit && !freeze : step)",
     "pipe: an instruction is evaluated while the register refills"),
    ("pe_engine.v", "delay_n = retire_delay;", "delay_n = dly;",
     "pipe: a redirect at CLKDIV 0 has no delay tick"),
    ("pe_engine.v", "          delay_n = 5'd0;", "          delay_n = {4'd0, pipe_dly};",
     "pipe: a cached trap incurs a spurious refill tick"),
    ("pe_engine.v", "reload_trap = freeze || cfg_w;", "reload_trap = cfg_w;",
     "pipe: a host IMEM write leaves the stale prefetch"),
    ("pe_engine.v", "reload_trap = freeze || cfg_w;", "reload_trap = freeze;",
     "pipe: a PROG/TRAP write leaves the stale prefetch"),
    ("pe_engine.v", "done ? (jump ? f_taken : refetch_op ? f_inc : f_inc2) :", "done ? (jump ? f_taken : f_inc) :",
     "pipe: the prefetch does not move on with PC"),
    ("pe_engine.v", "wire [8:0] pc_inc2 = pc == wrap_top ? after_bottom :",
     "wire [8:0] pc_inc2 = pc == wrap_top ? pc + 9'd2 :", "pipe: the prefetch ignores .wrap"),
    ("pe_engine.v", "wire       pipe_dly = en && clkdiv == 16'h0000;", "wire       pipe_dly = clkdiv == 16'h0000;",
     "pipe: STEP mode gets the redirect delay too"),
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
                print(f"[{i:2}] {verdict:11} {MUTATIONS[i][3]}" + (f"  ({info})" if info else ""),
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
