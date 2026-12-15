// SPDX-License-Identifier: Apache-2.0
// Count synchronized incoming rising SCK edges down from 8 (command) or
// 16 (data). CS deassertion discards the partial word. bus_we is registered,
// whereas bus_rc is consumed at the edge that receives the last read bit.
`default_nettype none
module spi_words(input wire rst_n, cs_n_in, sck_in, mosi_in, fifo_port,
    input wire [15:0] bus_rdata);
  reg clk = 0;
  always @($global_clock) clk <= !clk;
  wire cs_n, sck_rise, data_phase, rw, bus_we, bus_rc;
  wire [3:0] bitcnt;
`ifdef SPI_PAYLOAD
  wire sampled_mosi;
  wire [14:0] input_shift;
  wire [15:0] written_word;
  wire [6:0] address;
`endif
  pe_spi dut(.clk(clk), .rst_n(rst_n), .cs_n_in(cs_n_in), .sck_in(sck_in),
      .mosi_in(mosi_in), .fifo_port(fifo_port), .bus_rdata(bus_rdata),
      .bus_we(bus_we), .bus_rc(bus_rc), .cs_n(cs_n), .sck_rise(sck_rise),
`ifdef SPI_PAYLOAD
      .mosi(sampled_mosi), .shift_in(input_shift),
      .bus_addr(address), .bus_wdata(written_word),
`endif
      .data_phase(data_phase), .rw(rw), .bitcnt(bitcnt));

  reg valid = 0;
  reg command, write_due;
  reg [4:0] left;
  wire last_bit = !cs_n && sck_rise && !command && left == 1;

  always @(*) if (!valid) assume (!rst_n);
  always @(posedge clk) begin
    valid <= 1;
    write_due <= rst_n && last_bit && !rw;
    if (!rst_n || cs_n) begin
      command <= 1;
      left <= 8;
    end else if (sck_rise) begin
      if (left == 1) begin
        command <= 0;
        left <= 16;
      end else left <= left - 1'b1;
    end
  end
  always @(*) if (valid) begin
    assert (command == !data_phase);
    assert (left != 0 && left <= (command ? 5'd8 : 5'd16));
    assert (left + {1'b0, bitcnt} == (command ? 5'd8 : 5'd16));
    assert (bus_we == write_due);
    assert (bus_rc == (last_bit && rw));
  end
`ifdef SPI_PAYLOAD
  // Reconstruct the command, burst address and write data from the serial
  // input. Only completed words take effect. A read advances at its last
  // bit, a write at its registered bus strobe.
  reg [14:0] history;
  reg read_command;
  reg [6:0] expected_address;
  reg [15:0] expected_wdata;
  wire [15:0] received = {history, sampled_mosi};
  wire sample = !cs_n && sck_rise;
  wire streaming = fifo_port || expected_address == 7'h69;
  always @(posedge clk) begin
    if (!rst_n) begin
      history <= 0;
      read_command <= 0;
      expected_address <= 0;
      expected_wdata <= 0;
    end else begin
      if (sample) history <= received[14:0];
      if (sample && command && left == 1) begin
        read_command <= received[7];
        expected_address <= received[6:0];
      end else if ((write_due || (last_bit && read_command)) && !streaming)
        expected_address <= expected_address + 1'b1;
      if (last_bit && !read_command) expected_wdata <= received;
    end
  end
  always @(*) if (valid) begin
    assert (history == input_shift && read_command == rw);
    assert (address == expected_address && written_word == expected_wdata);
  end
`endif
`ifdef SPI_BURST
  // Four two-word transfers at SCK = clk/8. Check directed reachability of
  // address wrap and both kinds of streaming port with real sampled bits.
  (* anyconst *) reg [1:0] scenario;
  wire burst_read = scenario[0];
  wire [6:0] start_address = !scenario[1] ? 7'h7f : burst_read ? 7'h69 : 7'h4f;
  wire [39:0] stream = {burst_read, start_address, 16'h1234, 16'hbeef};
  reg [8:0] host_clock = 0;
  always @(posedge clk) if (host_clock != 511) host_clock <= host_clock + 1'b1;
  wire active = host_clock >= 8 && host_clock < 328;
  wire [5:0] bit_index = (host_clock - 9'd8) >> 3;
  always @(*) begin
    assume (rst_n == (host_clock >= 2));
    assume (cs_n_in == !active);
    assume (sck_in == (active && host_clock[2]));
    assume (mosi_in == (active && stream[6'd39 - bit_index]));
    assume (fifo_port == (address == 7'h4f));
  end
  reg first_word = 0;
  always @(posedge clk) begin
    if (!rst_n) first_word <= 0;
    else if (bus_rc || (bus_we && written_word == 16'h1234)) first_word <= 1;
    if (first_word) begin
      cover (scenario == 0 && bus_we && address == 0 && written_word == 16'hbeef);
      cover (scenario == 1 && bus_rc && address == 0);
      cover (scenario == 2 && bus_we && address == 7'h4f && written_word == 16'hbeef);
      cover (scenario == 3 && bus_rc && address == 7'h69);
    end
  end
`endif
`ifdef SPI_COVER
  // Reachability stimulus only. SCK is clk/8, CS brackets the transaction,
  // and one symbolic choice aborts between the 23rd and 24th sampled rises.
  reg [7:0] host_clock = 0;
  (* anyconst *) reg abort_word, read_word;
  always @(posedge clk) if (host_clock != 255) host_clock <= host_clock + 1'b1;
  always @(*) begin
    assume (rst_n == (host_clock >= 2));
    assume (cs_n_in == (host_clock < 8 || host_clock >= (abort_word ? 192 : 204)));
    assume (sck_in == (!cs_n_in && host_clock[2]));
    assume (mosi_in == read_word);
  end
`endif
`ifndef SPI_BURST
  always @(posedge clk) if (valid && rst_n) begin
    cover (bus_we);
    cover (bus_rc);
    cover (cs_n && !command && left == 1 && !bus_rc);
  end
`endif
endmodule
