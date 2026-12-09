`default_nettype none
`timescale 1ns / 1ps

// Data microscope (docs/data-microscope.md): two copies of the routed
// gate-level netlist on one clock and one reset. pair.py drives the same host
// accesses into both; only the data differs (MOSI during data bytes, input
// pins, packet-RAM words). pair_mon.vh (made by tools/microscope.py gen)
// lists every flip-flop's Q in both copies as qa/qb and the timing-state mask
// TMASK.
module tb_pair ();
  reg clk;
  reg rst_n;
  reg ena;
  reg [7:0] ui_in_a, ui_in_b, uio_in_a, uio_in_b;
  wire [7:0] uo_out_a, uio_out_a, uio_oe_a, uo_out_b, uio_out_b, uio_oe_b;

  tt_um_jeddfadhley_protocol_emu a (.ui_in(ui_in_a), .uo_out(uo_out_a), .uio_in(uio_in_a),
      .uio_out(uio_out_a), .uio_oe(uio_oe_a), .ena(ena), .clk(clk), .rst_n(rst_n));
  tt_um_jeddfadhley_protocol_emu b (.ui_in(ui_in_b), .uo_out(uo_out_b), .uio_in(uio_in_b),
      .uio_out(uio_out_b), .uio_oe(uio_oe_b), .ena(ena), .clk(clk), .rst_n(rst_n));

`include "pair_mon.vh"

  // pair.py sets `sampling` after reset. Every half clock, 1 ns after the
  // edge (zero-delay netlist: everything has settled), compare.
  reg sampling = 1'b0;
  reg [NFLOP-1:0] ever = {NFLOP{1'b0}};   // the copies differed at some sample
  integer samples = 0;                    // half clocks compared
  integer timing_diff_samples = 0;        // samples where timing state differed
  integer first_timing_diff = -1;

  wire [23:0] pa = {uio_oe_a, uio_out_a, uo_out_a};
  wire [23:0] pb = {uio_oe_b, uio_out_b, uo_out_b};
  reg  [23:0] pa_prev, pb_prev;
  integer edges_a [0:23];
  integer edges_b [0:23];
  integer same_clock [0:23];   // both copies have an edge on this pin at this sample
  integer one_side [0:23];     // only one copy has an edge: data chose whether
  integer value_diff [0:23];   // samples where the pin's values differ
  // Write opportunities. A pin can change only on a clock where an engine
  // evaluates an instruction that writes it (formal/ni_timing.v): the
  // side-set pins on every evaluation, OUT/SET/MOV pins on those
  // instructions. wt<e>[word] is the 24-bit mask (pin order of pa) of the
  // pins instruction `word` of engine e's program writes, side<e> the
  // side-set pins (pair.py fills both from the assembler and the engine's
  // configuration). An edge seen in one copy only is "moved" if the other
  // copy had no opportunity to write that pin in the clock that decided it
  // (one clock earlier); "unexplained" if the copy itself had none, a
  // self-check of this reconstruction that must stay 0.
  reg [23:0] wt0 [0:65535];
  reg [23:0] wt1 [0:65535];
  reg [23:0] wt2 [0:65535];
  reg [23:0] side0 = 24'd0, side1 = 24'd0, side2 = 24'd0;
  wire [23:0] opp_a = ({24{a_eval0}} & (side0 | wt0[a_instr0])) | ({24{a_eval1}} & (side1 | wt1[a_instr1])) |
                      ({24{a_eval2}} & (side2 | wt2[a_instr2]));
  wire [23:0] opp_b = ({24{b_eval0}} & (side0 | wt0[b_instr0])) | ({24{b_eval1}} & (side1 | wt1[b_instr1])) |
                      ({24{b_eval2}} & (side2 | wt2[b_instr2]));
  reg  [23:0] oa_now = 24'd0, ob_now = 24'd0, oa_last = 24'd0, ob_last = 24'd0;
  integer moved [0:23];
  integer unexplained [0:23];
  integer opp_diff_clocks = 0; // clocks where the copies' opportunities differ
  integer i;
  initial begin
    for (i = 0; i < 24; i = i + 1) begin
      edges_a[i] = 0; edges_b[i] = 0; same_clock[i] = 0; one_side[i] = 0;
      value_diff[i] = 0; moved[i] = 0; unexplained[i] = 0;
    end
    for (i = 0; i < 65536; i = i + 1) begin wt0[i] = 24'd0; wt1[i] = 24'd0; wt2[i] = 24'd0; end
  end

  wire [NFLOP-1:0] d = qa ^ qb;
  wire tdiff = |(d & TMASK);
  reg [23:0] ea, eb;

  always @(clk) begin
    #1;
    if (sampling) begin
      ever = ever | d;
      if (tdiff) begin
        timing_diff_samples = timing_diff_samples + 1;
        if (first_timing_diff < 0) first_timing_diff = samples;
      end
      if (clk) begin           // a new clock: last clock's opportunities
        oa_last = oa_now;
        ob_last = ob_now;
        for (i = 0; i < 24; i = i + 1) begin
          oa_now[i] = opp_a[i] === 1'b1;
          ob_now[i] = opp_b[i] === 1'b1;
        end
        if (oa_now != ob_now) opp_diff_clocks = opp_diff_clocks + 1;
      end
      if (samples > 0) begin
        ea = pa ^ pa_prev;
        eb = pb ^ pb_prev;
        for (i = 0; i < 24; i = i + 1) begin
          if (ea[i]) edges_a[i] = edges_a[i] + 1;
          if (eb[i]) edges_b[i] = edges_b[i] + 1;
          if (ea[i] && eb[i]) same_clock[i] = same_clock[i] + 1;
          if (pa[i] !== pb[i]) value_diff[i] = value_diff[i] + 1;
          if (ea[i] != eb[i]) begin
            one_side[i] = one_side[i] + 1;
            if (ea[i] ? !ob_last[i] : !oa_last[i]) moved[i] = moved[i] + 1;
            if (ea[i] ? !oa_last[i] : !ob_last[i]) unexplained[i] = unexplained[i] + 1;
          end
        end
      end
      pa_prev = pa;
      pb_prev = pb;
      samples = samples + 1;
    end
  end

  // pair.py raises `dump` at the end: write the counts for it to read.
  reg dump = 1'b0;
  integer fd;
  always @(posedge dump) begin
    fd = $fopen("pair_out.txt", "w");
    $fdisplay(fd, "samples %0d", samples);
    $fdisplay(fd, "timing_diff_samples %0d", timing_diff_samples);
    $fdisplay(fd, "first_timing_diff %0d", first_timing_diff);
    for (i = 0; i < 24; i = i + 1)
      $fdisplay(fd, "pin %0d %0d %0d %0d %0d %0d %0d %0d", i, edges_a[i], edges_b[i], same_clock[i],
                one_side[i], value_diff[i], moved[i], unexplained[i]);
    $fdisplay(fd, "opp_diff_clocks %0d", opp_diff_clocks);
    $fdisplay(fd, "ever %b", ever);
    $fclose(fd);
  end
endmodule
