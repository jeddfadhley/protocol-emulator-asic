/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The shared multiply-accumulate unit (src/pe_mac.v) against docs/isa.md
// section 8, written from the docs before pe_mac's sequencer was read. The
// spec is a reference model of the unit's architectural state (OWNER, EN,
// ACC, A, PA, PB, PW, CFG, RDQ, LGQ) and of each command's effect, BUSY time
// and packet-RAM accesses.
//
// Free on every clock: MAC_CTRL writes, the owner's commands (any index and
// operand, issued only while the unit is idle: mput stalls while BUSY), the
// RAM grant (only when asked: the RAM is shared with the host and the DMA)
// and the RAM read data. Assumed: commands arrive only with EN set (pe_core
// gates them, formal/shared_check.v P6).
//
// THE CLAIM (formal/mac.sh: BMC from reset to depth MAC_DEPTH; BOUNDED, see
// below). On every clock:
//   M1 BUSY: a command with uncontended busy time B (8.3 table) holds BUSY
//      for exactly B clocks plus one for every clock its RAM request waited
//      (8.3 Contention); the unit asks for the RAM only while BUSY;
//   M2 RAM accesses: each granted access is the next one the command makes
//      by the docs (WR: write RAM[PW] <- value; RD: read a; INC: read a,
//      then write the word + 1, 0xFFFF stays; BIAS: read PA, PA + 1; RUN:
//      A then B per term, by the A8/B8 stream rules), and the command makes
//      exactly that many;
//   M3 results: whenever the unit is idle, ACC (MAC_ACC) and every mget
//      result (RES with S and CLAMP8, ACC0-2, RDQ, LGQ, 0 for 6-15) are the
//      spec's, computed from the operands, the words the RAM returned and
//      CFG's UA/UB/A8/B8; OWNER and EN are the spec's (host write, GIVE; the
//      host write wins);
//   M4 a MAC_CTRL write leaves the unit idle the next clock and ignores an
//      mput completed in its clock. (After a write that abandons a running
//      command the docs keep "any partial update"; the values are not
//      checked from then on.)
// Bounded: at depth 10 every command except RUN completes inside the bound
// and is checked (M1-M4). A RUN (EN write, CFG, RUN, then 2n + 3 busy clocks)
// does not finish within 10 clocks, so for RUN only its BUSY clocks and its
// first RAM accesses are checked, not its result. Depth 12 does not finish in
// 150 minutes (the two 17 x 17 multipliers).
module mac_check (
    input wire        clk,
    input wire        rst_n,
    input wire        ctrl_we,
    input wire [15:0] ctrl_wdata,
    input wire        cmd_we,
    input wire [3:0]  cmd_idx,
    input wire [15:0] cmd_data,
    input wire [3:0]  q_idx,
    input wire        ram_gnt,
    input wire [15:0] ram_rdata
);
  wire [1:0]  owner;
  wire        en, busy, ram_req, ram_we;
  wire [15:0] q, ram_wdata;
  wire [39:0] acc_o;
  wire [9:0]  ram_addr;

  pe_mac dut (
      .clk(clk), .rst_n(rst_n), .ctrl_we(ctrl_we), .ctrl_wdata(ctrl_wdata),
      .owner(owner), .en(en), .busy(busy), .cmd_we(cmd_we), .cmd_idx(cmd_idx),
      .cmd_data(cmd_data), .q_idx(q_idx), .q(q), .acc_o(acc_o),
      .ram_req(ram_req), .ram_we(ram_we), .ram_addr(ram_addr), .ram_wdata(ram_wdata),
      .ram_gnt(ram_gnt), .ram_rdata(ram_rdata)
  );

  localparam C_PA = 4'd0, C_PB = 4'd1, C_PW = 4'd2, C_CFG = 4'd3, C_BIAS = 4'd4, C_RUN = 4'd5,
             C_WR = 4'd6, C_INC = 4'd7, C_RD = 4'd8, C_MULA = 4'd9, C_MUL = 4'd10,
             C_MACC = 4'd11, C_LOG = 4'd12, C_GIVE = 4'd13;

  reg f_past = 1'b0;
  always @(posedge clk) f_past <= 1'b1;
  always @(*) begin
    if (!f_past) assume (!rst_n);
    if (busy || !en) assume (!cmd_we);
    if (ram_gnt) assume (ram_req);
  end

  // ---- the spec --------------------------------------------------------

  reg [1:0]  s_owner;
  reg        s_en;
  reg [39:0] s_acc;
  reg [16:0] s_a;
  reg [9:0]  s_pa, s_pb, s_pw, s_cfg;
  reg [15:0] s_rdq, s_lgq;
  reg        poison = 1'b0;    // a running command was abandoned (M4)
  // the command in flight
  reg        j_on;             // a command with B > 0 is running
  reg [3:0]  j_cmd;
  reg [15:0] j_val;
  reg [11:0] j_b, j_clk, j_wait;
  reg [10:0] j_k;              // granted accesses so far
  reg [10:0] j_n;              // accesses it makes
  reg [9:0]  j_pa0, j_pb0;     // stream starts
  reg        j_rd;             // last clock was a granted read...
  reg [10:0] j_rdk;            // ...access number
  reg [15:0] j_w;              // INC: the word read; BIAS: the low word

  wire [4:0] cfg_s = s_cfg[4:0];
  wire cfg_a8 = s_cfg[5], cfg_b8 = s_cfg[6], cfg_clamp = s_cfg[7], cfg_ua = s_cfg[8], cfg_ub = s_cfg[9];

  function [16:0] ext16(input [15:0] v, input u); ext16 = {u ? 1'b0 : v[15], v}; endfunction
  function [16:0] ext8(input [7:0] v, input u);   ext8 = {{9{u ? 1'b0 : v[7]}}, v}; endfunction
  function [39:0] mul17(input [16:0] a, input [16:0] b);
    reg [33:0] p;
    begin
      p = $signed(a) * $signed(b);
      mul17 = {{6{p[33]}}, p};
    end
  endfunction
  function [15:0] lg8(input [15:0] x);
    integer m, i;
    reg [18:0] sh;
    begin
      m = 0;
      for (i = 0; i < 16; i = i + 1) if (x[i]) m = i;
      sh = {x, 3'b000} >> m;   // bits m-1..m-3 (zeros below bit 0) in sh[2:0]
      lg8 = (x == 16'h0) ? 16'h0 : {9'd0, m[3:0], sh[2:0]};
    end
  endfunction
  function [15:0] res(input [39:0] acc, input [4:0] s, input clamp);
    reg [39:0] r;
    begin
      r = $signed(acc) >>> s;
      if (!clamp) res = r[15:0];
      else if (r[39]) res = 16'h0;
      else if (r > 40'd255) res = 16'd255;
      else res = r[15:0];
    end
  endfunction
  function [15:0] spec_q(input [3:0] i);
    case (i)
      4'd0: spec_q = res(s_acc, cfg_s, cfg_clamp);
      4'd1: spec_q = s_acc[15:0];
      4'd2: spec_q = s_acc[31:16];
      4'd3: spec_q = {{8{s_acc[39]}}, s_acc[39:32]};
      4'd4: spec_q = s_rdq;
      4'd5: spec_q = s_lgq;
      default: spec_q = 16'h0;
    endcase
  endfunction

  // busy time (8.3 table) and RAM accesses of a command
  function [11:0] btime(input [3:0] c, input [15:0] v);
    case (c)
      C_BIAS: btime = v[0] ? 12'd1 : 12'd3;
      C_RUN:  btime = {1'b0, v[9:0], 1'b0} + 12'd3;
`ifdef SPEC_MUT_BUSY
      C_WR: btime = 12'd3;
      C_RD, C_MUL, C_MACC: btime = 12'd2;
`else
      C_WR, C_RD, C_MUL, C_MACC: btime = 12'd2;
`endif
      C_INC:  btime = 12'd3;
      C_LOG:  btime = 12'd1;
      default: btime = 12'd0;
    endcase
  endfunction
  function [10:0] naccess(input [3:0] c, input [15:0] v);
    case (c)
      C_BIAS: naccess = v[0] ? 11'd0 : 11'd2;
      C_RUN:  naccess = {v[9:0], 1'b0};
      C_WR, C_RD: naccess = 11'd1;
      C_INC:  naccess = 11'd2;
      default: naccess = 11'd0;
    endcase
  endfunction

  // the next access the running command makes (M2)
  wire [9:0] term = j_k[10:1];
  reg  [9:0] x_addr; reg x_we; reg [15:0] x_wd;
  always @(*) begin
    x_we = 1'b0; x_wd = 16'h0; x_addr = 10'd0;
    case (j_cmd)
      C_WR:   begin x_we = 1'b1; x_addr = s_pw; x_wd = j_val; end
      C_RD:   x_addr = j_val[9:0];
      C_INC:  begin x_addr = j_val[9:0]; x_we = j_k == 11'd1; x_wd = j_w + 16'd1;
`ifndef SPEC_MUT_INC
                    if (j_w == 16'hFFFF) x_wd = j_w;
`endif
                   end
      C_BIAS: x_addr = j_pa0 + {9'd0, j_k[0]};
      C_RUN:  x_addr = j_k[0] ? j_pb0 + (cfg_b8 ? {1'b0, term[9:1]} : term)
                              : j_pa0 + (cfg_a8 ? {1'b0, term[9:1]} : term);
      default: ;
    endcase
  end

  wire accept = rst_n && cmd_we && !ctrl_we;          // an mput the unit takes
  wire waited = ram_req && !ram_gnt;
  wire j_busy = j_on && (j_clk - j_wait) < j_b;       // spec BUSY (M1)
  // a read returns its word in this clock (read granted last clock)
  wire [15:0] rw = ram_rdata;
  wire [9:0]  rterm = j_rdk[10:1];

  always @(posedge clk) begin
    if (!rst_n) begin
      s_owner <= 2'd0; s_en <= 1'b0; s_acc <= 40'd0; s_a <= 17'd0;
      s_pa <= 10'd0; s_pb <= 10'd0; s_pw <= 10'd0; s_cfg <= 10'd0; s_rdq <= 16'd0; s_lgq <= 16'd0;
      j_on <= 1'b0; j_rd <= 1'b0; poison <= 1'b0;
    end else begin
      j_rd <= 1'b0;
      // the running command
      if (j_on) begin
        j_clk <= j_clk + 12'd1;
        if (waited) j_wait <= j_wait + 12'd1;
        if (ram_req && ram_gnt) begin
          j_k <= j_k + 11'd1;
          if (!ram_we) begin j_rd <= 1'b1; j_rdk <= j_k; end
          if (j_cmd == C_WR) s_pw <= s_pw + 10'd1;
        end
        if (!j_busy) j_on <= 1'b0;
      end
      // words returned by reads
      if (j_rd) case (j_cmd)
        C_RD:   s_rdq <= rw;
        C_INC:  j_w <= rw;
        C_BIAS: if (j_rdk == 11'd0) j_w <= rw; else s_acc <= {{8{rw[15]}}, rw, j_w};
        C_RUN:  if (!j_rdk[0]) s_a <= cfg_a8 ? ext8(rterm[0] ? rw[15:8] : rw[7:0], cfg_ua) : ext16(rw, cfg_ua);
                else s_acc <= s_acc + mul17(s_a, cfg_b8 ? ext8(rterm[0] ? rw[15:8] : rw[7:0], cfg_ub) : ext16(rw, cfg_ub));
        default: ;
      endcase
      // a new command
      if (accept) begin
        j_on <= btime(cmd_idx, cmd_data) != 12'd0; j_cmd <= cmd_idx; j_val <= cmd_data;
        j_b <= btime(cmd_idx, cmd_data); j_clk <= 12'd0; j_wait <= 12'd0; j_k <= 11'd0;
        j_n <= naccess(cmd_idx, cmd_data); j_pa0 <= s_pa; j_pb0 <= s_pb;
        case (cmd_idx)
          C_PA: s_pa <= cmd_data[9:0];
          C_PB: s_pb <= cmd_data[9:0];
          C_PW: s_pw <= cmd_data[9:0];
          C_CFG: s_cfg <= cmd_data[9:0];
          C_BIAS: if (cmd_data[0]) s_acc <= 40'd0; else s_pa <= s_pa + 10'd2;
          C_RUN: begin
            s_pa <= s_pa + (cfg_a8 ? {1'b0, cmd_data[9:1]} + {9'd0, cmd_data[0]} : cmd_data[9:0]);
            s_pb <= s_pb + (cfg_b8 ? {1'b0, cmd_data[9:1]} + {9'd0, cmd_data[0]} : cmd_data[9:0]);
          end
          C_MULA: s_a <= ext16(cmd_data, cfg_ua);
          C_MUL:  s_acc <= mul17(s_a, ext16(cmd_data, cfg_ub));
          C_MACC: s_acc <= s_acc + mul17(s_a, ext16(cmd_data, cfg_ub));
          C_LOG:  s_lgq <= lg8(cmd_data);
`ifndef SPEC_MUT_GIVE
          C_GIVE: s_owner <= cmd_data[1:0];
`endif
          default: ;
        endcase
      end
      // the host's MAC_CTRL write: last, and the unit is idle from the next clock
      if (ctrl_we) begin
        s_owner <= ctrl_wdata[1:0]; s_en <= ctrl_wdata[2];
        j_on <= 1'b0;
        if (j_busy) poison <= 1'b1;
      end
    end
  end

  always @(*) begin
`ifndef MAC_FULLDATA
    // Multiplier operands are small (each byte of a word RUN reads in -4..3, a
    // MULA/MUL/MACC operand in -8..7): the solver cannot compare two 17 x 17
    // multipliers over free 16-bit operands in reasonable time. Sign and
    // unsigned extension (UA, UB) still make full-width operands
    // (0xFFF8 unsigned is 65,528). Every other command's operand is free.
    if (cmd_we && (cmd_idx == C_MULA || cmd_idx == C_MUL || cmd_idx == C_MACC))
      assume (cmd_data[15:3] == {13{cmd_data[3]}});
    if (j_rd && j_cmd == C_RUN)
      assume (ram_rdata[7:2] == {6{ram_rdata[2]}} && ram_rdata[15:10] == {6{ram_rdata[10]}});
`endif
  end

  // ---- the checks ------------------------------------------------------
  reg f_ctl = 1'b0;
  always @(posedge clk) f_ctl <= rst_n && ctrl_we;
  always @(*) if (f_past && rst_n) begin
    assert (owner == s_owner && en == s_en);
    if (f_ctl) assert (!busy);
    if (!poison) begin
      // M1
      assert (busy == j_busy);
      if (!j_busy) assert (!ram_req);
      // M2
      if (j_busy && ram_req && ram_gnt) begin
        assert (j_k < j_n);
        assert (ram_addr == x_addr && ram_we == x_we);
        if (x_we) assert (ram_wdata == x_wd);
      end
      if (j_on && !j_busy) assert (j_k == j_n);
      // M3
      if (!busy) begin
        assert (acc_o == s_acc);
        assert (q == spec_q(q_idx));
      end
    end
  end

`ifdef MAC_COVER
  // a RUN in flight: its first A and B reads granted and checked (M1, M2),
  // one after a wait
  always @(*) if (f_past && rst_n && !poison && j_busy && j_cmd == C_RUN) begin
    cover (j_k == 11'd2 && cfg_a8);
    cover (j_k == 11'd1 && j_wait != 12'd0);
  end
  always @(*) if (f_past && rst_n && !poison && !busy && j_on) begin
    cover (j_cmd == C_INC && j_w == 16'hFFFF);
    cover (j_cmd == C_BIAS && !j_val[0]);
    cover (j_cmd == C_MACC && s_acc[39]);
    cover (j_cmd == C_LOG && s_lgq > 16'd100);
  end
`endif
endmodule
