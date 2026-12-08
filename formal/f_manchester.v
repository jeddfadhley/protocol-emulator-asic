// SPDX-License-Identifier: Apache-2.0
// From reset, Manchester must be selected whenever enabled. If the selected
// pin after INV stays low on every clock, every RX_CLK toggle carries RX_EVT.
`default_nettype none
module f_manchester(input wire clk, rst_n, input wire [3:0] wr,
    input wire [15:0] wdata, pins);
  reg started = 0;
  always @(posedge clk) started <= 1;
  always @* begin
    if (!started) assume (!rst_n);
    // One host offset per clock. While enabled, this theorem is for Manchester.
    assume (wr == 0 || wr == 1 || wr == 2 || wr == 4 || wr == 8);
    if (wr[0] && wdata[4]) assume (wdata[6:5] == 2);
  end
  wire [2:0] expected, actual;
  wire [3:0] status;
  wire [15:0] readback;
  wire en;
  wire [13:0] cfg;
  wire [15:0] rate, phase;
  wire [7:0] target;
  wire last, credited, hunting, startup, overdue, last_miss;
  wire [1:0] saved;
  wire [3:0] age;
  wire waiting_zero, previous, drop_next;
  wire [2:0] count;
`ifdef REFINEMENT
  wire [13:0] d_cfg;
  wire [15:0] d_rate,d_phase;
  wire [7:0] d_target;
  wire d_last,d_credit,d_hunt,d_start,d_due,d_pending,d_valid,d_level,d_miss;
  wire d_wait,d_previous,d_drop;
  wire [3:0] d_age;
  wire [2:0] d_count;
`endif
  manchester_spec spec(
      .clk(clk), .rst_n(rst_n), .wr(wr), .wdata(wdata), .pins(pins),
      .rx(expected), .status(status), .cfg(cfg), .rate(rate), .phase(phase),
      .target(target), .last(last), .credited(credited), .hunting(hunting),
      .startup(startup), .overdue(overdue), .last_miss(last_miss), .saved(saved),
      .age(age), .waiting_zero(waiting_zero), .previous(previous),
      .drop_next(drop_next), .count(count));
  pe_line dut(.clk(clk),.rst_n(rst_n),.wr(wr),.off(2'd3),.wdata(wdata),
      .pin_in(pins),.rdata(readback),.en(en),.rx(actual)
`ifdef REFINEMENT
      , .cfg(d_cfg), .bitinc(d_rate), .phase(d_phase), .sample_at(d_target),
      .prev_in(d_last), .seen(d_credit), .man_hunt(d_hunt), .man_start(d_start),
      .man_due(d_due), .man_pending(d_pending), .man_valid(d_valid),
      .man_lvl(d_level), .unlocked(d_miss), .quiet(d_age), .hold(d_wait),
      .run_val(d_previous), .stuff_pend(d_drop), .run_len(d_count)
`endif
  );
  always @* if (started) begin
    rx_pins: assert (actual == expected);
    line_enable: assert (en == cfg[4]);
    line_stat: assert (readback[2:0] == status[2:0]);
    lock_state: assert (readback[3] == status[3]);
  end
`ifdef REFINEMENT
  // Inductive strengthening. These are conclusions checked alongside RX.
  always @* if (started) begin
    assert ({cfg,rate,phase,target,last} == {d_cfg,d_rate,d_phase,d_target,d_last});
    assert ({credited,hunting,startup,overdue,last_miss,age} ==
            {d_credit,d_hunt,d_start,d_due,d_miss,d_age});
    assert ((saved != 0) == d_pending);
    if (d_pending) assert (saved[1] == d_valid);
    if (saved[1]) assert (saved[0] == d_level);
    assert ({waiting_zero,previous,drop_next,count} ==
            {d_wait,d_previous,d_drop,d_count});
    assert (!overdue || saved != 0);
    assert (!startup || saved == 0);
    assert (!cfg[4] || cfg[6:5] == 2);
  end
`endif

  reg always_low, previous_toggle;
  always @(posedge clk) begin
    if (!rst_n) begin
      always_low <= 1;
      previous_toggle <= 0;
    end else begin
      always_low <= always_low && !(pins[cfg[3:0]] ^ cfg[7]);
      previous_toggle <= actual[1];
    end
  end
  always @* if (started && always_low) begin
    assert (!last && !saved[1]);
    if (previous_toggle != actual[1]) low_line_event: assert (actual[2]);
  end

  // Three complete nominal bit periods at 32 clocks per bit, slower than the review vectors.
  reg [6:0] steady = 0;
  reg [1:0] deliveries = 0;
  reg last_toggle;
  always @(posedge clk) begin
    last_toggle <= actual[1];
    if (!rst_n || cfg != 14'h50 || rate != 16'h0800 || wr != 0) begin
      steady <= 0;
      deliveries <= 0;
    end else begin
      if (steady < 96) steady <= steady + 1'b1;
      if (steady != 0 && last_toggle != actual[1] && !actual[2] && deliveries < 3)
        deliveries <= deliveries + 1'b1;
    end
    three_periods: cover (steady == 96 && deliveries == 3);
  end
endmodule
