/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// The shipped i2c_master program on the real engine RTL, against the I2C
// bus protocol, for one byte written with START and STOP.
//
// The host sends the same configuration writes as sw/pemu/host.py (the
// `i2c` scenario's, at CLKDIV 0 so a tick is a clock), starts the engine
// and queues one word: START, a data byte of ANY value, STOP. Both lines
// are open drain with pull-ups, and the engine sees them through the
// chip's 2-flop input synchronizer. The target answers ACK or NAK (ANY),
// pulling SDA low from the falling edge of SCL that ends the 8th data
// bit to ANY clock up to 3 after the one that ends the ACK bit. It may
// stretch the clock: after each falling edge of SCL it holds SCL low for
// ANY number of clocks up to MAXHOLD, chosen afresh at every fall
// (formal/prog/run.sh: up to 3), or, with HOLDONCE, by one stretch of ANY
// length up to MAXHOLD after every fall (run.sh: up to 8). The bus must
// then show exactly:
//
//   - idle (both lines high) until a START (SDA falls while SCL is high);
//   - exactly 9 SCL pulses; SDA never changes while SCL is high; at each
//     pulse SDA is the byte's next bit, MSB first, then (9th) the target's
//     ACK/NAK with SDA released by the engine;
//   - then SCL rises with SDA low and stays high, and SDA rises: a STOP,
//     and idle for good;
//   - timing, in ticks: START to SCL falling >= 4 (t_HD;STA), SCL low >= 5
//     (t_LOW), SCL high >= 3 (t_HIGH), SDA set up >= 4 before SCL rises
//     (t_SU;DAT), held >= 1 after it falls (t_HD;DAT), SCL high >= 4 before
//     the STOP (t_SU;STO);
//   - the engine never drives a line high (open drain) and raises no bus
//     error; the RX FIFO gets exactly {byte, ACK bit} after the 9th pulse.
module i2c_master_spec (
    input wire       clk,
    input wire [7:0] data_in,   // the byte: any value
    input wire       ack_in,    // the target ACKs (1) or NAKs (0)
    input wire [1:0] rel_in,    // ...and releases SDA this many clocks late
    input wire [3:0] hold_in    // clock stretching after this SCL fall
);
`include "i2c_master.vh"

  localparam SDA = 4, SCL = 5;
`ifndef DONE
`define DONE 240
`endif

  reg [7:0] data;
  reg       ack;
  reg [1:0] rel;
  reg       chosen = 1'b0;
  reg [3:0] hold_c;
  always @(posedge clk)
    if (!chosen) begin
      data <= data_in; ack <= ack_in; rel <= rel_in; hold_c <= hold_in; chosen <= 1'b1;
    end
