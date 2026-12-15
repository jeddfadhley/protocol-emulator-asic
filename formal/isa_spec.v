/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The instruction set as docs/isa.md states it, for one engine, one tick.
//
// Written from the document (sections 1, 2.1-2.5, 3, register map), not
// from src/pe_engine.v or sw/pemu/model.py. It is a pure function: the
// engine's state before a tick, the instruction word and the engine's
// inputs in, the state after the tick and the tick's requests out (pin
// writes, flag set/clear, FIFO push/pop, MAC command). formal/isa_check.v
// compares it with the RTL on every tick; formal/isa.sh runs the proof.
//
// Interface boundary: pin_in is the engine's input view (after the
// synchroniser, loopback and line decoder, all in pe_core), flags are the
// shared flags as they were before the clock, and the pin and flag outputs
// are this engine's write requests before the arbitration between engines
// and the host (section 3, "Pin writes"; pe_core).
//
// Edge waits and the wait timeout depend on history. The document defines
// them by what happened earlier in the same WAIT, so the checker keeps that
// history in ghost registers of its own (obs_*, to_cnt) and passes it here.
//
// SPEC_MUT selects a deliberate error (formal/isa.sh, checks that must fail).
module isa_spec (
    input  wire        eval,      // a tick with the delay counter at 0
    input  wire        dtick,     // a tick with the delay counter non-zero
    input  wire [15:0] instr,

    // configuration (engine block offsets 0x1-0x7, extension 0x7)
    input  wire [15:0] prog, pinmap, pincfg, shiftcfg, timeout, crcpoly, crcpoly_x,
    input  wire [14:0] trap,

    // architectural state (section 2 table)
    input  wire [15:0] x, y, isr, osr, crc, crc_x, time_cnt,
    input  wire [4:0]  isr_cnt, osr_cnt, delay,
    input  wire [8:0]  pc,
    input  wire [3:0]  page,      // [3] armed, [2:0] page
    input  wire [5:0]  wake,      // [5] armed, [4:0] condition
    input  wire        annul, stalled, timed_out, rx_ovf,
    input  wire [15:0] to_cnt,    // stalled evaluations so far (2.2), ghost
    input  wire        obs_v,     // edge-wait observation (3, WAIT sources), ghost
    input  wire [4:0]  obs_key,
    input  wire        obs_lvl0, obs_np,

    // environment
    input  wire [15:0] pin_in,
    input  wire [7:0]  flags,
    input  wire [2:0]  tx_count, rx_count,
    input  wire [15:0] tx_head,
    input  wire        cop_ready,
    input  wire [15:0] cop_q,

    // state after the tick
    output reg  [15:0] n_x, n_y, n_isr, n_osr, n_crc, n_crc_x, n_time, n_to_cnt,
    output reg  [4:0]  n_isr_cnt, n_osr_cnt, n_delay,
    output reg  [8:0]  n_pc,
    output reg  [3:0]  n_page,
    output reg  [5:0]  n_wake,
    output reg         n_annul, n_stalled, n_timed_out, n_rx_ovf,
    output reg         n_obs_v,
    output reg  [4:0]  n_obs_key,
    output reg         n_obs_lvl0, n_obs_np,
    output reg         s_done, s_trap,

    // requests made by the tick
    output reg  [15:0] w_out_mask, w_out_val, w_late, w_oe_mask, w_oe_val,
    output reg  [7:0]  w_flag_set, w_flag_clr,
    output reg         w_rx_push, w_tx_pop, w_cop_we,
    output reg  [15:0] w_rx_data, w_cop_wdata,
    output reg  [3:0]  w_cop_idx
);

  // ---- helpers ---------------------------------------------------------

  // "Writing n bits at base b sets pin (b + k) mod 16 to bit k" (3, Pin writes)
  // (pin j takes bit (j - b) mod 16)
  function [15:0] at_base(input [15:0] v, input [3:0] b);
    integer j;
    begin
      for (j = 0; j < 16; j = j + 1) at_base[j] = v[(j + 16 - b) % 16];
    end
  endfunction

  function [15:0] low_bits(input [4:0] n);  // n = 0..16
    integer k;
    begin
      for (k = 0; k < 16; k = k + 1) low_bits[k] = (k < n);
    end
  endfunction

  function [15:0] reverse(input [15:0] v);
    integer k;
    begin
      for (k = 0; k < 16; k = k + 1) reverse[k] = v[15 - k];
    end
  endfunction

  // "Bit counts written n are encoded in [3:0], with 0 meaning 16" (3);
  // "A threshold field of 0 means 16" (2.4)
  function [4:0] count16(input [3:0] f);
    count16 = (f == 0) ? 5'd16 : {1'b0, f};
  endfunction

  function [4:0] sat16(input [5:0] v);
    sat16 = (v > 16) ? 5'd16 : v[4:0];
  endfunction

  // ---- configuration fields (register map) -----------------------------

  wire [5:0] origin_unused = {prog[3:0], 2'b00};
  wire [8:0] wrap_bottom = {trap[14:12], prog[9:4]};
  wire [8:0] wrap_top    = {trap[11:9],  prog[15:10]};
  wire [8:0] trap_pc     = trap[8:0];
  wire [3:0] out_base  = pinmap[3:0];
  wire [3:0] set_base  = pinmap[7:4];
  wire [3:0] side_base = pinmap[11:8];
  wire [3:0] in_base   = pinmap[15:12];
  wire [4:0] out_count = count16(pincfg[3:0]);
  wire [4:0] set_count = (pincfg[6:4] > 5) ? 5'd5 : {2'b0, pincfg[6:4]};  // "6 and 7 act as 5"
  wire [1:0] side_count = pincfg[8:7];
  wire       side_pindir = pincfg[9];
  wire       diff        = pincfg[10];
  wire [3:0] jmp_pin     = pincfg[15:12];
  wire       in_right  = shiftcfg[0];
  wire       out_right = shiftcfg[1];
  wire       autopush  = shiftcfg[2];
  wire       autopull  = shiftcfg[3];
  wire [4:0] push_thresh = count16(shiftcfg[7:4]);
  wire [4:0] pull_thresh = count16(shiftcfg[11:8]);
  wire       crc_in  = shiftcfg[12];
  wire       crc_out = shiftcfg[13];
  wire       crc32   = shiftcfg[14];
  wire       crc_fcs = shiftcfg[15];

  // ---- instruction fields (3) ------------------------------------------

  wire [2:0] opc  = instr[15:13];
  wire [4:0] sdf  = instr[12:8];
  // "The top SIDE_COUNT bits of [12:8] are the side-set value. The rest are the delay."
  wire [4:0] side_value = (side_count == 0) ? 5'd0 :
                          (side_count == 1) ? {4'd0, sdf[4]} :
                          (side_count == 2) ? {3'd0, sdf[4:3]} : {2'd0, sdf[4:2]};
  wire [4:0] delay_field = (side_count == 0) ? sdf :
                           (side_count == 1) ? {1'b0, sdf[3:0]} :
                           (side_count == 2) ? {2'b0, sdf[2:0]} : {3'b0, sdf[1:0]};
  wire [2:0] f_hi = instr[7:5];      // JMP cond, IN src, OUT/MOV/SET dst
  wire [4:0] imm  = instr[4:0];
  wire [4:0] nbit = count16(instr[3:0]);

  // input pins rotated right by IN_BASE: bit k is pin (IN_BASE + k) mod 16
  reg [15:0] pins_view;
  integer q;
  always @(*) for (q = 0; q < 16; q = q + 1) pins_view[q] = pin_in[(in_base + q) % 16];

  // Sources (IN [7:5], MOV [2:0])
  function [15:0] src(input [2:0] s);
    case (s)
      3'd0: src = pins_view;
      3'd1: src = x;
      3'd2: src = y;
      3'd3: src = 16'h0;
      3'd4: src = crc_fcs ? reverse(~crc) : crc;
      3'd5: src = time_cnt;
      3'd6: src = isr;
      default: src = osr;
    endcase
  endfunction

  // Conditions for SKIP and WAKE (2.5)
  function cond5(input [4:0] c);
    reg r;
    begin
      case (c[3:0])
        4'd0: r = x < y;
        4'd1: r = x == y;
        4'd2: r = x[15];
        4'd3: r = x[0];
        4'd4: r = tx_count != 0;
        4'd5: r = rx_count == 4;
        4'd6: r = pin_in[jmp_pin];
        4'd7: r = osr_cnt >= pull_thresh;
        default: r = flags[c[2:0]];
      endcase
      cond5 = r ^ c[4];
    end
  endfunction

  // CRC step (2.3): 16-bit rule, or the 32-bit rule with SHIFT.CRC32
  // returns {V, H} after feeding bit b
  function [31:0] crc_feed(input b);
    reg fb;
    begin
      fb = crc[15] ^ b;
`ifdef SPEC_MUT_CRC
      fb = crc[15];
`endif
      if (crc32)
        crc_feed = {{crc[14:0], crc_x[15]} ^ (fb ? crcpoly : 16'h0),
                    {crc_x[14:0], 1'b0}    ^ (fb ? crcpoly_x : 16'h0)};
      else
        crc_feed = {{crc[14:0], 1'b0} ^ (fb ? crcpoly : 16'h0), crc_x};
    end
  endfunction

  // ---- one tick --------------------------------------------------------

  reg [15:0] v, isr_sh, osr_src, out_bits, osr_sh;
  reg [5:0]  sum;
  reg [4:0]  cnt_after;
  reg        jumps, refill, p, own, cc_skip;
  reg [8:0]  target;
  reg [15:0] iv_mask, iv_val, id_mask, id_val, i_late, s_mask, s_val;
  reg [2:0]  jpg;
  reg [15:0] g_iv_mask, g_id_mask, g_late;
  reg [3:0]  ob1;
  reg        fresh;

  always @(*) begin
    // nothing changes unless the tick says so
    n_x = x; n_y = y; n_isr = isr; n_osr = osr; n_crc = crc; n_crc_x = crc_x;
    n_time = time_cnt; n_to_cnt = to_cnt; n_isr_cnt = isr_cnt; n_osr_cnt = osr_cnt;
    n_delay = delay; n_pc = pc; n_page = page; n_wake = wake; n_annul = annul;
    n_stalled = stalled; n_timed_out = timed_out; n_rx_ovf = rx_ovf;
    n_obs_v = obs_v; n_obs_key = obs_key; n_obs_lvl0 = obs_lvl0; n_obs_np = obs_np;
    s_done = 1'b0; s_trap = 1'b0;
    w_flag_set = 8'h0; w_flag_clr = 8'h0;
    w_rx_push = 1'b0; w_tx_pop = 1'b0; w_cop_we = 1'b0;
    w_rx_data = 16'h0; w_cop_wdata = 16'h0; w_cop_idx = 4'h0;
    iv_mask = 16'h0; iv_val = 16'h0; id_mask = 16'h0; id_val = 16'h0; i_late = 16'h0;
    jumps = 1'b0; target = 9'd0; cc_skip = 1'b0; p = 1'b0; own = 1'b0; fresh = 1'b0;
    v = 16'h0; isr_sh = 16'h0; osr_src = 16'h0; out_bits = 16'h0; osr_sh = 16'h0;
    sum = 6'd0; cnt_after = 5'd0; refill = 1'b0;
    jpg = page[3] ? page[2:0] : pc[8:6];  // "page n" moves the next jump (3)

    // 2.1: "TIME increments on every tick"
    if (eval || dtick) n_time = time_cnt + 16'd1;

    // 2.1 step 1: a delay tick decrements the counter; nothing else happens
    // (and "a delay tick clears STALLED")
    if (dtick) begin
      n_delay = delay - 5'd1;
      n_stalled = 1'b0;
`ifdef SPEC_MUT_DELAY
      n_delay = delay;
`endif
    end

    if (eval) begin
      s_done = 1'b1;
      if (!annul) begin
        case (opc)
          // ---- JMP
          3'd0, 3'd6: begin
            case (f_hi)
              3'd0: jumps = 1'b1;
              3'd1: jumps = x == 0;
              3'd2: jumps = x != 0;
              3'd3: jumps = y == 0;
              3'd4: jumps = y != 0;
              3'd5: jumps = x != y;
              3'd6: jumps = pin_in[jmp_pin];
              default: jumps = osr_cnt < pull_thresh;
            endcase
            // "X is decremented either way"
            if (f_hi == 3'd2) n_x = x - 16'd1;
            if (f_hi == 3'd4) n_y = y - 16'd1;
`ifdef SPEC_MUT_XDEC
            if (f_hi == 3'd2 && !jumps) n_x = x;
`endif
            target = {jpg, opc == 3'd6, instr[4:0]};
          end

          // ---- WAIT
          3'd1: begin
            case (instr[6:5])
              2'd0: own = pin_in[instr[3:0]] == instr[7];
              2'd1: own = pins_view[instr[3:0]] == instr[7];
              2'd2: own = flags[instr[2:0]] == instr[7];
              default: begin
                p = pins_view[{1'b0, instr[2:0]}];
                // the same WAIT: same pin, mode and (directed) polarity
                fresh = !(obs_v && obs_key == {instr[3], instr[3] ? 1'b0 : instr[7], instr[2:0]});
                if (instr[3]) own = !fresh && p != obs_lvl0;          // any edge
                else          own = !fresh && obs_np && p == instr[7]; // directed
              end
            endcase
            s_done = own || (wake[5] && cond5(wake[4:0]));
`ifdef SPEC_MUT_WAKE
            s_done = own;
`endif
            // a flag wait with pol = 1 clears its flag when it is the reason
            if (instr[6:5] == 2'd2 && instr[7] && own) w_flag_clr[instr[2:0]] = 1'b1;
            // 2.2: trap on an evaluation that does not complete with the
            // counter equal to TIMEOUT
            s_trap = !s_done && instr[4] && to_cnt == timeout;
            // edge-wait history: a stalled edge WAIT records what it saw
            if (instr[6:5] == 2'd3 && !s_done && !s_trap) begin
              n_obs_v = 1'b1;
              n_obs_key = {instr[3], instr[3] ? 1'b0 : instr[7], instr[2:0]};
              n_obs_lvl0 = fresh ? p : obs_lvl0;
              n_obs_np = (!fresh && obs_np) || p != instr[7];
            end
          end

          // ---- IN (2.4)
          3'd2: begin
            v = src(f_hi) & low_bits(nbit);
            if (in_right) isr_sh = (nbit == 16) ? v : ((isr >> nbit) | (v << (16 - nbit)));
            else          isr_sh = (nbit == 16) ? v : ((isr << nbit) | v);
`ifdef SPEC_MUT_IN
            isr_sh = (isr << nbit) | v;
            if (in_right) isr_sh = (isr >> nbit) | (v << (16 - nbit)) | 16'h1;
`endif
            cnt_after = sat16({1'b0, isr_cnt} + {1'b0, nbit});
            if (autopush && cnt_after >= push_thresh) begin
              if (rx_count == 4) s_done = 1'b0;  // "If the RX FIFO is full, the IN stalls"
              else begin
                w_rx_push = 1'b1; w_rx_data = isr_sh;
                n_isr = 16'h0; n_isr_cnt = 5'd0;
              end
            end else begin
              n_isr = isr_sh; n_isr_cnt = cnt_after;
            end
            if (s_done && crc_in && nbit == 1) begin
              {n_crc, n_crc_x} = crc_feed(v[0]);
            end
          end

          // ---- OUT (2.4)
          3'd3: begin
            refill = autopull && osr_cnt >= pull_thresh;
            if (refill && tx_count == 0) s_done = 1'b0;  // "If the FIFO is empty, the OUT stalls"
            else begin
              osr_src = refill ? tx_head : osr;
              w_tx_pop = refill;
              // n bits taken from bit 15 (shift left) or bit 0 (OUT_RIGHT)
              if (out_right) begin
                out_bits = osr_src & low_bits(nbit);
                osr_sh = (nbit == 16) ? 16'h0 : osr_src >> nbit;
              end else begin
                out_bits = (nbit == 16) ? osr_src : osr_src >> (16 - nbit);
                osr_sh = (nbit == 16) ? 16'h0 : osr_src << nbit;
              end
              n_osr = osr_sh;
              n_osr_cnt = sat16({1'b0, refill ? 5'd0 : osr_cnt} + {1'b0, nbit});
              case (f_hi)
                3'd0: begin iv_mask = at_base(low_bits(nbit), out_base); iv_val = at_base(out_bits, out_base); end
                3'd1: n_x = out_bits;
                3'd2: n_y = out_bits;
                3'd4: begin id_mask = at_base(low_bits(nbit), out_base); id_val = at_base(out_bits, out_base); end
                3'd5: begin jumps = 1'b1; target = {jpg, out_bits[5:0]}; end
                3'd6: begin n_isr = out_bits; n_isr_cnt = nbit; end
                default: ;  // 3 NULL, 7 discards
              endcase
              if (crc_out && nbit == 1) begin
                {n_crc, n_crc_x} = crc_feed(out_bits[0]);
              end
            end
          end

          // ---- PUSH / PULL, MPUT / MGET (3, PUSH / PULL)
          3'd4: begin
            if (instr[4]) begin
              s_done = cop_ready;
              w_cop_idx = instr[3:0];
              if (!instr[7]) begin
                w_cop_we = cop_ready;
                case (instr[6:5])
                  2'd0: w_cop_wdata = x;
                  2'd1: w_cop_wdata = y;
                  2'd2: w_cop_wdata = time_cnt;
                  default: w_cop_wdata = isr;
                endcase
              end else if (cop_ready) begin
                case (instr[6:5])
                  2'd0: n_x = cop_q;
                  2'd1: n_y = cop_q;
                  2'd2: begin n_isr = cop_q; n_isr_cnt = 5'd16; end
                  default: begin n_osr = cop_q; n_osr_cnt = 5'd0; end
                endcase
              end
            end else if (!instr[7]) begin  // PUSH
              if (instr[6] && isr_cnt < push_thresh) ;  // if-full, not full
              else if (rx_count == 4) begin
                if (instr[5]) s_done = 1'b0;
                else begin n_isr = 16'h0; n_isr_cnt = 5'd0; n_rx_ovf = 1'b1; end
              end else begin
                w_rx_push = 1'b1; w_rx_data = isr;
                n_isr = 16'h0; n_isr_cnt = 5'd0;
              end
            end else begin                 // PULL
              if (instr[6] && osr_cnt < pull_thresh) ;  // if-empty, not empty
              else if (tx_count == 0) begin
                if (instr[5]) s_done = 1'b0;
                else begin n_osr = x; n_osr_cnt = 5'd0; end
              end else begin
                n_osr = tx_head; n_osr_cnt = 5'd0; w_tx_pop = 1'b1;
              end
            end
          end

          // ---- MOV (3, MOV destinations and ops)
          3'd5: begin
            v = src(instr[2:0]);
            if (instr[4:3] == 2'd1) v = ~v;
            if (instr[4:3] == 2'd2) v = reverse(v);
            case (f_hi)
              3'd0: begin
                iv_mask = at_base(low_bits(out_count), out_base);
                iv_val = at_base(v, out_base) & iv_mask;
                if (instr[4:3] == 2'd3) i_late = iv_mask;
              end
              3'd1: n_x = (instr[4:3] == 2'd3) ? x + v : v;
              3'd2: n_y = (instr[4:3] == 2'd3) ? y + v : v;
              3'd3: if (instr[4:3] == 2'd3) begin n_crc = crc_x; n_crc_x = crc; end
                    else n_crc = v;
              3'd4: begin
                id_mask = at_base(low_bits(out_count), out_base);
                id_val = at_base(v, out_base) & id_mask;
              end
              3'd5: begin jumps = 1'b1; target = {jpg, v[5:0]}; end
              3'd6: begin n_isr = v; n_isr_cnt = 5'd0; end
              default: begin n_osr = v; n_osr_cnt = 5'd0; end
            endcase
          end

          // ---- SET (3, SET destinations)
          default: begin
            case (f_hi)
              3'd0: begin
                iv_mask = at_base(low_bits(set_count), set_base);
                iv_val = at_base({11'd0, imm}, set_base) & iv_mask;
              end
              3'd1: n_x = {11'd0, imm};
              3'd2: n_y = {11'd0, imm};
              3'd3: if (imm[4]) w_flag_clr[imm[2:0]] = 1'b1; else w_flag_set[imm[2:0]] = 1'b1;
              3'd4: begin
                id_mask = at_base(low_bits(set_count), set_base);
                id_val = at_base({11'd0, imm}, set_base) & id_mask;
              end
              3'd6: cc_skip = cond5(imm);
              default: ;  // 5 WAKE, 7 PAGE: armed at completion below
            endcase
          end
        endcase
      end

      // an evaluation that is not a stalled edge WAIT ends the observation
      if (!(!annul && opc == 3'd1 && instr[6:5] == 2'd3 && !s_done && !s_trap))
        n_obs_v = 1'b0;

      if (s_done) begin
        // 2.1: "Next PC: if the instruction does not jump and PC == WRAP_TOP,
        // the next PC is WRAP_BOTTOM. Otherwise it is PC + 1 (mod 512)"
        n_pc = jumps ? target : (pc == wrap_top) ? wrap_bottom : pc + 9'd1;
`ifdef SPEC_MUT_WRAP
        n_pc = jumps ? target : pc + 9'd1;
`endif
`ifdef SPEC_MUT_PAGE
        if (jumps) n_pc = {pc[8:6], target[5:0]};
`endif
        n_delay = delay_field;
        n_to_cnt = 16'h0;
        n_stalled = 1'b0;
        // WAKE and PAGE arm for the next instruction only; any completion
        // (including a cancelled one) disarms what was armed before
        n_wake = (!annul && opc == 3'd7 && f_hi == 3'd5) ? {1'b1, imm} : 6'd0;
        n_page = (!annul && opc == 3'd7 && f_hi == 3'd7) ? {1'b1, imm[2:0]} : 4'd0;
        n_annul = cc_skip;
      end else if (s_trap) begin
        // 2.2: PC = TRAP[8:0], no delay, TIMED_OUT set; drops WAKE and page;
        // 2.1: "A trap tick reads as stalled"
        n_pc = trap_pc;
        n_delay = 5'd0;
        n_to_cnt = 16'h0;
        n_timed_out = 1'b1;
        n_stalled = 1'b1;
        n_wake = 6'd0;
        n_page = 4'd0;
        n_annul = 1'b0;
      end else begin
        // a stall: the instruction runs again; nothing but the counters
        n_to_cnt = to_cnt + 16'd1;
        n_stalled = 1'b1;
      end
    end
  end

  // ---- pin requests (section 1, 3 "Pin writes") ------------------------

  always @(*) begin
    // instruction writes happen only when the instruction completes
    // ("A stalled tick changes nothing except the side-set pins")
    g_iv_mask = (eval && s_done) ? iv_mask : 16'h0;
    g_id_mask = (eval && s_done) ? id_mask : 16'h0;
    g_late    = (eval && s_done) ? i_late  : 16'h0;
    // side-set: every evaluation, including stalled and cancelled ones;
    // never on delay ticks
    s_mask = eval ? at_base(low_bits({3'b0, side_count}), side_base) : 16'h0;
`ifdef SPEC_MUT_SIDE
    s_mask = (eval || dtick) ? at_base(low_bits({3'b0, side_count}), side_base) : 16'h0;
`endif
    s_val  = at_base({11'd0, side_value}, side_base);
    // side-set wins over the instruction's own write; side-set is never late
    if (side_pindir) begin
      w_out_mask = g_iv_mask;
      w_out_val  = (iv_val & g_iv_mask);
      w_late     = g_late;
      w_oe_mask  = g_id_mask | s_mask;
      w_oe_val   = ((id_val & g_id_mask) & ~s_mask) | (s_val & s_mask);
    end else begin
      w_out_mask = g_iv_mask | s_mask;
      w_out_val  = ((iv_val & g_iv_mask) & ~s_mask) | (s_val & s_mask);
      w_late     = g_late & ~s_mask;
      w_oe_mask  = g_id_mask;
      w_oe_val   = (id_val & g_id_mask);
    end
    // DIFF: a write to OUT_BASE is mirrored to OUT_BASE + 1, inverted value,
    // same direction, same late flag, replacing other writes to that pin
    ob1 = out_base + 4'd1;
    if (diff && w_out_mask[out_base]) begin
      w_out_mask[ob1] = 1'b1;
      w_out_val[ob1]  = ~w_out_val[out_base];
      w_late[ob1]     = w_late[out_base];
`ifdef SPEC_MUT_DIFF
      w_out_val[ob1]  = w_out_val[out_base];
`endif
    end
    if (diff && w_oe_mask[out_base]) begin
      w_oe_mask[ob1] = 1'b1;
      w_oe_val[ob1]  = w_oe_val[out_base];
    end
  end

  wire _unused = &{1'b0, origin_unused};
endmodule
