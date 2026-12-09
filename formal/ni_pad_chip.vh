// Clocking. One solver step per clock (default): the chip is tt_x and
// harness flip-flops are plain rising-edge ones. With NI_HALF one step per
// half clock: the including module toggles clk on $global_clock; with
// NI_XH the chip is tt_xh (see formal/ni_pad.sh), whose flip-flops update
// on the steps flagged ni_rise/ni_fall, and the harness's own rising-edge
// flip-flops must do the same, so they are written `NI_POSEDGE.
`ifdef NI_XH
`define NI_TT tt_xh
`define NI_TT_PH .ni_rise(!clk), .ni_fall(clk),
`define NI_POSEDGE always @($global_clock) if (!clk)
`else
`define NI_TT tt_x
`define NI_TT_PH
`define NI_POSEDGE always @(posedge clk)
`endif

// v5 pipe: an engine evaluates its instruction register iq (loaded from the
// cut memory output a clock after the read), so each view decodes iq.
//
// Macros shared by the pad-level proofs: one chip (tt_x, built by
// formal/ni_pad.sh) with its three engine views (ni_pad_lib.v; v5 stage 4) and its pin
// opportunities. NI_CHIP(C, ...) declares wires named C_<signal>; it uses
// clk, rst_n and the host bus wires bus_we/bus_re/bus_rc/bus_addr of the
// including module.
//
// C_cn<E> is the ISA's cancellation, kept by the harness, not read from the
// RTL: an instruction is cancelled when the instruction evaluated just
// before it was a SKIP that was not itself cancelled and whose condition
// held (isa.md 2.5). Restart clears it. The RTL's ANNUL flip-flop is
// asserted equal to it in formal/ni_pad.v.
//
// Opportunities (the half clocks in which a pad MAY change): opp_pos, pins
// that may change after the rising edge that ends this clock; opp_neg,
// after the falling edge in the middle of the next clock (a `late` write);
// opp_oe, output enables (rising edge only). The host terms: a write to
// PIN_OUT, PIN_SET or PIN_CLR may change any pin's value; a write to
// PIN_OUT clears every pin's late flag, so it cancels all late changes;
// PIN_SET/PIN_CLR clear only their own bits, so late changes of other pins
// survive and the whole late footprint is kept.
`define NI_VIEW(C, E, INSTR) \
  ni_eview v_``C``E ( \
      .tick(C``_e``E``_tick), .delay(C``_e``E``_delay), .instr(INSTR), .cancel(C``_cn``E), \
      .armed(C``_e``E``_armed), .edge_lvl(C``_e``E``_edge_lvl), \
      .edge_sel(C``_e``E``_edge_sel), \
      .wake(C``_e``E``_wake), .pinmap(C``_e``E``_pinmap), .pincfg(C``_e``E``_pincfg), \
      .shiftcfg(C``_e``E``_shiftcfg), .x(C``_e``E``_x), .y(C``_e``E``_y), .osr(C``_e``E``_osr), \
      .isr(C``_e``E``_isr), .crc(C``_e``E``_crc), .time_cnt(C``_e``E``_time_cnt), \
      .osr_cnt(C``_e``E``_osr_cnt), .isr_cnt(C``_e``E``_isr_cnt), .tx_count(C``_e``E``_tx_count), \
      .rx_count(C``_e``E``_rx_count), .tx_head(C``_e``E``_tx_head), .pin_in(C``_e``E``_pin_in), \
      .flags(C``_flags), .cop_ready(C``_e``E``_cop_ready), .eval(C``_ev``E), .fe(C``_fe``E), .fl(C``_fl``E), .fo(C``_fo``E), \
      .ctl(C``_ctl``E), .is_skip(C``_skip``E), .skip_cond(C``_sc``E), .shift_op(C``_shop``E), .env_wake(C``_envw``E), \
      .cond_jmp(C``_cj``E), .pc_write(C``_pcw``E), .dec(C``_dec``E), .env(C``_env``E)); \
  `NI_POSEDGE \
    if (!rst_n || C``_restart[E]) C``_cn``E <= 1'b0; \
    else if (C``_ev``E) C``_cn``E <= C``_skip``E && !C``_cn``E && C``_sc``E;

`define NI_ENG_WIRES(C, E) \
  wire        C``_e``E``_tick, C``_e``E``_done, C``_e``E``_trapped, C``_e``E``_jump, C``_e``E``_annul; \
  wire        C``_e``E``_cop_ready; \
  wire        C``_e``E``_div_hit, C``_e``E``_stalled, C``_e``E``_armed, C``_e``E``_edge_lvl; \
  wire [4:0]  C``_e``E``_delay, C``_e``E``_osr_cnt, C``_e``E``_isr_cnt; \
  wire [4:0]  C``_e``E``_edge_sel; \
  wire [8:0]  C``_e``E``_jump_addr, C``_e``E``_pc; \
  wire [14:0] C``_e``E``_trap; \
  wire [5:0]  C``_e``E``_wake; \
  wire [3:0]  C``_e``E``_page; \
  wire [15:0] C``_e``E``_time_cnt, C``_e``E``_to_cnt, C``_e``E``_divcnt, C``_e``E``_clkdiv; \
  wire [15:0] C``_e``E``_prog, C``_e``E``_pinmap, C``_e``E``_pincfg, C``_e``E``_timeout; \
  wire [15:0] C``_e``E``_smask, C``_e``E``_x, C``_e``E``_y, C``_e``E``_osr, C``_e``E``_isr; \
  wire [15:0] C``_e``E``_tx_head, C``_e``E``_crc, C``_e``E``_out_mask, C``_e``E``_late_val; \
  wire [15:0] C``_e``E``_oe_mask; \
  wire [15:0] C``_e``E``_shiftcfg; \
  wire [15:0] C``_e``E``_pin_in; \
  wire        C``_e``E``_iv, C``_e``E``_trap_fill, C``_e``E``_bottom_fill, C``_e``E``_page_prefix; \
  wire [15:0] C``_e``E``_iq, C``_e``E``_trap_iq, C``_e``E``_bottom_iq; \
  wire [2:0]  C``_e``E``_tx_count, C``_e``E``_rx_count; \
  wire        C``_ev``E, C``_ctl``E, C``_skip``E, C``_sc``E, C``_shop``E, C``_envw``E, C``_cj``E, C``_pcw``E; \
  reg         C``_cn``E; \
  wire [15:0] C``_fe``E, C``_fl``E, C``_fo``E; \
  wire [31:0] C``_dec``E; \
  wire [7:0]  C``_env``E;