`ifndef MAXHOLD
`define MAXHOLD 8
`endif
  always @(*) assume (hold_in <= `MAXHOLD);

  // ---- the host: reset, configuration writes, start, one word
  reg [7:0] cyc = 8'd0;
  always @(posedge clk) if (cyc != 8'd255) cyc <= cyc + 8'd1;
  wire rst_n   = cyc != 8'd0;
  wire in_cfg  = cyc >= 8'd1 && cyc <= CFG_N;
  wire [19:0] cw = cfg(cyc[4:0] - 5'd1);
  wire restart = cyc == CFG_N + 1;
  wire started = cyc > CFG_N + 1;
  wire push    = cyc == CFG_N + 2;
  // START, ~data, ~ack = 0 (the engine releases SDA for the ACK), STOP
  wire [15:0] word = {1'b1, ~data, 1'b0, 1'b1, 5'd0};

  wire        sel   = in_cfg || push;
  wire [3:0]  off   = in_cfg ? cw[19:16] : 4'hF;
  wire [15:0] wdata = in_cfg ? cw[15:0] : word;

  wire [8:0]  fetch_addr;   // v5: 9-bit PC
  reg  [8:0]  fetch_q = 9'd0;  // v5: the instruction SRAM's address register: the word comes a clock later
  always @(posedge clk) fetch_q <= fetch_addr;
  wire [15:0] out_mask, out_val, oe_mask, oe_val;
  wire [7:0]  flag_set;
  wire [2:0]  rx_level;
  wire [15:0] rx_word;
  wire        pop = rst_n && rx_level != 3'd0;
  reg  [1:0]  sync1 = 2'b00, sync2 = 2'b00;   // {SCL, SDA}, reset to 0

  pe_engine u_eng (
      .clk(clk), .rst_n(rst_n), .en(started || restart), .restart(restart),
      .step(1'b0), .flush(1'b0), .freeze(1'b0), .ext(1'b0), .pc_out(),  // v5: no host IMEM writes, no extension bank
      // The chip's host write decode for this engine's base register bank.
      .hw(sel ? (16'h1 << off) : 16'h0), .hwx(2'b00), .hfsel(sel && off == 4'hf),
      .sel(sel), .we(sel), .re(1'b0), .rc(1'b0), .off(off), .wdata(wdata), .rdata(),
      .fetch_addr(fetch_addr), .instr(rom(fetch_q)),
      .pin_in({10'd0, sync2, 4'd0}), .flags(8'h0),
      .out_mask(out_mask), .out_val(out_val), .late_val(), .oe_mask(oe_mask), .oe_val(oe_val),
      .flag_set(flag_set), .flag_clr(),
      .dma_push(1'b0), .dma_wdata(16'h0), .dma_pop(pop),
      .tx_level(), .rx_level(rx_level), .rx_word(rx_word),
      .cop_we(), .cop_idx(), .cop_wdata(), .cop_ready(1'b1), .cop_q(16'h0));   // v5: the MAC idle (not the owner)

  // ---- the engine's pin directions, as pe_core holds them (1 = pull low)
  reg m_sda = 1'b0, m_scl = 1'b0;
  always @(posedge clk) begin
    if (oe_mask[SDA]) m_sda <= oe_val[SDA];
    if (oe_mask[SCL]) m_scl <= oe_val[SCL];
  end

  // ---- the target, and the wired-AND bus
  reg [3:0] falls = 4'd0;         // SCL falling edges so far
  reg [3:0] hold = 4'd0;          // stretching left
  reg [2:0] after = 3'd0;         // clocks since the fall that ends the ACK
  reg       scl_p = 1'b1, sda_p = 1'b1;
  wire scl_m = !m_scl;            // SCL as the engine alone leaves it
  wire t_scl = hold != 4'd0;      // the target holds SCL low
  wire scl = scl_m && !t_scl;
  // falls: 1 ends the START, 2-9 the data bits, 10 the ACK bit
  wire t_sda = ack && (falls == 4'd9 || (falls == 4'd10 && after < {1'b0, rel}));
  wire sda = !m_sda && !t_sda;
  wire scl_fall = scl_p && !scl;
  always @(posedge clk) begin
    scl_p <= scl;
    sda_p <= sda;
    sync1 <= {scl, sda};
    sync2 <= sync1;
    if (scl_fall) begin
      falls <= falls + 4'd1;
`ifdef HOLDONCE
      hold <= hold_c;                 // the same stretch after every fall
`else
      hold <= hold_in;
`endif
    end else if (hold != 4'd0) hold <= hold - 4'd1;
    if (falls == 4'd10 && after != 3'd7) after <= after + 3'd1;
  end

  // ---- the spec
  reg [1:0] state = 2'd0;          // 0 before START, 1 in the transfer, 2 after STOP
  reg [3:0] pulses = 4'd0;         // SCL rising edges since START
  reg [7:0] scl_age = 8'd0;        // clocks SCL has been at its level
  reg [7:0] sda_age = 8'd0;        // clocks SDA has been at its level
  reg [1:0] words = 2'd0;
  reg       m_sda_p = 1'b0;
  wire start_ev = scl && scl_p && sda_p && !sda;
  wire stop_ev  = scl && scl_p && !sda_p && sda;
  wire scl_rise = scl && !scl_p;
  wire want_bit = (pulses < 4'd8) ? data[3'd7 - pulses[2:0]] : !ack;

  always @(posedge clk) begin
    if (start_ev && state == 2'd0) state <= 2'd1;
    if (stop_ev && state == 2'd1) state <= 2'd2;
    if (scl_rise) pulses <= pulses + 4'd1;
    scl_age <= (scl != scl_p) ? 8'd1 : (scl_age != 8'd255 ? scl_age + 8'd1 : scl_age);
    sda_age <= (sda != sda_p) ? 8'd1 : (sda_age != 8'd255 ? sda_age + 8'd1 : sda_age);
    if (pop) words <= words + 2'd1;
    m_sda_p <= m_sda;
  end

  always @(*) begin
    if (rst_n && started) begin
      // open drain, and no bus error
      assert (!(out_mask[SDA] && out_val[SDA]) && !(out_mask[SCL] && out_val[SCL]));
      assert (!flag_set[1]);
      // the sequence
      if (state == 2'd0) assert (scl && (sda || start_ev));
      if (state == 2'd2) assert (scl && sda);
      if (sda != sda_p && scl && scl_p)          // SDA moves while SCL is high:
        assert ((state == 2'd0 && start_ev) ||   // only a START or the STOP
                (state == 2'd1 && stop_ev && pulses == 4'd10));
      if (scl_rise) begin
        assert (state == 2'd1 && pulses <= 4'd9);
        if (pulses < 4'd9) assert (sda == want_bit);  // the bit, then ACK/NAK
        else assert (!sda);                      // SCL rises for the STOP, SDA low
        assert (sda_age >= 8'd4);                // t_SU;DAT
        assert (scl_age >= 8'd5);                // t_LOW
      end
      if (scl_fall) begin
        assert (pulses <= 4'd9);                 // no 10th pulse: SCL stays high to STOP
        assert (scl_age >= 8'd3);                // t_HIGH
        if (pulses == 4'd0) assert (sda_age >= 8'd4);   // t_HD;STA
      end
      if (m_sda != m_sda_p && !start_ev && !stop_ev)
        assert (!scl && !scl_p);                 // t_HD;DAT: the engine moves SDA
                                                 // only while SCL is low, not on its fall
      if (stop_ev) assert (scl_age >= 8'd4);     // t_SU;STO
      if (pop) begin
        assert (pulses == 4'd9 && words == 2'd0);
        assert (rx_word == {7'd0, data, !ack});
      end
      if (cyc >= `DONE) assert (state == 2'd2 && words == 2'd1);
    end
  end

  // Reachability: the whole transfer is checked. The cover run pins the
  // inputs to one concrete case (quick to solve): byte A5, ACK released 3
  // clocks late, and the longest stretch after every SCL fall.
  always @(*) cover (state == 2'd2 && words == 2'd1);
`ifdef COVER
  always @(*) assume (data_in == 8'hA5 && ack_in && rel_in == 2'd3 && hold_in == `MAXHOLD);
`endif
endmodule
