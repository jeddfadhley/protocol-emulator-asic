/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// sw/pemu/oblivious.py, one instruction word at a time (step B4).
//
// This is a transcription of the Python, written from oblivious.py and NOT
// from rule.vh. It is the bridge between the two:
//   - enumerate.py checks it against the real oblivious.py on every point
//     of its domain (every word, taint set, CRC setting and pin map);
//   - miter.v proves by SAT that rule.vh's verdict is a fixed function of
//     its outputs, for every value of every rule.vh input.
// Line references are to sw/pemu/oblivious.py.
//
// Inputs
//   w                 the word
//   tx ty tcrc tisr   the taint set T: oblivious.taint()'s result is
//                     T + {osr, data}
//   ci co             cfg.crc_in, cfg.crc_out
//   ib ob             cfg.in_base, cfg.out_base
//   oc                cfg.out_count as the register holds it (0 means 16)
//   diff              cfg.diff
// Outputs
//   closed   taint() adds nothing to T + {osr, data} for this word (l. 59-86)
//   flag     data_decisions() flags this word for a reason other than a
//            wait (l. 126-156): a jump, skip, wake, out pc, mov pc or mput
//   mac      the word is a MAC command (op 4, bit 4): mput or mget
//   is_wait  a wait on a pin, a GPIO or an edge, not a flag (l. 135)
//   wreads   the pin that wait reads, one-hot, with cfg.line_en False
//            (l. 136-142)
//   fed      the pins fed_back() records for this word (l. 94-109)
module obl_word (
    input  wire [15:0] w,
    input  wire        tx,
    input  wire        ty,
    input  wire        tcrc,
    input  wire        tisr,
    input  wire        ci,
    input  wire        co,
    input  wire [3:0]  ib,
    input  wire [3:0]  ob,
    input  wire [3:0]  oc,
    input  wire        diff,
    output reg         closed,
    output reg         flag,
    output wire        mac,
    output wire        is_wait,
    output reg  [15:0] wreads,
    output reg  [15:0] fed
);
  wire [2:0] op  = w[15:13];           // w >> 13
  wire [2:0] dst = w[7:5];             // (w >> 5) & 7, called f in data_decisions
  wire [2:0] src = w[2:0];             // w & 7
  wire       n1  = (w[3:0] == 4'd1);   // n = (w & 15) or 16; n == 1

  // MOV_SRC[s] in t, with t = T + {osr, data} (l. 49)
  function in_t(input [2:0] s);
    case (s)
      3'd0: in_t = 1'b1;    // DATA
      3'd1: in_t = tx;      // X
      3'd2: in_t = ty;      // Y
      3'd3: in_t = 1'b0;    // None
      3'd4: in_t = tcrc;    // CRC
      3'd5: in_t = 1'b1;    // DATA
      3'd6: in_t = tisr;    // ISR
      default: in_t = 1'b1; // OSR
    endcase
  endfunction

  // ---- taint(), the body of the loop over words (l. 60-83): the set `new`
  reg nx, ny, ncrc, nisr;   // new contains X, Y, CRC, ISR (OSR is always in t)
  reg [1:0] mop;
  reg       d_x, d_y, d_crc, d_isr, d_osr, d_any, s_hit;
  always @(*) begin
    nx = 0; ny = 0; ncrc = 0; nisr = 0;
    mop = w[4:3];
    d_x = 0; d_y = 0; d_crc = 0; d_isr = 0; d_osr = 0; d_any = 0; s_hit = 0;
    if (op == 3'd2) begin                               // OP_IN
      if (in_t(dst)) begin                              // IN_SRC[dst] in t
        nisr = 1;
        if (ci && n1) ncrc = 1;
      end
    end else if (op == 3'd3) begin                      // OP_OUT
      if (dst == 3'd1) nx = 1;
      if (dst == 3'd2) ny = 1;
      if (dst == 3'd6) nisr = 1;
      if (co && n1) ncrc = 1;
    end else if (op == 3'd4 && w[4] && w[7]) begin      // mget
      case (w[6:5])
        2'd0: nx = 1;
        2'd1: ny = 1;
        2'd2: nisr = 1;
        default: ;                                      // OSR
      endcase
    end else if (op == 3'd5) begin                      // OP_MOV
      d_x = (dst == 3'd1); d_y = (dst == 3'd2); d_crc = (dst == 3'd3);
      d_isr = (dst == 3'd6); d_osr = (dst == 3'd7);
      d_any = d_x | d_y | d_crc | d_isr | d_osr;
      // srcs & t
      if (mop == 2'd3 && d_crc)
        s_hit = tcrc;                                   // srcs = {CRC}
      else if (mop == 2'd3 && (d_x || d_y))
        s_hit = in_t(src) || (d_x ? tx : ty);           // srcs = {MOV_SRC[src], d}
      else
        s_hit = in_t(src);                              // srcs = {MOV_SRC[src]}
      if (d_any && s_hit) begin
        nx = d_x; ny = d_y; ncrc = d_crc; nisr = d_isr;
      end
    end
    // not new <= t
    closed = !((nx && !tx) || (ny && !ty) || (ncrc && !tcrc) || (nisr && !tisr));
  end

  // ---- data_decisions(), every branch but the wait (l. 125-156)
  reg [3:0] sel;
  always @(*) begin
    flag = 0;
    sel = w[3:0];
    if (op == 3'd0 || op == 3'd6) begin                 // jmp
      case (dst)
        3'd1, 3'd2: flag = tx;
        3'd3, 3'd4: flag = ty;
        3'd5:       flag = tx || ty;
        3'd6:       flag = 1'b1;                        // DATA
        default:    flag = 1'b0;
      endcase
    end else if (op == 3'd7 && (dst == 3'd5 || dst == 3'd6)) begin   // wake, skip
      case (sel)
        4'd0, 4'd1: flag = tx || ty;
        4'd2, 4'd3: flag = tx;
        4'd6:       flag = 1'b1;
        default:    flag = 1'b0;
      endcase
    end else if (op == 3'd1) begin                      // OP_WAIT: see is_wait
      flag = 1'b0;
    end else if (op == 3'd3 && dst == 3'd5) begin       // out pc
      flag = 1'b1;
    end else if (op == 3'd5 && dst == 3'd5) begin       // mov pc
      flag = in_t(src);
    end else if (op == 3'd4 && w[4] && !w[7] &&
                 (w[3:0] == 4'd3 || w[3:0] == 4'd4 || w[3:0] == 4'd5 || w[3:0] == 4'd13)) begin
      case (w[6:5])                                     // [X, Y, None, ISR]
        2'd0: flag = tx;
        2'd1: flag = ty;
        2'd2: flag = 1'b0;
        default: flag = tisr;
      endcase
    end
  end

  assign mac     = (op == 3'd4) && w[4];
  assign is_wait = (op == 3'd1) && (dst[1:0] != 2'd2);

  // ---- the wait's pin (l. 136-142), line_en False
  reg [3:0] rp;
  always @(*) begin
    case (dst[1:0])
      2'd0:    rp = w[3:0];                    // gpio: idx
      2'd1:    rp = ib + w[3:0];               // pin: (ib + idx) % 16
      default: rp = ib + {1'b0, w[2:0]};       // edge: (ib + (idx & 7)) % 16
    endcase
    wreads = is_wait ? (16'h0001 << rp) : 16'h0000;
  end

  // ---- fed_back() for this word (l. 95-109)
  reg [4:0] n;
  reg       wr;
  integer   i;
  always @(*) begin
    wr = 0; n = 0; fed = 16'h0000; i = 0;
    if (op == 3'd3 && (dst == 3'd0 || dst == 3'd4)) begin
      wr = 1; n = (w[3:0] == 4'd0) ? 5'd16 : {1'b0, w[3:0]};
    end else if (op == 3'd5 && (dst == 3'd0 || dst == 3'd4) && in_t(src)) begin
      wr = 1; n = (oc == 4'd0) ? 5'd16 : {1'b0, oc};
    end
    if (wr) begin
      for (i = 0; i < 16; i = i + 1)
        if (i < n) fed = fed | (16'h0001 << ((ob + i) & 15));
      if (diff) fed = fed | (16'h0001 << ((ob + 1) & 15));
    end
  end
endmodule
