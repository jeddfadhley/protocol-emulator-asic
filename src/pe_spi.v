/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// SPI mode 0 slave that turns host transactions into register bus cycles.
// All SPI inputs are oversampled by clk, so SCK must be at most clk / 8.
//
// Transaction: CS_N low, command byte {rw, addr[6:0]} (rw = 1 reads), then
// any number of 16-bit words, MSB first. The address increments after each
// word except at the streaming ports (FIFO ports and RAM_DATA).
module pe_spi (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        cs_n_in,
    input  wire        sck_in,
    input  wire        mosi_in,
    output wire        miso,

    output reg         bus_we,
    output wire        bus_re,
    output wire        bus_pre,
    output wire        bus_rc,
    output reg  [6:0]  bus_addr,
    output reg  [15:0] bus_wdata,
    input  wire [15:0] bus_rdata,
    input  wire        fifo_port,   // banked decode of the current bus address
    // v5-speed: the values bus_we and bus_addr take at the next clock edge,
    // so pe_hostdec (pe_core.v) can register the decoded write strobes in
    // step with them: its outputs equal the decode of bus_we/bus_addr in
    // every clock, with no address decoding after a flip-flop.
    output wire        bus_we_d,
    output reg  [6:0]  bus_addr_d
);

  reg [1:0] cs_s;
  reg       sck_meta;
  reg [1:0] sck_history;
  reg [2:0] sck_s;
  reg [1:0] mosi_s;

  wire cs_n     = cs_s[1];
  wire mosi     = mosi_s[1];
  wire sck_rise = sck_history[0] & ~sck_history[1];
  wire sck_fall = ~sck_history[0] & sck_history[1];

  // Only the falling-edge synchronizer flop samples sck_meta. Capture the
  // older samples alongside it so pre and load remain stable across the
  // rising edges where the SRAM and shifter consume them.
  always @(negedge clk) sck_s <= {sck_history, sck_meta};

  reg        data_phase;
  reg        rw;
  reg [3:0]  bitcnt;
  reg [14:0] shift_in;
  reg [15:0] shift_out;

  // Streaming ports keep their address: the FIFO ports and RAM_DATA
  wire is_port = fifo_port || bus_addr == 7'h69;

  // Load each read word on the falling SCK edge that starts it (bus_re), and
  // commit it on the rising edge of its last bit (bus_rc). A FIFO port only
  // pops at commit, so the trailing SCK fall before CS_N rises, or an
  // aborted word, never consumes data.
  wire load = !cs_n && data_phase && rw && sck_s[2] && !sck_s[1] && bitcnt == 4'd0;
  assign bus_re = load;
  assign bus_pre = bus_addr == 7'h69 && !cs_n && data_phase && rw &&
                   sck_s[1] && !sck_s[0] && bitcnt == 4'd0;
  assign bus_rc = !cs_n && data_phase && rw && sck_rise && bitcnt == 4'd15;
  assign miso = shift_out[15];

  // Next bus_we and bus_addr (the registers below load exactly these). A
  // write strobe lasts one clock; the address moves on as it commits, at the
  // end of a read word, or to the command's address.
  assign bus_we_d = rst_n && !cs_n && sck_rise && data_phase && bitcnt == 4'd15 && !rw;
  always @(*) begin
    bus_addr_d = bus_addr;
    if (bus_we && !is_port) bus_addr_d = bus_addr + 7'd1;
    if (!cs_n && sck_rise) begin
      if (!data_phase) begin
        if (bitcnt == 4'd7) bus_addr_d = {shift_in[5:0], mosi};
      end else if (bitcnt == 4'd15 && rw && !is_port) begin
        bus_addr_d = bus_addr + 7'd1;
      end
    end
    if (!rst_n) bus_addr_d = 7'd0;
  end

  always @(posedge clk) begin
    bus_we   <= bus_we_d;
    bus_addr <= bus_addr_d;
    if (!rst_n) begin
      cs_s       <= 2'b11;
      sck_meta   <= 1'b0;
      sck_history <= 2'b00;
      mosi_s     <= 2'b00;
      data_phase <= 1'b0;
      rw         <= 1'b0;
      bitcnt     <= 4'd0;
      shift_in   <= 15'd0;
      shift_out  <= 16'h0000;
      bus_wdata  <= 16'h0000;
    end else begin
      cs_s   <= {cs_s[0], cs_n_in};
      sck_meta <= sck_in;
      sck_history <= {sck_history[0], sck_s[0]};
      mosi_s <= {mosi_s[0], mosi_in};

      if (cs_n) begin
        data_phase <= 1'b0;
        bitcnt     <= 4'd0;
        shift_out  <= 16'h0000;
      end else begin
        if (sck_rise) begin
          shift_in <= {shift_in[13:0], mosi};
          bitcnt   <= bitcnt + 4'd1;
          if (!data_phase) begin
            if (bitcnt == 4'd7) begin
              data_phase <= 1'b1;
              bitcnt     <= 4'd0;
              rw         <= shift_in[6];
            end
          end else if (bitcnt == 4'd15 && !rw) begin
            bus_wdata <= {shift_in, mosi};
          end
        end
        if (load) begin
          shift_out <= bus_rdata;
        end else if (sck_fall && data_phase && rw) begin
          shift_out <= {shift_out[14:0], 1'b0};
        end
      end
    end
  end

endmodule
