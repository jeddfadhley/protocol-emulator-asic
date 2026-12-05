#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Mutation testing: does the verification catch deliberately planted bugs?

Each mutation edits one line of RTL in a scratch copy of the repo, then runs
the lockstep co-simulation (and, for SPI mutations, the SPI-level tests). A
mutation is "killed" if some test fails. Survivors point at holes in the
verification.

    python3 test/mutate.py            # all mutations
    python3 test/mutate.py 3 7        # selected ones
"""

import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (file, original text, mutated text, description)
MUTATIONS = [
    ("pe_engine.v", "3'd5: cond = (x != y);", "3'd5: cond = (x == y);", "JMP x!=y inverted"),
    ("pe_engine.v", "if (instr[7:5] == 3'd2) x_n = x - 16'd1;", "", "JMP x-- forgets to decrement"),
    ("pe_engine.v", "3'd7: cond = (osr_cnt < pull_thresh);".replace("3'd7", "default"),
     "default: cond = (osr_cnt <= pull_thresh);", "!OSRE off by one"),
    ("pe_engine.v", "if (autopush && cnt_sum >= {1'b0, push_thresh}) begin",
     "if (autopush && cnt_sum > {1'b0, push_thresh}) begin", "autopush threshold off by one"),
    ("pe_engine.v", "if (!done && p != instr[7]) armed_n = 1'b1;", "", "edge wait never arms"),
    ("pe_engine.v", "          pc_n = trap_addr;", "          pc_n = pc;", "trap does not jump"),
    ("pe_engine.v", "trapped = !done && instr[4] && (to_cnt == timeout);",
     "trapped = !done && (to_cnt == timeout);", "every wait can trap"),
    ("pe_engine.v", "      fb = c[15] ^ b;", "      fb = c[14] ^ b;", "CRC feedback tap wrong"),
    # v5 S2
    ("pe_engine.v", "      timed_out <= (timed_out & ~(host_w && off == R_STATUS && wdata[12])) | ev_timed_out;",
     "      timed_out <= (timed_out | ev_timed_out) & ~(host_w && off == R_STATUS && wdata[12]);",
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
    ("pe_engine.v", "          delay_n = dly;", "          delay_n = dly - (dly != 0);", "delay one tick short"),
    ("pe_engine.v", "div_hit <= divcnt_d >= clkdiv_d;",
     "div_hit <= divcnt_d > clkdiv_d;", "clock divider off by one"),
    ("pe_engine.v", "wire [8:0] pc_inc1 = (pc == wrap_top) ? wrap_bottom : pc + 9'd1;",
     "wire [8:0] pc_inc1 = (pc == wrap_top) ? wrap_bottom + 9'd1 : pc + 9'd1;", "wrap lands one late"),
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
    ("pe_core.v", "  wire [15:0] out_e1 = merge(out_e0, om1, ov1);",
     "  wire [15:0] out_e1 = merge(out_e0, om1, ov1) | (pin_out & om0);", "engine priority broken"),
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
    ("pe_dma.v", "wire room0 = push0 ? tx_level0 < 3'd3 : tx_level0 != 3'd4;",
     "wire room0 = push0 ? tx_level0 < 3'd2 : tx_level0 != 3'd4;", "TX DMA stops one word early"),
    ("pe_dma.v", "wire room0 = push0 ? tx_level0 < 3'd3 : tx_level0 != 3'd4;",
     "wire room0 = tx_level0 != 3'd4;", "v5: TX room test forgets the word in flight"),
    ("pe_dma.v", "  wire ok0 = act0 && !host_ram && (", "  wire ok0 = act0 && !host_ram_we && (",
     "v5: DMA takes the RAM during a host pre-read"),
    ("pe_dma.v", "  wire ok1 = act1 && !host_ram && (", "  wire ok1 = act1 && !host_ram_pre && (",
     "v5: DMA ignores host RAM writes"),
    ("pe_core.v", "  always @(posedge clk) freeze <= {iwe1, iwe0};", "  always @(posedge clk) freeze <= 2'b00;",
     "v5: engine runs on the clock its instruction was not fetched"),
    ("pe_engine.v", "                         freeze ? divcnt : divcnt + 16'd1;",
     "                         divcnt + 16'd1;", "v5: a freeze lets the divider run on"),
    ("pe_dma.v", "c[22] ? {c[9:7], c[6:0] + 7'd1} : c[9:0] + 10'd1", "c[9:0]",
     "DMA address does not advance"),
    ("pe_dma.v", "(c[20:10] == FOREVER) ? FOREVER : c[20:10] - 11'd1", "c[20:10] - 11'd1", "ring-buffer DMA runs out"),
    ("pe_core.v", "      if (bus_rc && bus_addr == A_RAM_DATA) ram_addr <= ram_addr + 10'd1;\n", "",
     "RAM read does not advance"),
    ("pe_core.v", "A_FLAG_SET: flags <= fl_e1 | bus_wdata[7:0];", "A_FLAG_SET: flags <= bus_wdata[7:0];",
     "FLAG_SET overwrites the flags"),
    ("pe_core.v", "    pram_wd = dma_sel1 ? rxw1 : rxw0;", "    pram_wd = rxw0;",
     "RX DMA stores the wrong engine's word"),
    ("pe_core.v", "      pram_re = 1'b1;\n      pram_a  = ram_addr;", "      pram_re = 1'b1;",
     "v5: host pre-read reads the DMA's word"),
    ("pe_engine.v", "  wire [2:0] jpage   = page[3] ? page[2:0] : pc[8:6];", "  wire [2:0] jpage   = pc[8:6];",
     "v5: page prefix ignored"),
    ("pe_engine.v", "          page_n = 4'd0;\n", "", "v5: a trap keeps the armed page"),
    ("pe_dma.v", "c[22] ? {c[9:7], c[6:0] + 7'd1} : c[9:0] + 10'd1", "c[9:0] + 10'd1",
     "v5: legacy DMA leaves the 128-word window"),
    ("pe_engine.v", "                      done ? (jump ? f_jump : f_inc) :",
     "                      done ? f_inc :", "v5: next fetch ignores jumps"),
    ("pe_spi.v", "sck_s[1] && !sck_s[0] && bitcnt == 4'd0;", "sck_s[2] && !sck_s[1] && bitcnt == 4'd0;",
     "v5: pre-read comes with the load, a clock late"),
    ("pe_spi.v", " || bus_addr == 7'h69;", ";", "SPI bursts walk off RAM_DATA"),
    # timing work: half-clock pins, registered CTRL pulses, precomputed tick
    ("pe_core.v", "assign pin_pad = (pin_late & pin_neg) | (~pin_late & pin_out);",
     "assign pin_pad = pin_out;", "late pin writes are not late"),
    ("pe_core.v", "pin_out  <= out_e1 | bus_wdata;\n            pin_late <= lt_e1 & ~bus_wdata;",
     "pin_out  <= out_e1 | bus_wdata;\n            pin_late <= lt_e1;", "PIN_SET keeps the late flag"),
    ("pe_engine.v", "late_val = (late_val & ~mm) | (((late_val & mb) != 16'h0000) ? mm : 16'h0000);", "",
     "differential mirror drops the late flag"),
    ("pe_engine.v", "div_hit <= divcnt_d >= clkdiv_d;", "div_hit <= divcnt_d > clkdiv_d;",
     "precomputed divider compare off by one"),
    ("pe_core.v", "step    <= ctrl_w ? bus_wdata[7:6] : 2'b00;", "step    <= ctrl_w ? bus_wdata[5:4] : 2'b00;",
     "STEP pulse wired to the RESTART bits"),
    ("pe_engine.v", "assign fetch_addr = !rst_n ? 9'd0 : restart ? {3'b000, origin_d} :",
     "assign fetch_addr = !rst_n ? 9'd0 :", "fetch address misses RESTART"),
    ("pe_engine.v", "wire [5:0] origin_d = (hsel && we && off == R_PROG) ? {wdata[3:0], 2'b00} : origin;",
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


def run(cmd, cwd, env):
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def failed(test_dir):
    path = os.path.join(test_dir, "results.xml")
    if not os.path.exists(path):
        return True  # did not even build/run: counts as caught
    return "<failure" in open(path).read()


def main(selected):
    killed, survived = [], []
    for i, (fname, orig, mutant, desc) in enumerate(MUTATIONS):
        if selected and i not in selected:
            continue
        work = tempfile.mkdtemp(prefix="pemu_mut_")
        try:
            for d in ("src", "test", "sw"):
                shutil.copytree(os.path.join(ROOT, d), os.path.join(work, d),
                                ignore=shutil.ignore_patterns("sim_build*", "*.fst", "results.xml", "__pycache__"))
            path = os.path.join(work, "src", fname)
            text = open(path).read()
            if text.count(orig) != 1:
                print(f"[{i:2}] SKIP  {desc}: original text not found once")
                continue
            open(path, "w").write(text.replace(orig, mutant))
            env = dict(os.environ, COSIM_SEEDS="12", COSIM_CYCLES="1500")
            test_dir = os.path.join(work, "test")
            if fname == "pe_spi.v":
                run(["make", "-s", "COCOTB_TEST_FILTER=test_spi_registers|test_fifo_port_burst|test_uart_rx"
                     "|test_eth_loopback"],
                    test_dir, env)
            else:
                run(["make", "-s", "TB=core"], test_dir, env)
            if failed(test_dir):
                killed.append(desc)
                print(f"[{i:2}] KILLED   {desc}")
            else:
                survived.append(desc)
                print(f"[{i:2}] SURVIVED {desc}")
        finally:
            shutil.rmtree(work, ignore_errors=True)
    total = len(killed) + len(survived)
    print(f"\n{len(killed)}/{total} mutations killed")
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main({int(a) for a in sys.argv[1:]}))
