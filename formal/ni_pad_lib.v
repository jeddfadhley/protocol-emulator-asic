/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// Shared pieces of the pad-level timing proofs (formal/ni_pad.v,
// formal/ni_uart.v). Everything here is written from docs/isa.md, not
// copied from the RTL's decisions: what an instruction MAY write (its pin
// footprint) and which values its control decision reads.

// One engine, seen through the ports that formal/ni_pad.sh exposes.
//
//   eval  the engine evaluates an instruction on this clock (a tick with
//         no delay pending). Only then can it write pins.
//   fe/fl/fo  the instruction's footprint (isa.md sections 1, 2.1, 3):
//         the pins whose value it may write early (the pad changes at the
//         next rising edge), those whose value it may write late (`mov
//         pins, src late`: at the falling edge after it), and those whose
//         direction it may write. Side-set and the DIFF mirror are
//         included. A pin can be in both fe and fl: with DIFF, OUT_BASE + 1
//         takes a late mirrored write when the instruction runs, but only
//         its early side-set when a SKIP cancels it. The footprint ignores whether a SKIP has
//         cancelled the instruction and whether it stalls: those can only
//         remove a write, so the footprint is what the PROGRAM can do here.
//   dec   the values the instruction's control decision reads, per the
//         ISA tables, and nothing else (0 when there is no decision). A
//         value is in dec only on a tick where the ISA actually consults
//         it: the RX-full level of an autopush IN only when the count
//         reaches the threshold, the armed WAKE condition only when the
//         WAIT's own condition fails, and so on.
//   cancel  whether a SKIP cancels this instruction, from the ISA (the
//         harness computes it from skip_cond, see ni_pad_chip.vh; the
//         RTL's own ANNUL flip-flop is asserted equal to it, not assumed).
//   ctl   the instruction makes a control decision: JMP, WAIT, WAKE,
//         blocking PUSH/PULL, IN under autopush, OUT under autopull,
//         OUT/MOV to PC, and (v5) PAGE, which decides where the next jump
//         lands, and (v5 stage 3) mput/mget, which wait while the MAC is
//         busy. Only for these does a SKIP's outcome matter.
module ni_eview (
    input wire        tick,
    input wire [4:0]  delay,
    input wire [15:0] instr,
    input wire        cancel,     // this instruction is cancelled by a SKIP (ni_pad_chip.vh)
    input wire        armed,      // edge-armed state of a WAIT (isa.md 2.2)
    input wire        edge_lvl,   // the level an any-edge WAIT first saw
    input wire [4:0]  edge_sel,   // the edge condition that armed the WAIT
    input wire [5:0]  wake,
    input wire [15:0] pinmap,
    input wire [15:0] pincfg,
    input wire [15:0] shiftcfg,   // v5 S2: [14] CRC32, [15] CRC_FCS
    input wire [15:0] x,
    input wire [15:0] y,
    input wire [15:0] osr,
    input wire [15:0] isr,
    input wire [15:0] crc,
    input wire [15:0] time_cnt,
    input wire [4:0]  osr_cnt,
    input wire [4:0]  isr_cnt,
    input wire [2:0]  tx_count,
    input wire [2:0]  rx_count,
    input wire [15:0] tx_head,
    input wire [15:0] pin_in,     // the engine's own view (v5 S5: pins 12-14 from its line decoder)
    input wire [7:0]  flags,
    input wire        cop_ready,  // v5 stage 3: the MAC lets an mput/mget complete
    output wire       eval,
    output reg  [15:0] fe,
    output reg  [15:0] fl,
    output reg  [15:0] fo,
    output wire       ctl,
    output wire       is_skip,
    output wire       skip_cond,  // a SKIP's condition, as it reads it
    output wire       shift_op,   // changes the ISR or OSR bit count
    output wire       env_wake,   // a WAKE that arms a pin, flag or FIFO condition
    output wire       cond_jmp,
    output wire       pc_write,
    output reg  [31:0] dec,       // the decision's inputs, full (theorem P)
    output reg  [7:0]  env        // the decision's environment inputs (theorem C)
);
  function [15:0] nmask(input [4:0] n);
    reg [16:0] t;
    begin t = (17'd1 << n) - 17'd1; nmask = t[15:0]; end
  endfunction
  function [15:0] rotl(input [15:0] v, input [3:0] s);
    reg [31:0] t;
    begin t = {v, v} << s; rotl = t[31:16]; end
  endfunction
  function [15:0] rotr(input [15:0] v, input [3:0] s);
    reg [31:0] t;
    begin t = {v, v} >> s; rotr = t[15:0]; end
  endfunction
  function [4:0] nfield(input [3:0] f);
    nfield = (f == 4'd0) ? 5'd16 : {1'b0, f};
  endfunction
  function [15:0] bitrev(input [15:0] v);
    integer k;
    begin for (k = 0; k < 16; k = k + 1) bitrev[k] = v[15-k]; end
  endfunction

  wire [2:0] op  = instr[15:13];
  wire [2:0] dst = instr[7:5];
  wire [4:0] n   = nfield(instr[3:0]);

  wire [3:0] out_base  = pinmap[3:0];
  wire [3:0] set_base  = pinmap[7:4];
  wire [3:0] side_base = pinmap[11:8];
  wire [3:0] in_base   = pinmap[15:12];
  wire [4:0] out_count = nfield(pincfg[3:0]);
  wire [4:0] set_count = (pincfg[6:4] > 3'd5) ? 5'd5 : {2'b00, pincfg[6:4]};
  wire [1:0] side_count = pincfg[8:7];
  wire       side_pindir = pincfg[9];
  wire       diff      = pincfg[10];
  wire [3:0] jmp_pin   = pincfg[15:12];
  wire       out_right = shiftcfg[1];
  wire       autopush  = shiftcfg[2];
  wire       autopull  = shiftcfg[3];
  wire [4:0] push_th   = nfield(shiftcfg[7:4]);
  wire [4:0] pull_th   = nfield(shiftcfg[11:8]);

  assign eval = tick && delay == 5'd0;

  // ---- footprint
  reg [15:0] iv, il, io, sm, mb, mm;
  always @(*) begin
    iv = 16'h0; il = 16'h0; io = 16'h0;
    case (op)
      3'd3: if (dst == 3'd0) iv = rotl(nmask(n), out_base);
            else if (dst == 3'd4) io = rotl(nmask(n), out_base);
      3'd5: if (dst == 3'd0) begin
              iv = rotl(nmask(out_count), out_base);
              if (instr[4:3] == 2'd3) il = iv;           // mov pins, src late
            end else if (dst == 3'd4) io = rotl(nmask(out_count), out_base);
      3'd7: if (dst == 3'd0) iv = rotl(nmask(set_count), set_base);
            else if (dst == 3'd4) io = rotl(nmask(set_count), set_base);
      default: ;
    endcase
    sm = rotl(nmask({3'd0, side_count}), side_base);   // side-set is never late
    if (side_pindir) begin fe = iv & ~il; fl = il; fo = io | sm; end
    else begin fe = (iv & ~il) | sm; fl = il & ~sm; fo = io; end
    // DIFF: a write to OUT_BASE is also a write to OUT_BASE + 1, with the
    // same late flag. It replaces the engine's own write there, but that
    // one still happens if a SKIP cancels the write to OUT_BASE, so both
    // are kept
    mb = rotl(16'h1, out_base);
    mm = rotl(16'h2, out_base);
    if (diff && (fe & mb) != 16'h0) fe = fe | mm;
    if (diff && (fl & mb) != 16'h0) fl = fl | mm;
    if (diff && (fo & mb) != 16'h0) fo = fo | mm;
    if (!eval) begin fe = 16'h0; fl = 16'h0; fo = 16'h0; end
  end

  // ---- control decisions
  wire is_jmp  = op == 3'd0 || op == 3'd6;
  wire is_wait = op == 3'd1;
  wire is_mac  = op == 3'd4 && instr[4];     // v5 stage 3: mput / mget (isa.md 8)
  wire is_blk  = op == 3'd4 && !instr[4] && instr[5];
  wire is_ain  = op == 3'd2 && autopush;
  wire is_aout = op == 3'd3 && autopull;
  wire is_opc  = op == 3'd3 && dst == 3'd5;
  wire is_mpc  = op == 3'd5 && dst == 3'd5;
  wire is_wake = op == 3'd7 && dst == 3'd5;
  wire is_page = op == 3'd7 && dst == 3'd7;   // v5 1b: `page n` (a NOP in v4)
  assign ctl = is_mac || is_jmp || is_wait || is_blk || is_ain || is_aout || is_opc || is_mpc || is_wake ||
               is_page;
  assign is_skip  = op == 3'd7 && dst == 3'd6;
  assign shift_op = op == 3'd2 || op == 3'd3 || op == 3'd4 ||
                    (op == 3'd5 && (dst == 3'd6 || dst == 3'd7));
  assign env_wake = is_wake && (instr[3:0] == 4'd4 || instr[3:0] == 4'd5 ||
                                instr[3:0] == 4'd6 || instr[3] == 1'b1);
  assign cond_jmp = is_jmp && dst != 3'd0;
  assign pc_write = is_opc || is_mpc;

  wire tx_empty = tx_count == 3'd0;
  wire rx_full  = rx_count == 3'd4;
  wire [15:0] pins_rot = rotr(pin_in, in_base);

  // a condition code (isa.md 2.5): the value it reads
  function cond5(input [3:0] c);
    case (c)
      4'd0: cond5 = x < y;
      4'd1: cond5 = x == y;
      4'd2: cond5 = x[15];
      4'd3: cond5 = x[0];
      4'd4: cond5 = !tx_empty;
      4'd5: cond5 = rx_full;
      4'd6: cond5 = pin_in[jmp_pin];
      4'd7: cond5 = osr_cnt >= pull_th;
      default: cond5 = flags[c[2:0]];
    endcase
  endfunction
  // the environment's part of it: pins, flags and FIFO levels
  function cenv(input [3:0] c);
    case (c)
      4'd4: cenv = !tx_empty;
      4'd5: cenv = rx_full;
      4'd6: cenv = pin_in[jmp_pin];
      default: cenv = c[3] ? flags[c[2:0]] : 1'b0;
    endcase
  endfunction

  assign skip_cond = cond5(instr[3:0]) ^ instr[4];

  reg        jc;      // JMP condition (isa.md, JMP conditions)
  reg        own;     // the value a WAIT tests (pin or flag)
  reg [15:0] src, v;
  reg [31:0] wide;
  reg [5:0]  tgt;     // OUT PC / MOV PC target
  reg [5:0]  sum;
  reg        own_done, push_th_ok, pull_th_ok, reads_rx, reads_tx;
  always @(*) begin
    case (dst)
      3'd0: jc = 1'b1;
      3'd1: jc = x == 16'h0;
      3'd2: jc = x != 16'h0;
      3'd3: jc = y == 16'h0;
      3'd4: jc = y != 16'h0;
      3'd5: jc = x != y;
      3'd6: jc = pin_in[jmp_pin];
      default: jc = osr_cnt < pull_th;
    endcase
    case (instr[6:5])
      2'd0: own = pin_in[instr[3:0]];
      2'd1: own = pins_rot[instr[3:0]];
      2'd2: own = flags[instr[2:0]];
      default: own = pins_rot[{1'b0, instr[2:0]}];   // edge: the pin's level
    endcase
    // OUT PC: the bits shifted out
    src = (autopull && osr_cnt >= pull_th) ? tx_head : osr;
    wide = out_right ? {16'h0, src & nmask(n)} : ({16'h0, src} << n) >> 16;
    // MOV PC: the source, after the op
    case (instr[2:0])
      3'd0: v = pins_rot;
      3'd1: v = x;
      3'd2: v = y;
      3'd3: v = 16'h0;
      3'd4: v = shiftcfg[15] ? bitrev(~crc) : crc;   // v5 S2: CRC_FCS
      3'd5: v = time_cnt;
      3'd6: v = isr;
      default: v = osr;
    endcase
    if (instr[4:3] == 2'd1) v = ~v;
    else if (instr[4:3] == 2'd2) v = bitrev(v);
    tgt = is_opc ? wide[5:0] : v[5:0];
    sum = {1'b0, isr_cnt} + {1'b0, n};
    if (sum > 6'd16) sum = 6'd16;

    // the WAIT's own condition (isa.md, WAIT sources), before WAKE
    case (instr[6:5])
      2'd0, 2'd1, 2'd2: own_done = own == instr[7];
      default: own_done = armed && edge_sel[3:0] == instr[3:0] &&
                          (instr[3] ? own != edge_lvl : (edge_sel[4] == instr[7] && own == instr[7]));
    endcase
    // the threshold tests in front of a FIFO access, and whether the
    // FIFO level is then read
    push_th_ok = is_ain ? (sum >= {1'b0, push_th}) : (isr_cnt >= push_th);
    pull_th_ok = osr_cnt >= pull_th;
    reads_rx   = (is_blk && !instr[7] && (!instr[6] || push_th_ok)) || (is_ain && push_th_ok);
    reads_tx   = (is_blk && instr[7] && (!instr[6] || pull_th_ok)) || (is_aout && pull_th_ok);

    // theorem P: everything the decision reads
    dec = 32'h0;
    if (eval && ctl) begin
      dec[31] = cancel;                         // is it cancelled by a SKIP?
      if (!cancel) begin
        if (is_jmp) dec[0] = jc;
        if (is_wait) begin
          dec[1] = own;
          if (wake[5] && !own_done) dec[2] = cond5(wake[3:0]);   // the armed WAKE condition
        end
        // a FIFO access: whether it finds the FIFO full (empty) on a tick
        // where its count test lets it look, i.e. whether it stalls. The
        // count test itself need not agree: if it differs, this forces the
        // copy that looks to find room, and neither copy stalls
        if (reads_rx) dec[3] = rx_full;
        if (reads_tx) dec[4] = tx_empty;
        // v5 stage 3: an mput/mget waits while the MAC it owns is busy
        if (is_mac) dec[5] = cop_ready;
        // the target, unless autopull stalls the OUT PC first
        if (pc_write && !(reads_tx && tx_empty)) dec[12:7] = tgt;
      end
    end

    // theorem C: only the environment (pins, flags, FIFO levels)
    env = 8'h0;
    if (eval && !cancel) begin
      if (is_wait) begin
        env[1] = own;
        if (wake[5] && !own_done) env[2] = cenv(wake[3:0]);
      end
      if (reads_rx) env[3] = rx_full;
      if (reads_tx) env[4] = tx_empty;
    end
  end
endmodule
