/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// Timing non-interference: data cannot move an edge.
//
// Two copies of the engine (A and B) run the same program with the same
// configuration, from the same reset, with the same host access pattern.
// Everything else is free and may differ between them at every clock:
// X, Y, CRC, ISR and OSR contents, FIFO contents and levels, DMA traffic,
// every input pin, and every event flag.
//
// Theorem 1 (default): if the two copies make the same control decisions
// (whether an instruction completes or waits, whether it jumps, and where),
// then on every clock they have the same PC, delay counter, tick, TIME and
// timeout counter, evaluate the same instruction, and can write pins only on
// the same clocks. So the only way data reaches timing is through a decision
// the program explicitly asks for. A SKIP is not one: the copies may disagree
// on every SKIP and the theorem still holds.
//
// Theorem 2 (-DNI_STRAIGHT): no decisions are assumed. Instead the program
// may use every instruction except those that decide on data: no
// conditional JMP, no JMP straight after a SKIP, no WAIT, no blocking
// PUSH/PULL, no OUT/MOV to PC, and autopush/autopull off. v5 stage 3:
// no mput/mget either (they wait on the MAC, like a blocking PULL); in
// theorem 1 they are decisions like any wait, and the MAC's busy bit and
// results are free per copy. For any such
// program the whole timing trace is identical for all data and inputs:
// it is constant-time, like a cryptographic routine.
//
// Theorem 3 (-DNI_REFILL): retiring the same redirect-class word leaves
// both copies with exactly the scheduled refill, even if their decisions,
// targets, cancellation and timeout outcomes differ. Their PCs and future
// programs are allowed to diverge in this experiment.
//
// Proved unbounded (k-induction) by formal/ni_run.sh.
module ni_timing (
    input wire        clk,
    input wire        rst_n,
    input wire        en,
    input wire        restart,
    input wire        step,
    input wire        flush,
    input wire        freeze_a,   // v5: the instruction SRAM was written last clock
    input wire        freeze_b,
    input wire        ext,        // v5: BANK.EXT, the same host pattern in both
    // host port: same access pattern, data free except config writes
    input wire        sel,
    input wire        we,
    input wire        re,
    input wire        rc,
    input wire [3:0]  off,
    input wire [15:0] wdata_a,
    input wire [15:0] wdata_b,
    // The shared SRAM response. Each copy registers the word before use.
    input wire [15:0] instr,
    // everything below is free per copy
    input wire [15:0] pin_a,
    input wire [15:0] pin_b,
    input wire [7:0]  flags_a,
    input wire [7:0]  flags_b,
    // A packet RAM response may have reserved a TX slot in either copy.
    input wire        dma_pending_a,
    input wire        dma_pending_b,
    input wire        dma_push_a,
    input wire        dma_push_b,
    input wire [15:0] dma_wdata_a,
    input wire [15:0] dma_wdata_b,
    input wire        dma_pop_a,
    input wire        dma_pop_b,
    // v5 stage 3: the MAC's state is free per copy (busy and results)
    input wire        cop_ready_a,
    input wire        cop_ready_b,
    input wire [15:0] cop_q_a,
    input wire [15:0] cop_q_b
);

  wire [8:0]  fa_a, fa_b, pc_a, pc_b, ja_a, ja_b;  // v5 1b: 9-bit PC
  wire [14:0] trap_a, trap_b;
  wire [3:0]  pg_a_, pg_b_;
  wire [4:0]  dl_a, dl_b;
  wire [15:0] om_a, om_b, oem_a, oem_b, sm_a, sm_b;
  wire [15:0] tm_a, tm_b, to_a, to_b, dc_a, dc_b;
  wire [15:0] cd_a, cd_b, pg_a, pg_b, pm_a, pm_b, pcf_a, pcf_b, tmo_a, tmo_b;
  wire [15:0] sc_a, sc_b;  // v5 S2: SHIFT has 16 bits (CRC32, CRC_FCS)
  wire [2:0]  txl_a, txl_b, rxl_a, rxl_b;
  wire        tick_a, tick_b, done_a, done_b, jump_a, jump_b, trp_a, trp_b;
  wire        st_a, st_b, an_a, an_b, dh_a, dh_b;

  wire        iv_a, iv_b, trap_fill_a, trap_fill_b;
  wire        bottom_fill_a, bottom_fill_b, prefix_a, prefix_b;
  wire [15:0] iq_a, iq_b, trap_iq_a, trap_iq_b, bottom_iq_a, bottom_iq_b;

  // v5-speed: the engine takes the host's writes as decoded strobes
  // (pe_core's pe_hostdec); here they are the decode of the free access
  wire [15:0] hw    = (sel && !ext && we) ? (16'h0001 << off) : 16'h0000;
  wire [1:0]  hwx   = {sel && ext && we && off == 4'h8, sel && ext && we && off == 4'h7};
  wire        hfsel = sel && !ext && off == 4'hF;

`define NI_COPY(S, WD, PIN, FL, DPU, DWD, DPO, CR, CQ) \
  pe_engine_x u_``S ( \
      .clk(clk), .rst_n(rst_n), .en(en), .restart(restart), .step(step), .flush(flush), \
      .freeze(freeze_``S), .ext(ext), .pc_out(), .page(pg_``S``_), \
      .sel(sel), .we(we), .re(re), .rc(rc), .off(off), .wdata(WD), .rdata(), \
      .hw(hw), .hwx(hwx), .hfsel(hfsel), \
      .fetch_addr(fa_``S), .instr(instr), .pin_in(PIN), .flags(FL), \
      .out_mask(om_``S), .out_val(), .late_val(), .oe_mask(oem_``S), .oe_val(), \
      .flag_set(), .flag_clr(), \
      .dma_pending(dma_pending_``S), .dma_push(DPU), .dma_wdata(DWD), .dma_pop(DPO), \
      .tx_level(txl_``S), .rx_level(rxl_``S), .rx_word(), \
      .cop_we(), .cop_idx(), .cop_wdata(), .cop_ready(CR), .cop_q(CQ), \
      .clkdiv(cd_``S), .prog(pg_``S), .pinmap(pm_``S), .timeout(tmo_``S), .pincfg(pcf_``S), \
      .shiftcfg(sc_``S), .trap(trap_``S), .to_cnt(to_``S), .time_cnt(tm_``S), \
      .divcnt(dc_``S), .pc(pc_``S), .delay(dl_``S), .stalled(st_``S), .annul(an_``S), \
      .div_hit(dh_``S), .tick(tick_``S), .done(done_``S), .trapped(trp_``S), \
      .jump(jump_``S), .jump_addr(ja_``S), .smask(sm_``S), .iv(iv_``S), .iq(iq_``S), \
      .trap_fill(trap_fill_``S), .trap_iq(trap_iq_``S), \
      .bottom_fill(bottom_fill_``S), .bottom_iq(bottom_iq_``S), .page_prefix(prefix_``S));

  `NI_COPY(a, wdata_a, pin_a, flags_a, dma_push_a, dma_wdata_a, dma_pop_a, cop_ready_a, cop_q_a)
  `NI_COPY(b, wdata_b, pin_b, flags_b, dma_push_b, dma_wdata_b, dma_pop_b, cop_ready_b, cop_q_b)

  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;

  wire host_push   = sel && we && off == 4'hF;
  wire host_commit = sel && rc && off == 4'hF;
  wire eval_a = tick_a && dl_a == 5'd0;   // an instruction is evaluated
  wire eval_b = tick_b && dl_b == 5'd0;

  // The program restrictions apply to the word in execute. Both copies
  // prove its validity and contents agree on every evaluation clock.
  wire [2:0] op       = iq_a[15:13];
  wire       is_jmp   = op == 3'd0 || op == 3'd6;
  wire       is_skip  = op == 3'd7 && iq_a[7:5] == 3'd6;
  reg        prev_skip;  // the last instruction evaluated was a SKIP
  always @(posedge clk)
    if (!rst_n || restart) prev_skip <= 1'b0;
    else if (eval_a && done_a) prev_skip <= is_skip;

  always @(*) begin
    if (!f_past_valid) assume (!rst_n);

    // The same configuration: writes to the timing and pin-map registers
    // (CLKDIV, PROG, PINMAP, PINCFG, SHIFT, TIMEOUT, TRAP) carry the same
    // value in both copies. X, Y, CRC, CRCPOLY, STATUS and FIFO writes are free,
    // and so are (v5 S2) CRC_X and CRCPOLY_X, the extension registers 7, 8:
    // the 32-bit CRC unit is free data like the rest.
    if (sel && we && off <= 4'h6) assume (wdata_a == wdata_b);

    // The DMA contract each engine relies on (proven in pe_dma)
    // v5: host IMEM writes, and so freezes, are the same in both runs
    assume (freeze_a == freeze_b);
    assume (!(freeze_a && (restart || step)));
    assume (!(dma_push_a && txl_a == 3'd4));
    assume (!(dma_pop_a  && (rxl_a == 3'd0 || host_commit)));
    assume (!(dma_push_b && txl_b == 3'd4));
    assume (!(dma_pop_b  && (rxl_b == 3'd0 || host_commit)));

`ifdef NI_STRAIGHT
    // Theorem 2: a program that never decides on data
    assume (!sc_a[2] && !sc_a[3]);              // no autopush / autopull
    if (eval_a) begin
      if (is_jmp) assume (iq_a[7:5] == 3'd0 && !prev_skip);
      assume (op != 3'd1);                      // no WAIT
      if (op == 3'd4) assume (!iq_a[5]);       // PUSH/PULL never block
      if (op == 3'd4) assume (!iq_a[4]);       // v5: no mput/mget (they wait while the MAC is busy)
      if (op == 3'd3) assume (iq_a[7:5] != 3'd5);   // no OUT PC
      if (op == 3'd5) assume (iq_a[7:5] != 3'd5);   // no MOV PC
      if (op == 3'd7 && iq_a[7:5] == 3'd7) assume (!prev_skip);  // v5: no PAGE right after a SKIP
    end
`elsif NI_REFILL
    // Independent decisions and targets; the local contract below applies
    // whenever both copies retire the same redirect-class word.
`else
    // Theorem 1: the copies make the same control decisions
    assume (done_a == done_b);
    assume (jump_a == jump_b);
    if (jump_a) assume (ja_a == ja_b);
`endif
  end

`ifdef NI_REFILL
  wire pc_write = (op == 3'd3 || op == 3'd5) && iq_a[7:5] == 3'd5;
  wire timed_wait = op == 3'd1 && iq_a[4];
  wire [4:0] encoded_delay = iq_a[12:8] & (5'b11111 >> pcf_a[8:7]);
  wire [8:0] bottom = {trap_a[14:12], pg_a[9:4]};
  wire [8:0] successor = (pc_a == {trap_a[11:9], pg_a[15:10]}) ? bottom : pc_a + 9'd1;
  wire [8:0] literal_target = {pc_a[8:6], op[1], iq_a[4:0]};
  wire resident = is_jmp && !prefix_a && (literal_target == trap_a[8:0] ||
                  literal_target == bottom || literal_target == pc_a || literal_target == successor);
  wire [4:0] expected_delay = (!resident && en && cd_a == 16'd0 && encoded_delay == 0) ?
                              5'd1 : encoded_delay;
  wire pair_retires = rst_n && !restart && eval_a && eval_b &&
                      (done_a || trp_a) && (done_b || trp_b) &&
                      iq_a == iq_b && pcf_a == pcf_b && cd_a == cd_b &&
                      pc_a == pc_b && pg_a == pg_b && trap_a == trap_b && prefix_a == prefix_b &&
                      (is_jmp || pc_write);
  wire host_refetch = freeze_a || hw[1] || hw[6];
  // Track through the first successor evaluation, including refill bubbles,
  // divider clocks and encoded delay. The successors may have different PCs.
  reg awaiting_successor = 1'b0;
  always @(posedge clk) begin
    if (!rst_n || restart) awaiting_successor <= 1'b0;
    else if (pair_retires) awaiting_successor <= 1'b1;
    else if (eval_a) awaiting_successor <= 1'b0;
  end
  always @(*) if (awaiting_successor) begin
    assert (cd_a == cd_b && dc_a == dc_b && dh_a == dh_b);
    assert (iv_a == iv_b && trap_fill_a == trap_fill_b && bottom_fill_a == bottom_fill_b);
    assert (dl_a == dl_b && tick_a == tick_b && eval_a == eval_b);
  end
  always @(posedge clk) begin
    if (f_past_valid && $past(pair_retires)) begin
      assert (iv_a == $past(resident && !host_refetch));
      assert (iv_b == iv_a);
      assert (dl_a == $past(expected_delay) && dl_b == $past(expected_delay));
    end
    cover (pair_retires && resident && !an_a && !an_b && jump_a != jump_b);
    cover (pair_retires && is_jmp && !resident && !an_a && !an_b && jump_a != jump_b);
    cover (pair_retires && is_jmp && iq_a[7:5] != 0 && resident && an_a && jump_b);
    cover (pair_retires && is_jmp && iq_a[7:5] != 0 && !resident && an_a && jump_b);
    cover (awaiting_successor && eval_a && pc_a != pc_b);
    cover (pair_retires && pc_write && an_a != an_b);
    // WAIT.T has no refill penalty even when the copies choose
    // different successors. A trap discards its delay as in v5.
    if (f_past_valid && $past(rst_n && !restart && eval_a && timed_wait &&
                              (done_a || trp_a) && !freeze_a && !hw[1] && !hw[6])) begin
      assert (iv_a);
      assert (dl_a == ($past(trp_a) ? 5'd0 : $past(encoded_delay)));
    end
    cover (rst_n && eval_a && eval_b && iq_a == iq_b && timed_wait &&
           encoded_delay != 0 && trp_a && done_b);
  end
`else
  always @(*) begin
    if (f_past_valid && rst_n) begin
      // the same configuration (an inductive invariant)
      assert (cd_a == cd_b && pg_a == pg_b && pm_a == pm_b && pcf_a == pcf_b);
      assert (sc_a == sc_b && tmo_a == tmo_b && trap_a == trap_b);
      // THE CLAIM: the same instruction, on the same clocks
      assert (pc_a == pc_b);
      // (v5 1b: the armed page may differ, like the annul flag, since a SKIP
      // may cancel a `page`; the jump targets it makes are in the premise)
      assert (fa_a == fa_b);
      assert (trap_fill_a == trap_fill_b);
      if (!trap_fill_a && !freeze_a) assert (trap_iq_a == trap_iq_b);
      assert (bottom_fill_a == bottom_fill_b && prefix_a == prefix_b);
      if (!trap_fill_a && !bottom_fill_a && !freeze_a) assert (bottom_iq_a == bottom_iq_b);
      assert (iv_a == iv_b);
      if (iv_a) assert (iq_a == iq_b);
      if (eval_a || eval_b) assert (iv_a && iv_b);
      assert (dl_a == dl_b);
      assert (dc_a == dc_b && dh_a == dh_b);
      assert (tick_a == tick_b);
      assert (tm_a == tm_b);           // TIME, so timestamps agree too
      assert (to_a == to_b);           // the timeout counter: traps agree
      assert (st_a == st_b);
      assert (trp_a == trp_b);
      // pins are written only on evaluation clocks, which are the same, and
      // the side-set pins are the same: data changes a value, never a time
      assert (eval_a == eval_b);
      assert (sm_a == sm_b);
      if (om_a != 16'h0 || oem_a != 16'h0) assert (eval_a);
      if (om_b != 16'h0 || oem_b != 16'h0) assert (eval_b);
`ifdef NI_STRAIGHT
      assert (done_a == done_b && jump_a == jump_b);
      assert (pg_a_ == pg_b_);         // v5 1b: no SKIP decides a PAGE here
      // only a SKIP can leave an instruction cancelled (inductive invariant)
      if (an_a || an_b) assert (prev_skip);
`endif
    end
  end
`endif

endmodule
