/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// One PEMU execution engine: configuration registers, architectural state,
// TX/RX FIFOs and the single-cycle instruction executor. See docs/isa.md.
// Behaviour must match sw/pemu/model.py (Engine) clock for clock.
module pe_engine (
    input  wire        clk,
    input  wire        rst_n,

    // Control pulses/levels from CTRL
    input  wire        en,
    input  wire        restart,
    input  wire        step,
    input  wire        flush,
    // v5: the host wrote this engine's instruction memory last clock, so the
    // fetched instruction is not ready: an enabled engine stands still for
    // this clock (no tick, divider held)
    input  wire        freeze,
    // v5 1b: BANK.EXT. The block's offsets address extension registers, so
    // this engine ignores the host port entirely (no write, no FIFO side
    // effect, reads 0), except offsets 7 (CRCPOLY_X) and 8 (CRC_X) (v5 S2).
    input  wire        ext,

    // Host register port (sel = this engine's block is addressed)
    input  wire        sel,
    input  wire        we,
    input  wire        re,
    input  wire        rc,
    input  wire [3:0]  off,
    // v5-speed: the host's write strobes by offset, decoded and registered
    // in pe_core (pe_hostdec): hw[k] = a write to offset k of this engine's
    // block (sel && !ext && we && off == k), hwx = to its extension
    // registers CRC_X (1) and CRCPOLY_X (0) (sel && ext && we), hfsel = the
    // FIFO port is addressed (sel && !ext && off == FIFO, for re and rc).
    // sel, we and off name the same accesses (the formal block assumes it).
    input  wire [15:0] hw,
    input  wire [1:0]  hwx,
    input  wire        hfsel,
    input  wire [15:0] wdata,
    output reg  [15:0] rdata,

    // Instruction fetch (v5): the address the SRAM registers this clock;
    // instr is that word, a clock later. v5 pipe: instr goes into the
    // instruction register iq, and the SRAM reads one instruction ahead
    // (docs/isa.md, section 2.1)
    output wire [8:0]  fetch_addr,
    output wire [8:0]  pc_out,  // v5 1b: PCn
    input  wire [15:0] instr,

    // Shared state
    input  wire [15:0] pin_in,
    input  wire [7:0]  flags,
    output reg  [15:0] out_mask,
    output reg  [15:0] out_val,
    output reg  [15:0] late_val,  // of the pins in out_mask: written half a clock late
    output reg  [15:0] oe_mask,
    output reg  [15:0] oe_val,
    output reg  [7:0]  flag_set,
    output reg  [7:0]  flag_clr,

    // DMA channel (pe_dma guarantees it never overflows or underflows a
    // FIFO and never collides with a host access to the same FIFO)
    input  wire        dma_pending, // TX response reserved for the following clock
    input  wire        dma_push,
    input  wire [15:0] dma_wdata,
    input  wire        dma_pop,
    output wire [2:0]  tx_level,
    output wire [2:0]  rx_level,
    output wire [15:0] rx_word,

    // v5 stage 3: the shared MAC (pe_mac), through op 4 with bit 4 set.
    // mput: cop_we for one clock with the command index and operand; mget
    // reads cop_q (pe_mac selects it by cop_idx). Both stall while !cop_ready.
    // An engine that does not own the MAC sees cop_ready = 1, cop_q = 0.
    output reg         cop_we,
    output wire [3:0]  cop_idx,
    output reg  [15:0] cop_wdata,
    input  wire        cop_ready,
    input  wire [15:0] cop_q
`ifdef FORMAL
    ,
    // v5 pipe: for pe_core's end-to-end fetch check
    output wire [15:0] f_iq,    // the instruction register...
    output wire        f_iv,    // ...holds the word at f_pcfa
    output wire [8:0]  f_pcfa,  // ORIGIN + PC, the SRAM address of PC's word
    output wire [15:0] f_trap_iq,
    output wire [8:0]  f_trap_addr,
    output wire        f_trap_valid,
    output wire [15:0] f_bottom_iq,
    output wire [8:0]  f_bottom_addr,
    output wire        f_bottom_valid
`endif
);

  // ---------------------------------------------------------------------
  // Helpers

  function [15:0] rotl16(input [15:0] v, input [3:0] s);
    reg [31:0] t;
    begin
      t      = {v, v} << s;
      rotl16 = t[31:16];
    end
  endfunction

  function [15:0] rotr16(input [15:0] v, input [3:0] s);
    reg [31:0] t;
    begin
      t      = {v, v} >> s;
      rotr16 = t[15:0];
    end
  endfunction

  // Mask of the low n bits, n = 0..16
  function [15:0] nmask(input [4:0] n);
    integer k;
    begin
      for (k = 0; k < 16; k = k + 1) nmask[k] = n > k;
    end
  endfunction

  function [15:0] bitrev16(input [15:0] v);
    integer k;
    begin
      for (k = 0; k < 16; k = k + 1) bitrev16[k] = v[15-k];
    end
  endfunction

  function [15:0] crc_step(input [15:0] c, input [15:0] poly, input b);
    begin
      crc_step = {c[14:0], 1'b0} ^ ((c[15] ^ b) ? poly : 16'h0000);
    end
  endfunction

  // v5 S2: the 32-bit CRC, {V, H} = {crc, crc_x}, polynomial {crcpoly,
  // crcpoly_x}. With w32 = 0 this is crc_step on V and H holds. The feedback
  // tap is V[15] ^ b in both modes.
  function [31:0] crc_step32(input [15:0] c, input [15:0] h, input [15:0] poly,
                             input [15:0] polyx, input w32, input b);
    reg fb;
    begin
      fb = c[15] ^ b;
      crc_step32[31:16] = {c[14:0], w32 & h[15]} ^ (fb ? poly : 16'h0000);
      crc_step32[15:0]  = w32 ? ({h[14:0], 1'b0} ^ (fb ? polyx : 16'h0000)) : h;
    end
  endfunction

  // 4-bit count field, 0 means 16
  function [4:0] nfield(input [3:0] f);
    begin
      nfield = (f == 4'd0) ? 5'd16 : {1'b0, f};
    end
  endfunction

  // ---------------------------------------------------------------------
  // Registers

  localparam R_CLKDIV = 4'h0, R_PROG = 4'h1, R_PINMAP = 4'h2, R_PINCFG = 4'h3,
             R_SHIFT = 4'h4, R_TIMEOUT = 4'h5, R_TRAP = 4'h6, R_CRCPOLY = 4'h7,
             R_CRC = 4'h8, R_X = 4'h9, R_Y = 4'hA, R_ISR = 4'hB, R_OSR = 4'hC,
             R_STATUS = 4'hD, R_TIME = 4'hE, R_FIFO = 4'hF;

  reg [15:0] clkdiv, prog, pinmap, timeout, crcpoly;
  reg [15:0] pincfg;  // only bits in 0xF7FF are stored
  reg [15:0] shiftcfg;  // v5 S2: [14] CRC32, [15] CRC_FCS (v4 stored 0)
  reg [15:0] crcpoly_x, crc_x;  // v5 S2: the CRC's low halves (extension registers 7, 8)
  reg [14:0] trap;  // v5 1b: [8:0] trap address, [11:9] WRAP_TOP, [14:12] WRAP_BOTTOM high bits

  reg [15:0] crc, x, y, isr, osr, to_cnt, time_cnt, divcnt;
  reg [8:0]  pc;    // v5 1b: 9 bits, 8 pages of 64 words
  reg [3:0]  page;  // v5 1b: armed `page`: [3] armed, [2:0] page, for the next instruction only
  reg [4:0]  delay, isr_cnt, osr_cnt;
  reg        armed, edge_lvl, stalled, timed_out, rx_ovf, tx_ovf;
  reg [4:0]  edge_sel;  // pin, any/directed mode and (for directed) polarity
  wire [4:0] wait_sel = {iq[7] && !iq[3], iq[3:0]};
  wire       edge_armed = armed && edge_sel == wait_sel;
  reg [5:0]  wake;  // armed WAKE condition: [5] armed, [4:0] condition code
  reg        annul; // a SKIP's condition held: cancel the next instruction
  // While iv is set, iq holds the executing instruction and the SRAM
  // supplies its sequential successor. While invalid, the port refills PC
  // or one of the two configured target words.
  reg [15:0] iq;
  reg        iv;
  // A timed-out WAIT can enter its configured handler on the next tick,
  // just like a successful WAIT can reach its sequential successor.
  reg [15:0] trap_iq;
  reg        trap_fill;  // The last read was the configured trap vector.
  reg [15:0] bottom_iq;
  reg        bottom_fill; // The last read was the configured wrap bottom.
  reg        page_prefix; // The last retired encoding was PAGE, even if annulled.

  // Decoded configuration
  wire [5:0] origin      = {prog[3:0], 2'b00};  // in units of 4 words, within the page
  wire [8:0] wrap_bottom = {trap[14:12], prog[9:4]};
  wire [8:0] wrap_top    = {trap[11:9], prog[15:10]};
  wire [8:0] trap_addr   = trap[8:0];
  wire [3:0] out_base    = pinmap[3:0];
  wire [3:0] set_base    = pinmap[7:4];
  wire [3:0] side_base   = pinmap[11:8];
  wire [3:0] in_base     = pinmap[15:12];
  wire [4:0] out_count   = nfield(pincfg[3:0]);
  wire [4:0] set_count   = (pincfg[6:4] > 3'd5) ? 5'd5 : {2'b00, pincfg[6:4]};
  wire [1:0] side_count  = pincfg[8:7];
  wire       side_pindir = pincfg[9];
  wire       diff        = pincfg[10];
  wire [3:0] jmp_pin     = pincfg[15:12];
  wire       in_right    = shiftcfg[0];
  wire       out_right   = shiftcfg[1];
  wire       autopush    = shiftcfg[2];
  wire       autopull    = shiftcfg[3];
  wire [4:0] push_thresh = nfield(shiftcfg[7:4]);
  wire [4:0] pull_thresh = nfield(shiftcfg[11:8]);
  wire       crc_in      = shiftcfg[12];
  wire       crc_out     = shiftcfg[13];
  wire       crc32       = shiftcfg[14];
  wire       crc_fcs     = shiftcfg[15];
  // v5 S2: what firmware reads as source CRC: with CRC_FCS the next 16 bits
  // of an Ethernet FCS (complemented, bit-reversed), so OUT_RIGHT sends them
  wire [15:0] crc_view   = crc_fcs ? bitrev16(~crc) : crc;

  // ---------------------------------------------------------------------
  // FIFOs

  wire [15:0] tx_head, rx_head;
  wire [2:0]  tx_count, rx_count;
  wire        tx_empty = (tx_count == 3'd0);
  wire        rx_full  = (rx_count == 3'd4);

  // The host pops the RX FIFO when a read of the port commits, provided the
  // FIFO still holds the head that was loaded.
  reg  pop_armed;
  wire host_push   = hw[R_FIFO];
  wire host_load   = hfsel && re;
  wire host_commit = hfsel && rc;
  wire host_pop    = host_commit && pop_armed;
  reg         tx_pop;
  reg         rx_push;
  reg  [15:0] rx_data;

  assign tx_level = tx_count;
  assign rx_level = rx_count;
  assign rx_word  = rx_head;

  wire host_tx_room = tx_count < 3'd3 || (tx_count == 3'd3 && !dma_pending);
  pe_fifo u_txf (
      .clk  (clk),
      .rst_n(rst_n),
      .flush(flush),
      .push ((host_push && host_tx_room) || dma_push),  // v5: dma_push wins
      .din  (dma_push ? dma_wdata : wdata),
      .pop  (tx_pop),
      .head (tx_head),
      .count(tx_count)
  );

  pe_fifo u_rxf (
      .clk  (clk),
      .rst_n(rst_n),
      .flush(flush),
      .push (rx_push),
      .din  (rx_data),
      .pop  ((host_pop && rx_count != 3'd0) || dma_pop),
      .head (rx_head),
      .count(rx_count)
  );

  // ---------------------------------------------------------------------
  // Tick generation

  // div_hit is (divcnt >= clkdiv), computed one clock ahead from the
  // values both registers are about to take (proven in the formal block).
  // v5 pipe: an evaluation needs the instruction register; in a refill
  // clock (bubble) a tick that would evaluate waits, like a freeze.
  reg  div_hit;
  wire bubble = !iv && delay == 5'd0;
  wire tick = restart ? 1'b0 : (en ? div_hit && !freeze && !bubble : step && !bubble);
  wire [15:0] divcnt_d = (restart || !en || tick) ? 16'h0000 :
                         (freeze || (bubble && div_hit)) ? divcnt : divcnt + 16'd1;
  wire [15:0] clkdiv_d = hw[R_CLKDIV] ? wdata : clkdiv;

  // ---------------------------------------------------------------------
  // Execute

  wire [2:0] op    = iq[15:13];
  wire [4:0] sd    = iq[12:8];
  wire [4:0] dmask = 5'b11111 >> side_count;
  wire [4:0] dly   = sd & dmask;
  wire [4:0] side_val = sd >> (3'd5 - {1'b0, side_count});
  wire [4:0] n_ins = nfield(iq[3:0]);
  wire [15:0] pins_rot = rotr16(pin_in, in_base);

  function [15:0] source(input [2:0] s);
    begin
      case (s)
        3'd0: source = pins_rot;
        3'd1: source = x;
        3'd2: source = y;
        3'd3: source = 16'h0000;
        3'd4: source = crc_view;
        3'd5: source = time_cnt;
        3'd6: source = isr;
        default: source = osr;
      endcase
    end
  endfunction

  // v5 stage 3: mput's operand, a 4:1 mux of registers (X, Y, TIME, ISR)
  assign cop_idx = iq[3:0];
  always @(*) begin
    case (iq[6:5])
      2'd0: cop_wdata = x;
      2'd1: cop_wdata = y;
      2'd2: cop_wdata = time_cnt;
      default: cop_wdata = isr;
    endcase
  end

  // Conditions for SKIP and WAKE: [4] negates, [3:0] selects. A SKIP
  // tests its own operand, a WAIT the armed WAKE condition, so one
  // evaluator serves both.
  wire [4:0] cc = (op == 3'd1) ? wake[4:0] : iq[4:0];
  reg        cc_raw;
  always @(*) begin
    case (cc[3:0])
      4'd0: cc_raw = (x < y);
      4'd1: cc_raw = (x == y);
      4'd2: cc_raw = x[15];
      4'd3: cc_raw = x[0];
      4'd4: cc_raw = !tx_empty;
      4'd5: cc_raw = rx_full;
      4'd6: cc_raw = pin_in[jmp_pin];
      4'd7: cc_raw = (osr_cnt >= pull_thresh);
      default: cc_raw = flags[cc[2:0]];
    endcase
  end
  wire cc_true = cc_raw ^ cc[4];

  // v5-speed: the differential-pair rule asks whether pin OUT_BASE is
  // written this clock (as a value or as a direction). That depends only on
  // which instruction this is and on registers, so it is decided here, in
  // parallel with the pin values, not from the finished 16-bit masks (whose
  // any-bit-set reductions and fan-out sat at the end of the slowest
  // memory-to-pin path). The formal block checks both ways agree.
  wire [15:0] dp_mb    = rotl16(16'h0001, out_base);
  wire [15:0] dp_mm    = rotl16(16'h0002, out_base);
  wire [15:0] dp_setw  = nmask(set_count);
  wire [15:0] dp_sidew = nmask({3'b000, side_count});
  wire        dp_setb  = dp_setw[out_base - set_base];    // SET's pins include OUT_BASE
  wire        dp_sideb = dp_sidew[out_base - side_base];  // the side-set pins do
  // an OUT's pin write happens unless it stalls for an empty TX FIFO
  wire        dp_outok = !(autopull && osr_cnt >= pull_thresh && tx_empty);
  wire [2:0]  dp_dst   = iq[7:5];
  wire        dp_ins   = (op == 3'd3 && dp_outok) || op == 3'd5 || (op == 3'd7 && dp_setb);
  wire        dp_out   = (!annul && dp_ins && dp_dst == 3'd0) || (!side_pindir && dp_sideb);
  wire        dp_oe    = (!annul && dp_ins && dp_dst == 3'd4) || (side_pindir && dp_sideb);

  // Next PC without a jump
  wire [8:0] pc_inc1 = (pc == wrap_top) ? wrap_bottom : pc + 9'd1;
  // v5 pipe: and the one after it, which the SRAM prefetches when PC moves on
  // Form PC+2 directly. Two cascaded incrementers and wrap muxes would
  // put the entire lookahead computation on the SRAM address setup path.
  wire [8:0] after_bottom = wrap_bottom == wrap_top ? wrap_bottom : wrap_bottom + 9'd1;
  wire [8:0] pc_inc2 = pc == wrap_top ? after_bottom :
                       pc + 9'd1 == wrap_top ? wrap_bottom : pc + 9'd2;
  // v5 pipe: at CLKDIV 0 the clock after a redirect would evaluate, but the
  // target word is still on its way: a redirect loads delay >= 1 (isa 2.1a)
  wire       pipe_dly = en && clkdiv == 16'h0000;
  // Jumps stay in the current page unless `page` armed another one
  wire [2:0] jpage   = page[3] ? page[2:0] : pc[8:6];

  // Next-state values computed by the executor
  reg [15:0] x_n, y_n, isr_n, osr_n, crc_n, crc_x_n, to_cnt_n, time_n;
  reg [31:0] crc_w;  // a CRC step's result
  reg        ev_timed_out, ev_rx_ovf;  // v5 S2: this clock raises the sticky bit
  reg [8:0]  pc_n;
  reg [5:0]  wake_n;
  reg [3:0]  page_n;
  reg [4:0]  delay_n, isr_cnt_n, osr_cnt_n;
  reg        armed_n, edge_lvl_n, stalled_n, timed_out_n, rx_ovf_n, annul_n;

  // Compute the candidate addresses before evaluating the branch predicate.
  wire [5:0] origin_d = hw[R_PROG] ? {wdata[3:0], 2'b00} : origin;
  wire       f_eval   = tick && delay == 5'd0;
  // Host writes can change the address or contents of either target.
  // Reload TRAP, WRAP_BOTTOM, then the instruction at the updated PC.
  wire       cfg_w    = hw[R_PROG] || hw[R_TRAP];
  wire       reload_trap = freeze || cfg_w;
  wire [8:0] trap_d = hw[R_TRAP] ? wdata[8:0] : trap_addr;
  wire [8:0] after_trap = trap_addr == wrap_top ? wrap_bottom : trap_addr + 9'd1;
  // Reserve a refill for the opcode itself. A false predicate, an annulled
  // operation, or a jump to fall-through consumes the same slot as a jump.
  wire [8:0] direct_target = {pc[8:6], op[1], iq[4:0]};
  wire       direct = op == 3'd0 || op == 3'd6;
  wire       local_direct = direct && !page_prefix;
  wire       to_self = local_direct && direct_target == pc;
  wire       to_next = local_direct && direct_target == pc_inc1;
  wire       to_trap = local_direct && direct_target == trap_addr;
  wire       to_bottom = local_direct && direct_target == wrap_bottom;
  wire       fast_direct = to_self || to_next || to_trap || to_bottom;
  wire       refetch_op = (direct && !fast_direct) ||
                          ((op == 3'd3 || op == 3'd5) && iq[7:5] == 3'd5);
  wire       redirect = f_eval && done && refetch_op;
  wire [4:0] retire_delay = refetch_op && pipe_dly && dly == 0 ? 5'd1 : dly;
  // ORIGIN offsets within the page, so v4 programs wrap exactly as before
  function [8:0] fa(input [8:0] a, input [5:0] o);
    begin
      fa = {a[8:6], a[5:0] + o};
    end
  endfunction
  wire [8:0] f_hold   = fa(pc, origin_d);
  wire [8:0] f_inc    = fa(pc_inc1, origin_d);
  wire [8:0] f_inc2   = fa(pc_inc2, origin_d);
  wire [8:0] f_after_trap = fa(after_trap, origin_d);
  wire [8:0] f_jump   = fa(jump_addr, origin_d);
  // Addresses are ready before the late branch predicate selects its path.
  wire [8:0] f_taken = to_self ? f_inc : to_next ? f_inc2 :
                       to_trap ? f_after_trap : to_bottom ? fa(after_bottom, origin_d) : f_jump;
  wire take_self = f_eval && jump && to_self;
  wire take_trap = f_eval && (trapped || (jump && to_trap));
  wire take_bottom = f_eval && jump && to_bottom;
  assign pc_out = pc;
  // Fetch the post-edge PC on a refill, otherwise its sequential successor.
  // Host reloads read both fixed targets before fetching that PC.
  assign fetch_addr = !rst_n ? 9'd0 : reload_trap ? fa(trap_d, origin_d) :
                      trap_fill ? fa(wrap_bottom, origin_d) :
                      restart ? {3'b000, origin_d} : bottom_fill ? f_hold :
                      !f_eval ? f_inc :
                      done ? (jump ? f_taken : refetch_op ? f_inc : f_inc2) :
                      trapped ? f_after_trap : f_inc;

  // Scratch
  reg        done, trapped, jump, skip;
  reg [8:0]  jump_addr;
  reg        cond;
  reg        p;
  reg [15:0] v, data, src, wmask;
  reg [31:0] wide;
  reg [4:0]  base_cnt;
  reg [5:0]  cnt_sum;
  reg [15:0] i_out_mask, i_out_val, i_oe_mask, i_oe_val, i_late;
  reg [15:0] smask, sval, mm;
  reg [15:0] f_om_pre, f_em_pre;  // the masks before the pair rule (formal check only)

  always @(*) begin
    // crc_view is read only through source(); name it here so that this
    // block's @(*) sensitivity includes it (simulators do not look inside
    // functions). Overwritten below.
    data = crc_view;
    x_n = x;
    y_n = y;
    isr_n = isr;
    isr_cnt_n = isr_cnt;
    osr_n = osr;
    osr_cnt_n = osr_cnt;
    crc_n = crc;
    crc_x_n = crc_x;
    crc_w = 32'h0;
    ev_timed_out = 1'b0;
    ev_rx_ovf = 1'b0;
    pc_n = pc;
    delay_n = delay;
    armed_n = armed;
    edge_lvl_n = edge_lvl;
    to_cnt_n = to_cnt;
    time_n = time_cnt;
    stalled_n = stalled;
    timed_out_n = timed_out;
    rx_ovf_n = rx_ovf;
    wake_n = wake;
    page_n = page;
    annul_n = annul;

    tx_pop = 1'b0;
    rx_push = 1'b0;
    cop_we = 1'b0;
    rx_data = 16'h0000;
    flag_set = 8'h00;
    flag_clr = 8'h00;
    i_out_mask = 16'h0000;
    i_out_val = 16'h0000;
    i_oe_mask = 16'h0000;
    i_oe_val = 16'h0000;
    out_mask = 16'h0000;
    out_val = 16'h0000;
    late_val = 16'h0000;
    i_late = 16'h0000;
    oe_mask = 16'h0000;
    oe_val = 16'h0000;

    done = 1'b1;
    trapped = 1'b0;
    jump = 1'b0;
    skip = 1'b0;
    jump_addr = 9'd0;
    cond = 1'b0;
    p = 1'b0;
    v = 16'h0000;
    data = 16'h0000;
    src = 16'h0000;
    wmask = 16'h0000;
    wide = 32'h0;
    base_cnt = 5'd0;
    cnt_sum = 6'd0;
    smask = 16'h0000;
    sval = 16'h0000;
    f_om_pre = 16'h0000;
    f_em_pre = 16'h0000;
    mm = 16'h0000;

    if (tick) begin
      time_n = time_cnt + 16'd1;
      if (delay != 5'd0) begin
        delay_n = delay - 5'd1;
        stalled_n = 1'b0;
      end else begin
        armed_n = 1'b0;  // only a stalled edge WAIT carries an observation forward
        // A cancelled instruction (after a SKIP) has no operation, but its
        // side-set and delay happen as usual, so timing never depends on
        // the condition
        if (!annul) case (op)
          // ---------------- JMP (op 6 is JMP to the upper 32 words)
          3'd0, 3'd6: begin
            case (iq[7:5])
              3'd0: cond = 1'b1;
              3'd1: cond = (x == 16'h0000);
              3'd2: cond = (x != 16'h0000);
              3'd3: cond = (y == 16'h0000);
              3'd4: cond = (y != 16'h0000);
              3'd5: cond = (x != y);
              3'd6: cond = pin_in[jmp_pin];
              default: cond = (osr_cnt < pull_thresh);
            endcase
            if (iq[7:5] == 3'd2) x_n = x - 16'd1;
            if (iq[7:5] == 3'd4) y_n = y - 16'd1;
            jump = cond;
            jump_addr = {jpage, op[1], iq[4:0]};
          end

          // ---------------- WAIT
          3'd1: begin
            case (iq[6:5])
              2'd0: done = (pin_in[iq[3:0]] == iq[7]);
              2'd1: done = (pins_rot[iq[3:0]] == iq[7]);
              2'd2: begin
                done = (flags[iq[2:0]] == iq[7]);
                if (done && iq[7]) flag_clr[iq[2:0]] = 1'b1;
              end
              default: begin
                p = pins_rot[{1'b0, iq[2:0]}];
                if (iq[3]) begin
                  // any edge: a change from the level first seen
                  done = edge_armed && (p != edge_lvl);
                  armed_n = 1'b1;
                  if (!edge_armed) edge_lvl_n = p;
                end else begin
                  done = edge_armed && (p == iq[7]);
                  armed_n = p != iq[7];
                end
              end
            endcase
            // An armed WAKE condition also finishes the wait
            if (!done && wake[5] && cc_true) done = 1'b1;
            trapped = !done && iq[4] && (to_cnt == timeout);
          end

          // ---------------- IN
          3'd2: begin
            data = source(iq[7:5]) & nmask(n_ins);
            if (in_right) begin
              wide = ({16'h0000, isr} >> n_ins) | ({16'h0000, data} << (5'd16 - n_ins));
            end else begin
              wide = ({16'h0000, isr} << n_ins) | {16'h0000, data};
            end
            cnt_sum = {1'b0, isr_cnt} + {1'b0, n_ins};
            if (cnt_sum > 6'd16) cnt_sum = 6'd16;
            if (autopush && cnt_sum >= {1'b0, push_thresh}) begin
              if (rx_full) begin
                done = 1'b0;
              end else begin
                rx_push = 1'b1;
                rx_data = wide[15:0];
                isr_n = 16'h0000;
                isr_cnt_n = 5'd0;
              end
            end else begin
              isr_n = wide[15:0];
              isr_cnt_n = cnt_sum[4:0];
            end
            if (done && crc_in && n_ins == 5'd1) begin
              crc_w = crc_step32(crc, crc_x, crcpoly, crcpoly_x, crc32, data[0]);
              crc_n = crc_w[31:16];
              crc_x_n = crc_w[15:0];
            end
          end

          // ---------------- OUT
          3'd3: begin
            if (autopull && osr_cnt >= pull_thresh) begin
              if (tx_empty) begin
                done = 1'b0;
              end else begin
                src = tx_head;
                base_cnt = 5'd0;
                tx_pop = 1'b1;
              end
            end else begin
              src = osr;
              base_cnt = osr_cnt;
            end
            if (done) begin
              if (out_right) begin
                data = src & nmask(n_ins);
                wide = {16'h0000, src} >> n_ins;
                osr_n = wide[15:0];
              end else begin
                wide = {16'h0000, src} << n_ins;
                data = wide[31:16];
                osr_n = wide[15:0];
              end
              cnt_sum = {1'b0, base_cnt} + {1'b0, n_ins};
              if (cnt_sum > 6'd16) cnt_sum = 6'd16;
              osr_cnt_n = cnt_sum[4:0];
              wmask = nmask(n_ins);
              case (iq[7:5])
                3'd0: begin
                  i_out_mask = rotl16(wmask, out_base);
                  i_out_val  = rotl16(data & wmask, out_base);
                end
                3'd1: x_n = data;
                3'd2: y_n = data;
                3'd4: begin
                  i_oe_mask = rotl16(wmask, out_base);
                  i_oe_val  = rotl16(data & wmask, out_base);
                end
                3'd5: begin
                  jump = 1'b1;
                  jump_addr = {jpage, data[5:0]};
                end
                3'd6: begin
                  isr_n = data;
                  isr_cnt_n = n_ins;
                end
                default: ;
              endcase
              if (crc_out && n_ins == 5'd1) begin
                crc_w = crc_step32(crc, crc_x, crcpoly, crcpoly_x, crc32, data[0]);
                crc_n = crc_w[31:16];
                crc_x_n = crc_w[15:0];
              end
            end
          end

          // ---------------- PUSH / PULL; v5: MPUT / MGET (bit 4 set)
          3'd4: begin
            if (iq[4]) begin
              // the MAC: wait while it is busy, else one tick
              done = cop_ready;
              if (!iq[7]) cop_we = cop_ready;
              else if (cop_ready) begin
                case (iq[6:5])
                  2'd0: x_n = cop_q;
                  2'd1: y_n = cop_q;
                  2'd2: begin
                    isr_n = cop_q;
                    isr_cnt_n = 5'd16;
                  end
                  default: begin
                    osr_n = cop_q;
                    osr_cnt_n = 5'd0;
                  end
                endcase
              end
            end else if (!iq[7]) begin
              if (iq[6] && isr_cnt < push_thresh) begin
                // if-full and not full: nothing to do
              end else if (rx_full) begin
                if (iq[5]) begin
                  done = 1'b0;
                end else begin
                  isr_n = 16'h0000;
                  isr_cnt_n = 5'd0;
                  rx_ovf_n = 1'b1;
                  ev_rx_ovf = 1'b1;
                end
              end else begin
                rx_push = 1'b1;
                rx_data = isr;
                isr_n = 16'h0000;
                isr_cnt_n = 5'd0;
              end
            end else begin
              if (iq[6] && osr_cnt < pull_thresh) begin
                // if-empty and not empty: nothing to do
              end else if (tx_empty) begin
                if (iq[5]) begin
                  done = 1'b0;
                end else begin
                  osr_n = x;
                  osr_cnt_n = 5'd0;
                end
              end else begin
                osr_n = tx_head;
                osr_cnt_n = 5'd0;
                tx_pop = 1'b1;
              end
            end
          end

          // ---------------- MOV
          3'd5: begin
            v = source(iq[2:0]);
            if (iq[4:3] == 2'd1) v = ~v;
            else if (iq[4:3] == 2'd2) v = bitrev16(v);
            wmask = nmask(out_count);
            case (iq[7:5])
              3'd0: begin
                i_out_mask = rotl16(wmask, out_base);
                i_out_val  = rotl16(v & wmask, out_base);
                if (iq[4:3] == 2'd3) i_late = i_out_mask;  // mov pins, src late
              end
              // op 3 with X or Y: add (mov x, x + src)
              3'd1: x_n = (iq[4:3] == 2'd3) ? x + v : v;
              3'd2: y_n = (iq[4:3] == 2'd3) ? y + v : v;
              // v5 S2: op 3 (`mov crc, crc swap`) exchanges V and H
              3'd3: if (iq[4:3] == 2'd3) begin
                      crc_n = crc_x;
                      crc_x_n = crc;
                    end else crc_n = v;
              3'd4: begin
                i_oe_mask = rotl16(wmask, out_base);
                i_oe_val  = rotl16(v & wmask, out_base);
              end
              3'd5: begin
                jump = 1'b1;
                jump_addr = {jpage, v[5:0]};
              end
              3'd6: begin
                isr_n = v;
                isr_cnt_n = 5'd0;
              end
              default: begin
                osr_n = v;
                osr_cnt_n = 5'd0;
              end
            endcase
          end

          // ---------------- SET
          3'd7: begin
            wmask = nmask(set_count);
            case (iq[7:5])
              3'd0: begin
                i_out_mask = rotl16(wmask, set_base);
                i_out_val  = rotl16({11'd0, iq[4:0]} & wmask, set_base);
              end
              3'd1: x_n = {11'd0, iq[4:0]};
              3'd2: y_n = {11'd0, iq[4:0]};
              3'd3: begin
                if (iq[4]) flag_clr[iq[2:0]] = 1'b1;
                else flag_set[iq[2:0]] = 1'b1;
              end
              3'd4: begin
                i_oe_mask = rotl16(wmask, set_base);
                i_oe_val  = rotl16({11'd0, iq[4:0]} & wmask, set_base);
              end
              3'd6: skip = cc_true;  // SKIP: cancel the next instruction, if cond
              default: ;             // 5 (WAKE), 7 (PAGE, v5) are handled at completion
            endcase
          end

          default: ;
        endcase

        // Side-set wins over the instruction's own pin write
        smask = rotl16(nmask({3'b000, side_count}), side_base);
        sval  = rotl16({11'd0, side_val} & nmask({3'b000, side_count}), side_base);
        if (side_pindir) begin
          out_mask = i_out_mask;
          out_val  = i_out_val;
          late_val = i_late;
          oe_mask  = i_oe_mask | smask;
          oe_val   = (i_oe_val & ~smask) | sval;
        end else begin
          out_mask = i_out_mask | smask;
          out_val  = (i_out_val & ~smask) | sval;
          late_val = i_late & ~smask;
          oe_mask  = i_oe_mask;
          oe_val   = i_oe_val;
        end

        // Differential pair: pin OUT_BASE+1 follows OUT_BASE, value inverted
        f_om_pre = out_mask;
        f_em_pre = oe_mask;
        if (diff) begin
          // Only the adjacent pin is selected by mm. Wire each candidate
          // directly from its neighbour to avoid a chip-wide reduction.
          mm = dp_mm;
          if (dp_out) begin
            out_mask = out_mask | mm;
            out_val  = (out_val & ~mm) | (~{out_val[14:0], out_val[15]} & mm);
            late_val = (late_val & ~mm) | ({late_val[14:0], late_val[15]} & mm);
          end
          if (dp_oe) begin
            oe_mask = oe_mask | mm;
            oe_val  = (oe_val & ~mm) | ({oe_val[14:0], oe_val[15]} & mm);
          end
        end

        if (done) begin
          if (jump) pc_n = jump_addr;
          else pc_n = pc_inc1;
          delay_n = retire_delay;
          to_cnt_n = 16'h0000;
          armed_n = 1'b0;
          stalled_n = 1'b0;
          // WAKE arms its condition for the next instruction only
          wake_n = (!annul && op == 3'd7 && iq[7:5] == 3'd5) ? {1'b1, iq[4:0]} : 6'd0;
          // v5 1b: PAGE (SET destination 7, a NOP in v4) arms a page for the
          // next instruction's jump, like WAKE
          page_n = (!annul && op == 3'd7 && iq[7:5] == 3'd7) ? {1'b1, iq[2:0]} : 4'd0;
          annul_n = skip;
        end else if (trapped) begin
          pc_n = trap_addr;
          delay_n = 5'd0;
          to_cnt_n = 16'h0000;
          armed_n = 1'b0;
          timed_out_n = 1'b1;
          ev_timed_out = 1'b1;
          stalled_n = 1'b1;
          wake_n = 6'd0;
          page_n = 4'd0;
        end else begin
          to_cnt_n = to_cnt + 16'd1;
          stalled_n = 1'b1;
        end
      end
    end
  end

  // ---------------------------------------------------------------------
  // State update. Host writes come last so they win.

  always @(posedge clk) begin
    if (!rst_n) begin
      clkdiv <= 16'h0000;
      prog <= 16'hFC00;
      pinmap <= 16'h0000;
      pincfg <= 16'h0000;
      shiftcfg <= 16'h0000;
      crcpoly_x <= 16'h0000;
      crc_x <= 16'h0000;
      timeout <= 16'hFFFF;
      trap <= 15'd0;
      crcpoly <= 16'h0000;
      crc <= 16'h0000;
      x <= 16'h0000;
      y <= 16'h0000;
      pc <= 9'd0;
      page <= 4'd0;
      delay <= 5'd0;
      isr <= 16'h0000;
      isr_cnt <= 5'd0;
      osr <= 16'h0000;
      osr_cnt <= 5'd16;
      armed <= 1'b0;
      edge_sel <= 5'd0;
      edge_lvl <= 1'b0;
      to_cnt <= 16'h0000;
      time_cnt <= 16'h0000;
      divcnt <= 16'h0000;
      div_hit <= 1'b1;
      stalled <= 1'b0;
      timed_out <= 1'b0;
      rx_ovf <= 1'b0;
      tx_ovf <= 1'b0;
      pop_armed <= 1'b0;
      wake <= 6'd0;
      annul <= 1'b0;
      iv <= 1'b0;
      trap_fill <= 1'b1; // reset reads word zero, the reset trap address
      bottom_fill <= 1'b0;
      page_prefix <= 1'b0;
    end else begin
      // A fast jump selects an already registered word, holds the current
      // instruction (self), or accepts the sequential prefetch. Stalls and
      // delay ticks keep iq until the instruction at PC is needed.
      if (take_trap) iq <= trap_iq;
      else if (take_bottom) iq <= bottom_iq;
      else if (!iv || (f_eval && done && !take_self)) iq <= instr;
      iv <= !(restart || reload_trap || trap_fill || bottom_fill || redirect);
      trap_fill <= reload_trap;
      bottom_fill <= trap_fill && !reload_trap;
      if (trap_fill && !freeze) trap_iq <= instr;
      if (bottom_fill && !freeze) bottom_iq <= instr;
      if (restart) page_prefix <= 1'b0;
      else if (f_eval && (done || trapped)) page_prefix <= op == 3'd7 && iq[7:5] == 3'd7;
      if (host_load) pop_armed <= (rx_count != 3'd0);
      else if (host_commit) pop_armed <= 1'b0;
      if (dma_pop || flush) pop_armed <= 1'b0;  // the snapshot's head is gone

      if (restart) begin
        pc <= 9'd0;
        page <= 4'd0;
        delay <= 5'd0;
        isr <= 16'h0000;
        isr_cnt <= 5'd0;
        osr <= 16'h0000;
        osr_cnt <= 5'd16;
        armed <= 1'b0;
        edge_lvl <= 1'b0;
        to_cnt <= 16'h0000;
        time_cnt <= 16'h0000;
        stalled <= 1'b0;
        wake <= 6'd0;
        annul <= 1'b0;
      end else begin
        x <= x_n;
        y <= y_n;
        crc <= crc_n;
        crc_x <= crc_x_n;
        pc <= pc_n;
        delay <= delay_n;
        isr <= isr_n;
        isr_cnt <= isr_cnt_n;
        osr <= osr_n;
        osr_cnt <= osr_cnt_n;
        armed <= armed_n;
        if (f_eval && armed_n) edge_sel <= wait_sel;
        edge_lvl <= edge_lvl_n;
        to_cnt <= to_cnt_n;
        time_cnt <= time_n;
        stalled <= stalled_n;
        wake <= wake_n;
        page <= page_n;
        annul <= annul_n;
      end
      divcnt  <= divcnt_d;
      div_hit <= divcnt_d >= clkdiv_d;

      // v5 S2: the sticky bits. A write-1 clear in the clock the engine
      // raises the bit leaves it set: the new event wins. (v4: the clear won.)
      timed_out <= (timed_out & ~(hw[R_STATUS] && wdata[12])) | ev_timed_out;
      rx_ovf    <= (rx_ovf & ~(hw[R_STATUS] && wdata[13])) | ev_rx_ovf;

      // v5: a host write that meets a DMA word landing is lost, as if full
      if (host_push && (!host_tx_room || dma_push)) tx_ovf <= 1'b1;

      // v5 S2: with BANK.EXT the block's offsets 7 and 8 are the CRC's low
      // halves; written last, so the host wins
      if (hwx[0]) crcpoly_x <= wdata;
      if (hwx[1]) crc_x <= wdata;

      if (hw[R_CLKDIV])  clkdiv <= wdata;
      if (hw[R_PROG])    prog <= wdata;
      if (hw[R_PINMAP]) begin
        pinmap <= wdata;
        if (wdata[15:12] != in_base) armed <= 1'b0;
      end
      if (hw[R_PINCFG])  pincfg <= wdata & 16'hF7FF;
      if (hw[R_SHIFT])   shiftcfg <= wdata;
      if (hw[R_TIMEOUT]) timeout <= wdata;
      if (hw[R_TRAP])    trap <= wdata[14:0];
      if (hw[R_CRCPOLY]) crcpoly <= wdata;
      if (hw[R_CRC])     crc <= wdata;
      if (hw[R_X])       x <= wdata;
      if (hw[R_Y])       y <= wdata;
      if (hw[R_STATUS] && wdata[14]) tx_ovf <= 1'b0;
    end
  end

  // ---------------------------------------------------------------------
  // Host read port

  always @(*) begin
    if (ext) rdata = (off == R_CRCPOLY) ? crcpoly_x : (off == R_CRC) ? crc_x : 16'h0000;
    else case (off)
      R_CLKDIV:  rdata = clkdiv;
      R_PROG:    rdata = prog;
      R_PINMAP:  rdata = pinmap;
      R_PINCFG:  rdata = pincfg;
      R_SHIFT:   rdata = shiftcfg;
      R_TIMEOUT: rdata = timeout;
      R_TRAP:    rdata = {1'b0, trap};
      R_CRCPOLY: rdata = crcpoly;
      R_CRC:     rdata = crc;
      R_X:       rdata = x;
      R_Y:       rdata = y;
      R_ISR:     rdata = isr;
      R_OSR:     rdata = osr;
      R_STATUS:  rdata = {pc[5], tx_ovf, rx_ovf, timed_out, stalled, rx_count, tx_count, pc[4:0]};
      R_TIME:    rdata = time_cnt;
      default:   rdata = (rx_count == 3'd0) ? 16'h0000 : rx_head;
    endcase
  end

  // sel and we are read only by the formal block below (hw carries them)
  wire _unused_bus = &{1'b0, sel, we};

  // ---------------------------------------------------------------------
  // Formal properties (formal/run.sh proves these with BMC and k-induction)

`ifdef FORMAL
  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) if (!f_past_valid) assume (!rst_n);

  wire f_host_status_w = sel && we && off == R_STATUS;

  always @(posedge clk) if (f_past_valid && $past(dma_pop || flush))
    assert (!pop_armed);

  // The DMA contract, proven in pe_dma (v5: a DMA word may land with a host
  // write, which then counts as an overflow)
  always @(*) begin
    assume (!(dma_push && tx_count == 3'd4));
    assume (!(dma_pop && (rx_count == 3'd0 || host_commit)));
    // freeze, restart and step come from different host writes in the
    // previous clock (pe_core), one per clock
    assume (!(freeze && (restart || step)));
    // v5-speed: the decoded strobes name the host's access (pe_core's
    // pe_hostdec and BANK; formal/hostdec.v proves the registered decode)
    assume (hw == ((sel && !ext && we) ? (16'h0001 << off) : 16'h0000));
    assume (hwx == {sel && ext && we && off == R_CRC, sel && ext && we && off == R_CRCPOLY});
    assume (hfsel == (sel && !ext && off == R_FIFO));
  end

  // v5: the SRAM's address register (a ghost copy here), and the next PC
  wire [8:0] pc_d = restart ? 9'd0 : pc_n;
  reg [8:0] f_fetch_q;
  always @(posedge clk) f_fetch_q <= fetch_addr;
  // Track the addresses of all three registered instruction words.
  wire       iv_d = !(restart || reload_trap || trap_fill || bottom_fill || redirect);
  wire [8:0] f_seq_d = pc_d == wrap_top ? wrap_bottom : pc_d + 9'd1;
  wire [8:0] f_next = reload_trap ? trap_d : trap_fill ? wrap_bottom : iv_d ? f_seq_d : pc_d;
  reg  [8:0] f_iqa;
  reg [8:0] f_trap_tag, f_bottom_tag;
  always @(posedge clk) begin
    if (trap_fill && !freeze) f_trap_tag <= f_fetch_q;
    if (bottom_fill && !freeze) f_bottom_tag <= f_fetch_q;
    if (take_trap) f_iqa <= f_trap_tag;
    else if (take_bottom) f_iqa <= f_bottom_tag;
    else if (!iv || (f_eval && done && !take_self)) f_iqa <= f_fetch_q;
  end
  assign f_trap_iq = trap_iq;
  assign f_trap_addr = fa(trap_addr, origin);
  assign f_trap_valid = !trap_fill && !freeze;
  assign f_bottom_iq = bottom_iq;
  assign f_bottom_addr = fa(wrap_bottom, origin);
  assign f_bottom_valid = !trap_fill && !bottom_fill && !freeze;
  assign f_iq = iq;
  assign f_iv = iv;
  assign f_pcfa = fa(pc, origin);

  always @(*) begin
    if (f_past_valid) begin
      // Shift counts and FIFO levels stay in range
      assert (isr_cnt <= 5'd16);
      assert (osr_cnt <= 5'd16);
      assert (tx_count <= 3'd4);
      assert (rx_count <= 3'd4);
    end

    // FIFO discipline: never push a full FIFO or pop an empty one
    assert (!(rx_push && rx_full));
    assert (!(tx_pop && tx_empty));

    // The precomputed divider compare is always right
    if (f_past_valid && rst_n) assert (div_hit == (divcnt >= clkdiv));
    // ...and so is the fetch address the SRAM registered, and the next one
    // (v5 pipe: with the instruction register full, the SRAM holds the
    // prefetch, the next PC in sequence; empty, PC's own word)
    if (f_past_valid && rst_n) begin
      assert (f_fetch_q == fa(trap_fill ? trap_addr : bottom_fill ? wrap_bottom : iv ? pc_inc1 : pc, origin));
      if (!trap_fill && !freeze) assert (f_trap_tag == fa(trap_addr, origin));
      if (f_bottom_valid) assert (f_bottom_tag == fa(wrap_bottom, origin));
      if (trap_fill || bottom_fill) assert (!iv);
      if (page[3]) assert (page_prefix);
    end
    if (f_past_valid || !rst_n) assert (fetch_addr == (rst_n ? fa(f_next, origin_d) : 9'd0));
    // v5 pipe: the instruction register holds the word read for ORIGIN + PC,
    // and nothing is evaluated without it
    if (f_past_valid && rst_n && iv) assert (f_iqa == fa(pc, origin));
    if (tick && delay == 5'd0) assert (iv);
    if (f_past_valid && rst_n && f_eval && jump) assert (refetch_op || (fast_direct && jump_addr == direct_target));
    // v5 1b: a page lives for exactly one instruction, like WAKE
    if (tick && delay == 5'd0 && (done || trapped)
        && !(!annul && op == 3'd7 && iq[7:5] == 3'd7)) assert (page_n == 4'd0);
    if (tick && delay == 5'd0 && done && !annul && op == 3'd7 && iq[7:5] == 3'd7)
      assert (page_n == {1'b1, iq[2:0]});
    if (!(tick && delay == 5'd0)) assert (page_n == page);
    // ...and only moves a jump: the next PC is in the armed page exactly
    // when the instruction jumps
    if (tick && delay == 5'd0 && done && jump && page[3]) assert (pc_n[8:6] == page[2:0]);
    if (tick && delay == 5'd0 && done && !jump) assert (pc_n == pc_inc1);
    // the host port does nothing while BANK.EXT is set
    if (ext) assert (!host_push && !host_load && !host_commit && hw == 16'h0);
    // ...except the extension registers 7, 8 (v5 S2)
    if (ext && off != R_CRCPOLY && off != R_CRC) assert (rdata == 16'h0);
    // A frozen engine does nothing
    if (en && freeze) assert (!tick);

    // v5-speed: the early pair-rule decisions equal the masks' own test
    if (tick && delay == 5'd0 && diff) begin
      assert (dp_out == ((f_om_pre & dp_mb) != 16'h0000));
      assert (dp_oe == ((f_em_pre & dp_mb) != 16'h0000));
    end

    // Late writes only ever mark pins that are being written
    assert ((late_val & ~out_mask) == 16'h0);

    // Between ticks nothing in the engine moves and nothing leaves it
    if (!tick) begin
      assert (out_mask == 16'h0 && oe_mask == 16'h0);
      assert (flag_set == 8'h0 && flag_clr == 8'h0);
      assert (!tx_pop && !rx_push && !cop_we);
      assert (pc_n == pc && delay_n == delay && time_n == time_cnt);
      assert (x_n == x && y_n == y && crc_n == crc && crc_x_n == crc_x);
      assert (isr_n == isr && osr_n == osr && to_cnt_n == to_cnt);
    end

    // Delay ticks are inert: only the delay counter and TIME advance
    if (tick && delay != 5'd0) begin
      assert (out_mask == 16'h0 && oe_mask == 16'h0);
      assert (flag_set == 8'h0 && flag_clr == 8'h0);
      assert (!tx_pop && !rx_push);
      assert (pc_n == pc && delay_n == delay - 5'd1);
      assert (x_n == x && y_n == y && crc_n == crc && isr_n == isr && osr_n == osr);
    end

    // Cycle exactness: a completing instruction loads exactly its delay
    // field, so it occupies 1 + delay ticks; v5 pipe: except a redirect
    // with delay 0 on an enabled engine at CLKDIV 0, which loads 1
    if (f_eval && done && !(refetch_op && en && clkdiv == 16'h0 && dly == 5'd0))
      assert (delay_n == dly);
    if (f_eval && done && refetch_op && en && clkdiv == 16'h0 && dly == 5'd0)
      assert (delay_n == 5'd1);

    // A stalled instruction is retried: PC holds, no delay is started
    if (tick && delay == 5'd0 && !done && !trapped) begin
      assert (pc_n == pc && delay_n == 5'd0);
      assert (!tx_pop && !rx_push);
    end

    // v5 stage 3: an mput reaches the MAC exactly when it completes, and a
    // MAC op waits exactly while the MAC is busy
    assert (cop_we == (tick && delay == 5'd0 && !annul && op == 3'd4 && iq[4] && !iq[7] && done));
    if (tick && delay == 5'd0 && !annul && op == 3'd4 && iq[4]) assert (done == cop_ready && !trapped);

    // Only a WAIT with the T bit can trap
    if (trapped) assert (op == 3'd1 && iq[4]);

    // v4. A WAKE condition lives for exactly one instruction: any other
    // instruction that completes, or a trap, disarms it
    if (tick && delay == 5'd0 && (done || trapped)
        && !(!annul && op == 3'd7 && iq[7:5] == 3'd5)) assert (wake_n == 6'd0);
    if (tick && delay == 5'd0 && done && !annul && op == 3'd7 && iq[7:5] == 3'd5)
      assert (wake_n == {1'b1, iq[4:0]});
    // A SKIP cancels the next instruction exactly when its condition holds
    if (tick && delay == 5'd0 && !annul && op == 3'd7 && iq[7:5] == 3'd6)
      assert (annul_n == cc_true && pc_n == pc_inc1);
    // A cancelled instruction preserves the encoded delay, redirect slot and
    // side-set. It has no operation side effects.
    if (tick && delay == 5'd0 && annul) begin
      assert (done && !trapped && pc_n == pc_inc1 && delay_n == retire_delay && !annul_n);
      assert (i_out_mask == 16'h0 && i_oe_mask == 16'h0 && wake_n == 6'd0);
      assert (flag_set == 8'h0 && flag_clr == 8'h0 && !tx_pop && !rx_push && !cop_we);
      assert (x_n == x && y_n == y && crc_n == crc && crc_x_n == crc_x && isr_n == isr && osr_n == osr);
      assert (isr_cnt_n == isr_cnt && osr_cnt_n == osr_cnt && rx_ovf_n == rx_ovf);
    end
    // The annul flag only changes when an instruction is evaluated
    if (!(tick && delay == 5'd0)) assert (annul_n == annul);
    // The add form changes only its own register, by exactly the source
    if (tick && delay == 5'd0 && !annul && op == 3'd5 && iq[4:3] == 2'd3) begin
      if (iq[7:5] == 3'd1) assert (x_n == x + source(iq[2:0]) && y_n == y);
      if (iq[7:5] == 3'd2) assert (y_n == y + source(iq[2:0]) && x_n == x);
    end
  end

  // v5 S2: the CRC unit. With CRC32 = 0, V steps exactly as v4's crc_step
  // and H changes only by a swap or a host write.
  wire f_eval_ok = tick && delay == 5'd0 && !annul && done;
  wire f_swap    = f_eval_ok && op == 3'd5 && iq[7:5] == 3'd3 && iq[4:3] == 2'd3;
  wire f_step    = f_eval_ok && n_ins == 5'd1 &&
                   ((op == 3'd2 && crc_in) || (op == 3'd3 && crc_out));
  always @(*) begin
    if (!crc32 && !f_swap) assert (crc_x_n == crc_x);
    if (f_step && !crc32) assert (crc_n == crc_step(crc, crcpoly, data[0]));
    if (f_step) assert (crc_n == crc_w[31:16] && crc_x_n == crc_w[15:0]);
    if (f_swap) assert (crc_n == crc_x && crc_x_n == crc);
    if (!f_step && !f_swap && !(f_eval_ok && op == 3'd5 && iq[7:5] == 3'd3))
      assert (crc_n == crc && crc_x_n == crc_x);
    // the FCS view
    if (crc_fcs) assert (source(3'd4) == bitrev16(~crc));
    else assert (source(3'd4) == crc);
    // events come only from a trap or a dropped push
    if (ev_timed_out) assert (trapped && tick);
    if (ev_rx_ovf) assert (tick && op == 3'd4 && !iq[7] && rx_full);
  end

  always @(posedge clk) begin
    if (f_past_valid && $past(rst_n) && rst_n) begin
      // v5 S2: an event always lands, even against a write-1 clear
      if ($past(ev_timed_out)) assert (timed_out);
      if ($past(ev_rx_ovf)) assert (rx_ovf);
      // ...and a clear without an event clears
      if ($past(f_host_status_w && !ext && wdata[12]) && !$past(ev_timed_out)) assert (!timed_out);
      if ($past(f_host_status_w && !ext && wdata[13]) && !$past(ev_rx_ovf)) assert (!rx_ovf);
      // H moves only by the executor or an extension write
      if (!$past(sel && ext && we && off == R_CRC)) assert (crc_x == $past(restart ? crc_x : crc_x_n));
    end
  end

  // A woken WAIT completes on the tick its condition is seen, never earlier
  // and never without one: its own condition, or the armed WAKE condition
  wire f_own_wait = (iq[6:5] == 2'd0) ? (pin_in[iq[3:0]] == iq[7]) :
                    (iq[6:5] == 2'd1) ? (pins_rot[iq[3:0]] == iq[7]) :
                    (iq[6:5] == 2'd2) ? (flags[iq[2:0]] == iq[7]) :
                    edge_armed && (iq[3] ? (p != edge_lvl) : (p == iq[7]));
  always @(*) begin
    if (tick && delay == 5'd0 && !annul && op == 3'd1 && done)
      assert (f_own_wait || (wake[5] && cc_true));
    if (tick && delay == 5'd0 && op == 3'd1 && wake[5] && cc_true) assert (done);
  end

  always @(posedge clk) begin
    if (f_past_valid && rst_n && $past(rst_n))
      assert (iv == $past(iv_d));
    if (f_past_valid && $past(rst_n) && rst_n && !$past(restart)) begin
      // TIME counts ticks exactly
      assert (time_cnt == $past(time_cnt) + {15'd0, $past(tick)});
      // A trap enters its cached handler without a delay and raises TIMED_OUT.
      if ($past(trapped) && $past(tick)) begin
        assert (pc == $past(trap_addr));
        assert (delay == 0);
        assert (timed_out);  // v5 S2: even against a clear in the same clock
      end
      // With the divider running, consecutive ticks are CLKDIV + 1 clocks apart
      if ($past(en) && en && $past(tick)) assert (divcnt == 16'h0);
      // v5 pipe: a redirect at CLKDIV 0 never costs a lost clock: the clock
      // after it is a delay tick, which needs no instruction
      if ($past(redirect) && $past(en && clkdiv == 16'h0)) assert (delay != 5'd0 && !bubble);
    end
    if (f_past_valid && $past(rst_n) && rst_n && $past(en) && !$past(restart)
        && !$past(tick) && !$past(freeze) && !$past(bubble && div_hit) && $past(clkdiv) == clkdiv) begin
      assert (divcnt == $past(divcnt) + 16'd1);
    end
    // v5 pipe: a refill holds the divider only when it stops a tick
    if (f_past_valid && $past(rst_n) && rst_n && $past(en) && !$past(restart) && $past(bubble && div_hit))
      assert (divcnt == $past(divcnt));
    // v5: a freeze holds the divider, so it only stretches the gap between
    // ticks by one clock
    if (f_past_valid && $past(rst_n) && rst_n && $past(en) && !$past(restart) && $past(freeze))
      assert (divcnt == $past(divcnt));
  end
`endif

endmodule
