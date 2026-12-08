/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// v5 stage 3: the shared multiply-accumulate unit (docs/v5-stage-designs.md
// 3.1, docs/isa.md section 8). One engine at a time owns it (MAC_CTRL.OWNER,
// static: no run-time arbitration between engines). The owner's
//   mput r, src   writes command r with a 16-bit operand, and
//   mget dst, q   reads result q;
// both stall the engine while BUSY (pe_engine). Behaviour must match
// sw/pemu/model.py (Mac) clock for clock.
//
// Fixed latency: every command runs a fixed list of packet-RAM accesses
// followed by a fixed tail of clocks. The sequencer's state (and so BUSY and
// the RAM request trace) depends only on the commands, the RUN length, CFG
// and the RAM grants, never on an operand, a RAM word or the accumulator
// (formal/mac_ct.v proves it). The MAC is the packet RAM's last user (host >
// DMA > MAC, pe_core), so it never delays anyone; contention only stretches
// its own BUSY time.
//
// OWNER changes only by a host MAC_CTRL write or the owner's GIVE.
//
// Commands (mput r):                         busy clocks, uncontended
//   0 PA, 1 PB, 2 PW   pointer <- data[9:0]   0
//   3 CFG              data[9:0]: [4:0] S, [5] A8, [6] B8, [7] CLAMP8,
//                      [8] UA, [9] UB         0
//   4 BIAS             acc <- sext {RAM[PA+1], RAM[PA]}, PA += 2;
//                      data[0] = 1: acc <- 0 (no RAM access)   4 (2 for clear)
//   5 RUN n            n times acc += A * B, A from RAM[PA] (A8: a byte of
//                      it, low byte first), B from RAM[PB] (B8 likewise);
//                      each term is two RAM reads (A, then B), always.
//                      A half-used A8/B8 word is skipped at the end.  2n + 4
//   6 WR               RAM[PW] <- data, PW += 1                  2
//   7 INC              RAM[data] += 1, saturating at 0xFFFF      4
//   8 RD               RDQ <- RAM[data]                          3
//   9 MULA             A <- data                                 0
//  10 MUL, 11 MACC     acc <- (or +=) A * data                   2
//  12 LOG              LGQ <- lg8(data) = 8 msb + 3 bits below   1
//  13 GIVE            OWNER <- data[1:0] (only the owner can issue it;
//                      a MAC_CTRL write in the same clock wins)  0
//  14-15               nothing                                   0
// Operands are 17-bit: a 16-bit word (or an A8/B8 byte) sign-extended, or
// zero-extended when UA (A) / UB (B) is set. The accumulator is 40 bits.
// Results (mget q): 0 RES = (acc >>> S)[15:0], or clamped to 0..255 with
// CLAMP8; 1 acc[15:0]; 2 acc[31:16]; 3 acc[39:32] sign-extended; 4 RDQ;
// 5 LGQ; 6-15 read 0.
module pe_mac (
    input  wire        clk,
    input  wire        rst_n,

    // MAC_CTRL (0x7A): [1:0] OWNER, [2] EN. A write also aborts a running
    // command (the host's reset of the unit).
    input  wire        ctrl_we,
    input  wire [15:0] ctrl_wdata,
    output reg  [1:0]  owner,
    output reg         en,
    output wire        busy,

    // The owner engine's command port (pe_core gates it with OWNER and EN)
    input  wire        cmd_we,
    input  wire [3:0]  cmd_idx,
    input  wire [15:0] cmd_data,
    input  wire [3:0]  q_idx,
    output reg  [15:0] q,
    output wire [39:0] acc_o,

    // Packet RAM port: request, and grant in the same clock (lowest
    // priority); read data two clocks after a granted read
    output wire        ram_req,
    output wire        ram_we,
    output reg  [9:0]  ram_addr,
    output wire [15:0] ram_wdata,
    input  wire        ram_gnt,
    input  wire [15:0] ram_rdata
);

  localparam [3:0] C_PA = 4'd0, C_PB = 4'd1, C_PW = 4'd2, C_CFG = 4'd3, C_BIAS = 4'd4,
                   C_RUN = 4'd5, C_WR = 4'd6, C_INC = 4'd7, C_RD = 4'd8, C_MULA = 4'd9,
                   C_MUL = 4'd10, C_MACC = 4'd11, C_LOG = 4'd12,
                   C_GIVE = 4'd13;
  // sequencer phases
  localparam [1:0] P_IDLE = 2'd0, P_REQ = 2'd1, P_GAP = 2'd2, P_TAIL = 2'd3;
  // what a granted read was for (its data arrives in two clocks)
  localparam [2:0] T_BLO = 3'd0, T_BHI = 3'd1, T_A = 3'd2, T_B = 3'd3, T_INC = 3'd4, T_RD = 3'd5;

  reg [9:0]  pa, pb, pw, ta;
  reg [9:0]  cfg;
  reg [39:0] acc;
  reg signed [16:0] opa, opb;
  reg signed [33:0] prod;
  reg [15:0] tmp, rdq, lgq, resq;

  // sequencer (control state: never loaded from data)
  reg [3:0]  cmd;
  reg [1:0]  ph;
  reg [2:0]  tl;      // tail clocks left
  reg [9:0]  cnt;     // RUN terms (or BIAS words) still to read
  reg        slot;    // RUN: 0 = A read next, 1 = B
  reg        ab, bb;  // A8 / B8: which byte the next term uses
  reg        issued;
  reg [2:0]  issue_tag;
  reg        issue_byte;
  reg        rv;      // registered data from the read granted two clocks ago...
  reg [2:0]  rtag;    // ...for this
  reg        rbyte;   // ...and this byte (A8/B8)
  reg        mv;      // operands ready: multiply this clock
  reg        macc;    // ...and accumulate (else replace)
  reg        pv;      // product ready: accumulate this clock
  reg        pacc;

  wire [4:0] cS     = cfg[4:0];
  wire       cA8    = cfg[5];
  wire       cB8    = cfg[6];
  wire       cCLAMP = cfg[7];
  wire       cUA    = cfg[8];
  wire       cUB    = cfg[9];

  assign busy  = ph != P_IDLE;
  assign acc_o = acc;

  // ---------------------------------------------------------------------
  // RAM requests: a function of the sequencer state only

  assign ram_req   = ph == P_REQ;
  assign ram_we    = ph == P_REQ && (cmd == C_WR || (cmd == C_INC && cnt == 10'd0));
  assign ram_wdata = tmp;
  always @(*) begin
    case (cmd)
      C_BIAS:  ram_addr = pa;
      C_RUN:   ram_addr = slot ? pb : pa;
      C_WR:    ram_addr = pw;
      default: ram_addr = ta;   // INC, RD
    endcase
  end
  wire gnt = ram_req && ram_gnt;

  // ---------------------------------------------------------------------
  // Data path helpers

  function [16:0] ext16(input [15:0] w, input u);
    begin
      ext16 = {u ? 1'b0 : w[15], w};
    end
  endfunction
  function [16:0] ext8(input [7:0] b, input u);
    begin
      ext8 = {{9{u ? 1'b0 : b[7]}}, b};
    end
  endfunction
  // an operand from a RAM word: a byte (A8/B8) or the whole word
  function [16:0] operand(input [15:0] w, input b8, input hi, input u);
    begin
      operand = b8 ? ext8(hi ? w[15:8] : w[7:0], u) : ext16(w, u);
    end
  endfunction
  // lg8: 8 * msb(x) + the 3 bits below the MSB (0 for x = 0)
  function [15:0] lg8(input [15:0] x);
    integer k;
    reg [3:0] e;
    reg [18:0] t;
    begin
      e = 4'd0;
      for (k = 1; k < 16; k = k + 1) if (x[k]) e = k[3:0];
      t = {x, 3'b000} >> e;
      lg8 = {9'd0, e, t[2:0]};
    end
  endfunction
  // RES: acc >>> S, low 16 bits, or clamped to 0..255
  function [15:0] res(input [39:0] a, input [4:0] s, input clamp);
    reg signed [39:0] t;
    begin
      t = $signed(a) >>> s;
      if (!clamp) res = t[15:0];
      else if (t[39]) res = 16'd0;
      else if (t[38:8] != 31'd0) res = 16'd255;
      else res = {8'd0, t[7:0]};
    end
  endfunction

  // ---------------------------------------------------------------------
  // Next accumulator and CFG (RES is registered from them, so it is always
  // RES of the current acc and CFG)

  reg [39:0] acc_d;
  reg [9:0]  cfg_d;
  wire       cmd_ok = cmd_we && !ctrl_we;  // a command is accepted (only when idle)
  always @(*) begin
    acc_d = acc;
    if (pv) acc_d = (pacc ? acc : 40'd0) + {{6{prod[33]}}, prod};
    if (rv && rtag == T_BHI) acc_d = {{8{ram_rdata[15]}}, ram_rdata, tmp};
    if (cmd_ok && cmd_idx == C_BIAS && cmd_data[0]) acc_d = 40'd0;
    cfg_d = (cmd_ok && cmd_idx == C_CFG) ? cmd_data[9:0] : cfg;
  end

  // ---------------------------------------------------------------------
  // Sequencer and data path

  always @(posedge clk) begin
    if (!rst_n) begin
      owner <= 2'd0;
      en    <= 1'b0;
      pa <= 10'd0;
      pb <= 10'd0;
      pw <= 10'd0;
      ta <= 10'd0;
      cfg <= 10'd0;
      acc <= 40'd0;
      opa <= 17'd0;
      opb <= 17'd0;
      prod <= 34'd0;
      tmp <= 16'd0;
      rdq <= 16'd0;
      lgq <= 16'd0;
      resq <= 16'd0;
      cmd <= 4'd0;
      ph <= P_IDLE;
      tl <= 3'd0;
      cnt <= 10'd0;
      slot <= 1'b0;
      ab <= 1'b0;
      bb <= 1'b0;
      issued <= 1'b0;
      issue_tag <= 3'd0;
      issue_byte <= 1'b0;
      rv <= 1'b0;
      rtag <= 3'd0;
      rbyte <= 1'b0;
      mv <= 1'b0;
      macc <= 1'b0;
      pv <= 1'b0;
      pacc <= 1'b0;
    end else begin
      acc  <= acc_d;
      cfg  <= cfg_d;
      resq <= res(acc_d, cfg_d[4:0], cfg_d[7]);

      // the pipeline: read data lands, multiply, accumulate
      issued <= 1'b0;
      rv <= issued;
      rtag <= issue_tag;
      rbyte <= issue_byte;
      mv <= 1'b0;
      pv <= mv;
      pacc <= macc;
      if (mv) prod <= opa * opb;
      if (rv) begin
        case (rtag)
          T_BLO: tmp <= ram_rdata;
          T_A:   opa <= operand(ram_rdata, cA8, rbyte, cUA);
          T_B: begin
            opb  <= operand(ram_rdata, cB8, rbyte, cUB);
            mv   <= 1'b1;
            macc <= 1'b1;
          end
          T_INC: tmp <= (ram_rdata == 16'hFFFF) ? ram_rdata : ram_rdata + 16'd1;
          T_RD:  rdq <= ram_rdata;
          default: ;
        endcase
      end

      // the sequencer
      case (ph)
        P_REQ: if (gnt) begin
          case (cmd)
            C_BIAS: begin
              issued <= 1'b1;
              issue_tag <= cnt[1] ? T_BLO : T_BHI;  // cnt 2: low word, 1: high word
              pa <= pa + 10'd1;
              cnt <= cnt - 10'd1;
              if (cnt == 10'd1) begin
                ph <= P_TAIL;
                tl <= 3'd2;
              end
            end
            C_RUN: begin
              issued <= 1'b1;
              issue_tag <= slot ? T_B : T_A;
              issue_byte <= slot ? bb : ab;
              slot <= !slot;
              if (!slot) begin
                // an A word is used up after its high byte, or at the end
                if (!cA8 || ab || cnt == 10'd1) pa <= pa + 10'd1;
                ab <= cA8 && !ab && cnt != 10'd1;
              end else begin
                if (!cB8 || bb || cnt == 10'd1) pb <= pb + 10'd1;
                bb <= cB8 && !bb && cnt != 10'd1;
                cnt <= cnt - 10'd1;
                if (cnt == 10'd1) begin
                  ph <= P_TAIL;
                  tl <= 3'd4;
                end
              end
            end
            C_WR: begin
              pw <= pw + 10'd1;
              ph <= P_TAIL;
              tl <= 3'd1;
            end
            C_INC: begin
              if (cnt != 10'd0) begin   // wait for the registered read and the add
                issued <= 1'b1;
                issue_tag <= T_INC;
                cnt <= 10'd0;
                ph <= P_GAP;
              end else begin
                ph <= P_IDLE;           // the write
              end
            end
            default: begin              // RD
              issued <= 1'b1;
              issue_tag <= T_RD;
              ph <= P_TAIL;
              tl <= 3'd2;
            end
          endcase
        end
        P_GAP: if (rv) ph <= P_REQ;
        P_TAIL: begin
          if (cmd == C_LOG) lgq <= lg8(tmp);
          tl <= tl - 3'd1;
          if (tl == 3'd1) ph <= P_IDLE;
        end
        default: ;
      endcase

      // a new command (the engine only issues one while the unit is idle)
      if (cmd_ok) begin
        cmd <= cmd_idx;
        case (cmd_idx)
          C_PA:   pa <= cmd_data[9:0];
          C_PB:   pb <= cmd_data[9:0];
          C_PW:   pw <= cmd_data[9:0];
          C_BIAS: begin
            ph  <= cmd_data[0] ? P_TAIL : P_REQ;
            tl  <= 3'd2;  // clear pays the same added clock as a RAM bias
            cnt <= 10'd2;
          end
          C_RUN: begin
            ph   <= (cmd_data[9:0] == 10'd0) ? P_TAIL : P_REQ;
            tl   <= 3'd4;  // fixed tail even for an empty dot product
            cnt  <= cmd_data[9:0];
            slot <= 1'b0;
            ab   <= 1'b0;
            bb   <= 1'b0;
          end
          C_WR: begin
            tmp <= cmd_data;
            ph  <= P_REQ;
          end
          C_INC: begin
            ta  <= cmd_data[9:0];
            cnt <= 10'd1;
            ph  <= P_REQ;
          end
          C_RD: begin
            ta <= cmd_data[9:0];
            ph <= P_REQ;
          end
          C_MULA: opa <= ext16(cmd_data, cUA);
          C_MUL, C_MACC: begin
            opb  <= ext16(cmd_data, cUB);
            mv   <= 1'b1;
            macc <= cmd_idx == C_MACC;
            ph   <= P_TAIL;
            tl   <= 3'd2;
          end
          C_GIVE: owner <= cmd_data[1:0];   // hand the unit to another engine
          C_LOG: begin
            tmp <= cmd_data;
            ph  <= P_TAIL;
            tl  <= 3'd1;
          end
          default: ;
        endcase
      end

      if (ctrl_we) begin
        owner <= ctrl_wdata[1:0];
        en    <= ctrl_wdata[2];
        ph    <= P_IDLE;
        issued <= 1'b0;
        rv    <= 1'b0;
        mv    <= 1'b0;
        pv    <= 1'b0;
      end
    end
  end

  // ---------------------------------------------------------------------
  // Results

  always @(*) begin
    case (q_idx)
      4'd0:    q = resq;
      4'd1:    q = acc[15:0];
      4'd2:    q = acc[31:16];
      4'd3:    q = {{8{acc[39]}}, acc[39:32]};
      4'd4:    q = rdq;
      4'd5:    q = lgq;
      default: q = 16'h0000;
    endcase
  end

`ifdef FORMAL
  // Single-copy properties (formal/run.sh). The constant-time theorem with
  // two copies is formal/mac_ct.v.
  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) begin
    if (!f_past_valid) assume (!rst_n);
    // the engine issues commands only while the unit is idle (pe_engine:
    // mput stalls while BUSY)
    if (busy) assume (!cmd_we);
  end
  always @(*) begin
    if (f_past_valid && rst_n) begin
      // the sequencer's own invariants
      if (ph == P_TAIL) assert (tl != 3'd0);
      if (ph == P_REQ && cmd == C_RUN) assert (cnt != 10'd0);
      if (ph == P_REQ && cmd == C_BIAS) assert (cnt == 10'd1 || cnt == 10'd2);
      if (ph == P_REQ) assert (cmd == C_BIAS || cmd == C_RUN || cmd == C_WR || cmd == C_INC || cmd == C_RD);
      if (ph == P_GAP) assert (cmd == C_INC && cnt == 10'd0);
      if (ph == P_TAIL && cmd == C_RUN) assert (!slot);
      // one RAM access per clock, and never a write that is not WR/INC
      if (ram_we) assert (ram_req && (cmd == C_WR || cmd == C_INC));
      // RES is always RES of the current acc and CFG
      assert (resq == res(acc, cfg[4:0], cfg[7]));
      // the pipeline only runs with a command in flight
      if (issued || rv || mv || pv) assert (busy);
    end
  end
  always @(posedge clk) begin
    // a host MAC_CTRL write wins over a GIVE in the same clock
    if (f_past_valid && $past(rst_n) && rst_n && $past(ctrl_we))
      assert (owner == $past(ctrl_wdata[1:0]) && en == $past(ctrl_wdata[2]) && !busy);
    if (f_past_valid && $past(rst_n) && rst_n && !$past(ctrl_we)) begin
      // A granted read stays tagged across both packet response stages.
      assert (issued == $past(gnt && !ram_we));
      assert (rv == $past(issued));
      if (rv) assert (rtag == $past(issue_tag) && rbyte == $past(issue_byte));
      // OWNER changes only by a host write or the owner's accepted GIVE
      if (!($past(cmd_ok) && $past(cmd_idx) == C_GIVE)) assert (owner == $past(owner));
      if ($past(cmd_ok) && $past(cmd_idx) == C_GIVE) assert (owner == $past(cmd_data[1:0]));
      // pointers move only as specified
      if (!($past(cmd_ok) && $past(cmd_idx) == C_PW))
        assert (pw == $past(pw) + {9'd0, $past(gnt && cmd == C_WR)});
      if (!($past(cmd_ok) && $past(cmd_idx) == C_PB) && !$past(gnt && cmd == C_RUN && slot))
        assert (pb == $past(pb));
      if (!($past(cmd_ok) && $past(cmd_idx) == C_PA) && !$past(gnt && (cmd == C_BIAS || (cmd == C_RUN && !slot))))
        assert (pa == $past(pa));
      // a BIAS read always advances PA by one word
      if ($past(gnt && cmd == C_BIAS)) assert (pa == $past(pa) + 10'd1);
      // an idle unit accepting nothing stays idle; a command with no RAM
      // access and no tail leaves it idle
      if ($past(!busy && !cmd_ok)) assert (!busy);
      // MUL/MACC: the product lands in acc exactly two clocks later
      if ($past(cmd_ok && (cmd_idx == C_MUL || cmd_idx == C_MACC))) assert (mv);
    end
  end
`endif

endmodule
