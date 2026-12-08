// SPDX-License-Identifier: Apache-2.0
// ISA 2.6 with Manchester selected whenever enabled. The monitor tracks its own
// host registers and derives the outputs from the external pins. The low-line
// property uses the selected pin after INV on every clock since reset.
// Phase arithmetic uses an unwrapped, 17-bit time interval.
`default_nettype none
module manchester_spec(input wire clk, rst_n, input wire [3:0] wr,
    input wire [15:0] wdata, pins, output wire [2:0] rx,
    output wire [3:0] status, output reg [13:0] cfg,
    output reg [15:0] rate, phase, output reg [7:0] target,
    output reg last, credited, hunting, startup, overdue, last_miss,
    output reg [1:0] saved, output reg [3:0] age,
    output reg waiting_zero, previous, drop_next, output reg [2:0] count);

  localparam EMPTY=2'd0, MISS=2'd1, ZERO=2'd2, ONE=2'd3;
  reg bit_out, toggle, evt;
  reg [2:0] flags;
  assign rx = {evt,toggle,bit_out};
  assign status = {age < 8 && !(cfg[6] && last_miss), flags};

  wire level = pins[cfg[3:0]] ^ cfg[7];
  wire edge_ok = level != last &&
      (hunting || (phase >= 16'h4000 && phase < 16'hc000));
  wire [15:0] start_phase = edge_ok ? 16'h8000 : phase;
  wire [16:0] finish = {1'b0,start_phase} + rate;
  wire [15:0] point = {target,8'b0};
  // Lift each threshold to its first occurrence strictly after start.
  wire [16:0] deadline = {point <= start_phase, point};
  wire [16:0] window_end = {16'hc000 <= start_phase, 16'hc000};
  wire hit = finish >= deadline;
  wire close_window = finish >= window_end;
  wire mid_target = target >= 8'h80 && target < 8'hc0;
  reg [1:0] arriving, output_item, next_saved;
  reg due_now, next_overdue;
  always @* begin
    arriving = EMPTY;
    due_now = 0;
    if (edge_ok) begin
      arriving = level ? ONE : ZERO;
      due_now = hit || target == 8'h80 ||
          (mid_target && phase >= point && phase < 16'hc000);
    end else if (close_window && !credited) begin
      arriving = MISS;
      due_now = mid_target || (hit && deadline >= window_end);
    end
    output_item = EMPTY;
    next_saved = saved;
    next_overdue = overdue;
    if (rate != 0) begin
      if (saved != EMPTY && (overdue || hit || arriving != EMPTY)) begin
        output_item = saved;
        next_saved = EMPTY;
        next_overdue = 0;
      end else if (startup && target < 8'h80 && hit && !edge_ok &&
                   (!close_window || deadline < window_end)) begin
        // The first early sample looks back before the decoder was enabled.
        output_item = MISS;
      end
      if (arriving != EMPTY) begin
        if (due_now && output_item == EMPTY)
          output_item = arriving;
        else begin
          next_saved = arriving;
          next_overdue = due_now;
        end
      end
    end
  end

  wire data_bit = output_item == ONE;
  wire violation = output_item == MISS;
  wire se0 = cfg[12] && !pins[cfg[3:0]] && !pins[cfg[3:0] + 4'd1];
  wire drop = cfg[10:8] != 0 && drop_next && !waiting_zero;
  wire [2:0] length = waiting_zero || data_bit != previous || count == 7
                    ? 3'd1 : count + 1'b1;
  always @(posedge clk) begin
    if (!rst_n) begin
      cfg <= 0; rate <= 0; target <= 0;
      last <= 0; bit_out <= 0; toggle <= 0; evt <= 0; flags <= 0;
    end else begin
      if (wr[0]) cfg <= wdata[13:0];
      if (wr[1]) rate <= wdata;
      if (wr[2]) target <= wdata[7:0];
      last <= level;
      if (wr[3]) flags <= flags & ~wdata[2:0];
      if (cfg[4] && output_item != EMPTY) begin
        if (se0 || violation || (drop && data_bit == previous)) begin
          flags[se0 ? 2 : violation ? 1 : 0] <= 1;
          toggle <= !toggle;
          evt <= 1;
        end else if (!drop) begin
          toggle <= !toggle;
          evt <= 0;
          bit_out <= data_bit;
        end
      end
    end

    if (!rst_n || !cfg[4]) begin
      phase <= 0; saved <= EMPTY; overdue <= 0; startup <= 1;
      credited <= 0; hunting <= 1; last_miss <= 1; age <= 15;
      previous <= 0; count <= 0; waiting_zero <= 1; drop_next <= 0;
    end else begin
      phase <= finish[15:0];
      saved <= next_saved;
      overdue <= next_overdue;
      if (edge_ok || close_window || output_item != EMPTY) startup <= 0;
      if (edge_ok || close_window)
        credited <= edge_ok && rate != 0 && !close_window;
      if (edge_ok) hunting <= 0;
      else if (violation) hunting <= 1;
      if (edge_ok) age <= 0;
      else if (output_item != EMPTY && age < 15) age <= age + 1'b1;
      if (output_item != EMPTY) begin
        last_miss <= violation;
        if (se0 || violation || (drop && data_bit == previous))
          waiting_zero <= 1;
        else if (!drop && !data_bit)
          waiting_zero <= 0;
        if (se0) begin
          count <= 0; previous <= 0; drop_next <= 0;
        end else if (!violation) begin
          previous <= data_bit;
          count <= drop ? 1 : length;
          drop_next <= !drop && length == cfg[10:8] &&
                       (!cfg[11] || data_bit) && !(waiting_zero && data_bit);
        end
      end
    end
  end

  // Witness both ways of occupying the single output slot, including a
  // real collision where a saved data bit and an empty window coexist.
  always @(posedge clk) if (rst_n && cfg[4] && rate != 0) begin
    bit_and_new_miss: cover (saved[1] && !se0 && !drop && output_item == saved &&
                             arriving == MISS && next_saved == MISS);
    retime_miss: cover (saved == MISS && wr[2] && target != wdata[7:0] &&
                        output_item == EMPTY && next_saved == MISS);
  end
endmodule