`define NI_ENG_PORTS(C, E) \
  .e``E``_tick(C``_e``E``_tick), .e``E``_delay(C``_e``E``_delay), .e``E``_done(C``_e``E``_done), \
  .e``E``_trapped(C``_e``E``_trapped), .e``E``_jump(C``_e``E``_jump), \
  .e``E``_jump_addr(C``_e``E``_jump_addr), .e``E``_annul(C``_e``E``_annul), .e``E``_pc(C``_e``E``_pc), \
  .e``E``_page(C``_e``E``_page), \
  .e``E``_time_cnt(C``_e``E``_time_cnt), .e``E``_to_cnt(C``_e``E``_to_cnt), \
  .e``E``_divcnt(C``_e``E``_divcnt), .e``E``_div_hit(C``_e``E``_div_hit), \
  .e``E``_stalled(C``_e``E``_stalled), .e``E``_clkdiv(C``_e``E``_clkdiv), .e``E``_prog(C``_e``E``_prog), \
  .e``E``_pinmap(C``_e``E``_pinmap), .e``E``_pincfg(C``_e``E``_pincfg), \
  .e``E``_shiftcfg(C``_e``E``_shiftcfg), .e``E``_timeout(C``_e``E``_timeout), .e``E``_trap(C``_e``E``_trap), \
  .e``E``_smask(C``_e``E``_smask), .e``E``_wake(C``_e``E``_wake), .e``E``_armed(C``_e``E``_armed), \
  .e``E``_edge_lvl(C``_e``E``_edge_lvl), .e``E``_x(C``_e``E``_x), .e``E``_y(C``_e``E``_y), \
  .e``E``_edge_sel(C``_e``E``_edge_sel), \
  .e``E``_osr(C``_e``E``_osr), .e``E``_isr(C``_e``E``_isr), .e``E``_osr_cnt(C``_e``E``_osr_cnt), \
  .e``E``_isr_cnt(C``_e``E``_isr_cnt), .e``E``_tx_count(C``_e``E``_tx_count), \
  .e``E``_rx_count(C``_e``E``_rx_count), .e``E``_tx_head(C``_e``E``_tx_head), .e``E``_crc(C``_e``E``_crc), \
  .e``E``_out_mask(C``_e``E``_out_mask), .e``E``_late_val(C``_e``E``_late_val), \
  .e``E``_oe_mask(C``_e``E``_oe_mask), .e``E``_cop_ready(C``_e``E``_cop_ready), \
  .e``E``_pin_in(C``_e``E``_pin_in), .e``E``_iv(C``_e``E``_iv), .e``E``_iq(C``_e``E``_iq), \
  .e``E``_trap_fill(C``_e``E``_trap_fill), .e``E``_trap_iq(C``_e``E``_trap_iq), \
  .e``E``_bottom_fill(C``_e``E``_bottom_fill), .e``E``_bottom_iq(C``_e``E``_bottom_iq), \
  .e``E``_page_prefix(C``_e``E``_page_prefix)

// v5 stages 3 and 5: the extension units' outputs cut by formal/ni_pad.sh
// (NI_XCUT), fed from one free word X per chip: the MAC's result, busy bit,
// owner, enable, accumulator and packet-RAM request; each line decoder's
// enable, decoded pins 12-14 and register read data.
`define NI_XW 148
`define NI_XPORTS(X) \
  .in_mac_q(X[15:0]), .in_mac_busy(X[16]), .in_mac_owner(X[18:17]), .in_mac_en(X[19]), \
  .in_mac_acc(X[59:20]), .in_mac_req(X[60]), .in_mac_we(X[61]), .in_mac_addr(X[71:62]), \
  .in_mac_wd(X[87:72]), \
  .in_len0(X[88]), .in_len1(X[89]), .in_len2(X[90]), \
  .in_lrx0(X[93:91]), .in_lrx1(X[96:94]), .in_lrx2(X[99:97]), \
  .in_lrd0(X[115:100]), .in_lrd1(X[131:116]), .in_lrd2(X[147:132])

`define NI_CHIP(C, WD, UI, UIO, PRAM, MISO, I0, I1, I2, XF) \
  `NI_ENG_WIRES(C, 0) \
  `NI_ENG_WIRES(C, 1) \
  `NI_ENG_WIRES(C, 2) \
  wire [7:0]  C``_uo, C``_uio, C``_uoe; \
  wire [15:0] C``_pin_out, C``_pin_oe, C``_pin_late, C``_pin_neg, C``_pin_pad, C``_pin_in; \
  wire [2:0]  C``_ctrl, C``_imem_sel, C``_freeze; \
  wire        C``_ctrl2; \
  wire [1:0]  C``_bank; \
  wire [7:0]  C``_flags; \
  wire [2:0]  C``_restart, C``_step; \
  wire [8:0]  C``_fetch0, C``_fetch1, C``_fetch2; \
  wire [15:0] C``_dma0, C``_dma1; \
  `NI_TT chip_``C ( \
      `NI_TT_PH \
      .ui_in(UI), .uo_out(C``_uo), .uio_in(UIO), .uio_out(C``_uio), .uio_oe(C``_uoe), \
      .ena(1'b1), .clk(clk), .rst_n(rst_n), \
      .bus_we(bus_we), .bus_re(bus_re), .bus_rc(bus_rc), .bus_pre(bus_pre), .bus_addr(bus_addr), \
      .bus_wdata(WD), .miso(MISO), .in_pram_rdata(PRAM), .in_instr0(I0), .in_instr1(I1), \
      .in_instr2(I2), `NI_XPORTS(XF), \
      `NI_ENG_PORTS(C, 0), `NI_ENG_PORTS(C, 1), `NI_ENG_PORTS(C, 2), \
      .c_pin_out(C``_pin_out), .c_pin_oe(C``_pin_oe), .c_pin_late(C``_pin_late), \
      .c_pin_neg(C``_pin_neg), .c_pin_pad(C``_pin_pad), .c_pin_in(C``_pin_in), .c_ctrl(C``_ctrl), \
      .c_ctrl2(C``_ctrl2), .c_flags(C``_flags), .c_restart(C``_restart), .c_step(C``_step), \
      .c_fetch0(C``_fetch0), .c_fetch1(C``_fetch1), .c_fetch2(C``_fetch2), \
      .c_dma0(C``_dma0), .c_dma1(C``_dma1), .c_imem_sel(C``_imem_sel), .c_bank(C``_bank), \
      .c_freeze(C``_freeze)); \
  `NI_VIEW(C, 0, C``_e0_iq) \
  `NI_VIEW(C, 1, C``_e1_iq) \
  `NI_VIEW(C, 2, C``_e2_iq) \
  wire        C``_hval = rst_n && bus_we && (bus_addr == 7'h63 || bus_addr == 7'h66 || bus_addr == 7'h67); \
  wire        C``_hout = rst_n && bus_we && bus_addr == 7'h63; \
  wire        C``_hoe  = rst_n && bus_we && bus_addr == 7'h64; \
  wire [15:0] C``_opp_pos = C``_fe0 | C``_fe1 | C``_fe2 | {16{C``_hval || !rst_n}}; \
  wire [15:0] C``_opp_neg = (rst_n && !C``_hout) ? (C``_fl0 | C``_fl1 | C``_fl2) : 16'h0; \
  wire [15:0] C``_opp_oe  = C``_fo0 | C``_fo1 | C``_fo2 | {16{C``_hoe || !rst_n}}; \
  wire [14:0] C``_pad = {C``_uo[6:0], C``_uio};

// THE CLAIM at the pads, for two chips a and b in a harness that steps in
// half clocks (clk toggles on $global_clock, inputs held for a whole
// clock). In every half clock from the first one after reset, each pad
// (uo_out[6:0], uio_out[7:0]) and each output enable (uio_oe[7:0]) of
// EITHER chip changes only on a pin in Opp of chip a: after a rising edge,
// opp_pos/opp_oe of the clock that just ended; after a falling edge,
// opp_neg, plus an early value on a GPIO released on the preceding rise.
// The raw data must hold on release and equal PIN_OUT after the fall. The harness also
// asserts a_opp_* == b_opp_*, so Opp is one set for both chips.
`define NI_PAD_CLAIM \
  reg [15:0] opp_pos_q, opp_neg_q, opp_oe_q; \
  `NI_POSEDGE begin \
    opp_pos_q <= a_opp_pos; \
    opp_neg_q <= a_opp_neg; \
    opp_oe_q  <= a_opp_oe; \
  end \
  reg [14:0] pad_a_q, pad_b_q; \
  reg [7:0]  oe_a_q, oe_b_q, release_a_q, release_b_q; \
  reg [1:0]  f_half = 2'd0; \
  always @($global_clock) begin \
    pad_a_q <= a_pad; \
    pad_b_q <= b_pad; \
    release_a_q <= oe_a_q & ~a_uoe; \
    release_b_q <= oe_b_q & ~b_uoe; \
    oe_a_q  <= a_uoe; \
    oe_b_q  <= b_uoe; \
    if (f_half != 2'd3) f_half <= f_half + 2'd1; \
  end \
  wire [14:0] chg_a  = a_pad ^ pad_a_q; \
  wire [14:0] chg_b  = b_pad ^ pad_b_q; \
  wire [7:0]  chg_oe = (a_uoe ^ oe_a_q) | (b_uoe ^ oe_b_q); \
  always @(*) begin \
    if (f_half >= 2'd2) begin \
      if (clk) begin \
        assert (((chg_a | chg_b) & ~opp_pos_q[14:0]) == 15'h0); \
        assert ((chg_oe & ~opp_oe_q[7:0]) == 8'h0); \
        if (f_half == 3) begin \
          assert ((chg_a[7:0] & oe_a_q & ~a_uoe) == 0); \
          assert ((chg_b[7:0] & oe_b_q & ~b_uoe) == 0); \
        end \
      end else begin \
        assert ((chg_a & ~(opp_neg_q[14:0] | {7'd0, release_a_q & opp_pos_q[7:0]})) == 0); \
        assert ((chg_b & ~(opp_neg_q[14:0] | {7'd0, release_b_q & opp_pos_q[7:0]})) == 0); \
        assert (a_uio == a_pin_out[7:0] && b_uio == b_pin_out[7:0]); \
        assert (chg_oe == 8'h0); \
        assert (a_pin_neg == a_pin_out && b_pin_neg == b_pin_out); \
      end \
    end \
  end
