// SPDX-License-Identifier: Apache-2.0
// A mode-0 host holds CS low for an arbitrary-length burst. Each SCK
// half-period lasts at least four system clocks in the variable-rate proof.
// Sample MISO against the word presented at each register-bus load.
`default_nettype none
module spi_readback(input wire [15:0] bus_rdata, input wire dummy_mosi
`ifdef SPI_VARIABLE_RATE
    , input wire stretch
`endif
);
  reg clk = 0;
  always @($global_clock) clk <= !clk;

`ifdef SPI_VARIABLE_RATE
  (* anyconst *) reg launch_falling;
  wire host_clk = clk ^ launch_falling;
`else
  wire host_clk = clk;
`endif
  reg [3:0] startup = 0;
  always @(posedge host_clk) if (startup < 8) startup <= startup + 1'b1;
  wire active = startup == 8;
  wire rst_n = startup >= 2;
  (* anyconst *) reg [6:0] start_addr;
  wire [7:0] header = {1'b1, start_addr};
  reg [2:0] phase = 0;
  reg [3:0] bit_index = 0;
  reg data = 0;
`ifdef SPI_VARIABLE_RATE
  // Stretch either SCK level after four sampling clocks. An indefinite
  // pause keeps the current serial bit and entails no progress assumption.
  wire pause_sck = (phase == 3 || phase == 7) && stretch;
  wire [14:0] command_shift;
`else
  wire pause_sck = 0;
`endif
  always @(posedge host_clk) if (active && !pause_sck) begin
    phase <= phase + 1'b1;
    if (phase == 7) begin
      if (!data && bit_index == 7) begin
        data <= 1;
        bit_index <= 0;
      end else bit_index <= bit_index + 1'b1;
    end
  end

  wire [6:0] addr;
  wire [3:0] bitcnt;
  wire [15:0] shifter;
  wire miso, bus_pre, bus_re, bus_rc, bus_we, data_phase, rw;
  pe_spi dut(.clk(clk), .rst_n(rst_n), .cs_n_in(!active),
      .sck_in(active && phase[2]),
      .mosi_in(data ? dummy_mosi : header[3'd7-bit_index[2:0]]),
      .miso(miso), .bus_pre(bus_pre), .bus_re(bus_re), .bus_rc(bus_rc),
      .bus_we(bus_we), .bus_addr(addr), .bus_rdata(bus_rdata),
      .fifo_port(addr == 7'h4f), .data_phase(data_phase), .rw(rw),
`ifdef SPI_VARIABLE_RATE
      .shift_in(command_shift),
`endif
      .bitcnt(bitcnt), .shift_out(shifter));

  reg [15:0] loaded;
  always @(posedge clk) if (bus_re) loaded <= bus_rdata;
  always @(*) begin
    assert (startup <= 8);
    if (!data) assert (bit_index < 8);
    if (!active) assert (!data && bit_index == 0 && phase == 0);
    // The falling-edge sampler can change the strobes midway through a
    // system clock. Check exactly what the bus consumes on its rising edge.
`ifdef SPI_VARIABLE_RATE
    if (active && !data && !clk) begin
      if (bit_index == 7 && phase == 7) begin
        assert (data_phase && rw && bitcnt == 0);
      end else begin
        assert (!data_phase && bitcnt == bit_index + {3'b0, phase == 7});
        // Retain the leading read bit in its sampled command position.
        if (bitcnt != 0) assert (command_shift[bitcnt-1'b1]);
      end
    end
`endif
    if (active && data && !clk) begin
      assert (data_phase && rw && !bus_we);
      assert (bitcnt == bit_index + {3'b0, phase == 7});
      assert (bus_pre == (addr == 7'h69 && bit_index == 0 && phase == 1));
      assert (bus_re == (bit_index == 0 && phase == 2));
      assert (bus_rc == (bit_index == 15 && phase == 6));
    end
    if (data && phase >= 3) begin
      assert (shifter == (loaded << bit_index));
      assert (miso == loaded[4'd15-bit_index]);
    end
  end

`ifdef SPI_READ_COVER
  reg [1:0] words = 0;
  reg [15:0] first_word, second_word;
`ifdef SPI_VARIABLE_RATE
  reg paused_low = 0, paused_high = 0;
  always @(posedge host_clk) if (active && data && pause_sck) begin
    if (phase[2]) paused_high <= 1;
    else paused_low <= 1;
  end
  wire exercised = paused_low && paused_high;
`else
  wire exercised = 1;
`endif
  wire three_words = exercised && words == 2 && start_addr == 7'h69 &&
                     first_word == 16'ha55a && second_word == 16'h0f31 &&
                     loaded == 16'hc087;
  always @(posedge clk) if (bus_rc) begin
    if (words == 0) first_word <= loaded;
    if (words == 1) second_word <= loaded;
    if (words < 3) words <= words + 1'b1;
`ifdef SPI_VARIABLE_RATE
    cover (three_words && launch_falling);
    cover (three_words && !launch_falling);
`else
    cover (three_words);
`endif
  end
`endif
endmodule
