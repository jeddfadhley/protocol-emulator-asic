// SPDX-License-Identifier: Apache-2.0
// v5-speed: the registered host bus decode equals the decode of the bus.
//
// On the chip (src/project.v) pe_hostdec registers the decode of the values
// the SPI slave's bus_we and bus_addr registers load next (bus_we_d,
// bus_addr_d). This proves, for any host pin activity (CS_N, SCK, MOSI free
// in every clock, any SCK rate) and from the first clock edge on, that its
// output equals pe_hostdec's combinational decode of bus_we and bus_addr
// themselves. The core is verified with that combinational decode (lockstep
// co-simulation, test/tb_core.v; formal/run.sh pe_core; the pad-level proofs,
// which define PEMU_HOSTDEC_COMB), so this lemma carries all of them over
// to the chip. Also: two write strobes are never in consecutive clocks.
`default_nettype none
module f_hostdec (
    input wire        clk,
    input wire        rst_n,
    input wire        cs_n_in,
    input wire        sck_in,
    input wire        mosi_in,
    input wire [15:0] bus_rdata,
    input wire        fifo_port
);
  wire        bus_we, bus_re, bus_pre, bus_rc, miso, bus_we_d;
  wire [6:0]  bus_addr, bus_addr_d;
  wire [15:0] bus_wdata;
  pe_spi u_spi (
      .clk(clk), .rst_n(rst_n), .cs_n_in(cs_n_in), .sck_in(sck_in), .mosi_in(mosi_in),
      .miso(miso), .bus_we(bus_we), .bus_re(bus_re), .bus_pre(bus_pre), .bus_rc(bus_rc),
      .bus_addr(bus_addr), .bus_wdata(bus_wdata), .bus_rdata(bus_rdata),
      .fifo_port(fifo_port), .bus_we_d(bus_we_d), .bus_addr_d(bus_addr_d));
  wire [`HD_W-1:0] dec_reg, dec_comb;
  pe_hostdec #(.REG(1)) u_reg  (.clk(clk), .we(bus_we_d), .addr(bus_addr_d), .dec(dec_reg));
  pe_hostdec #(.REG(0)) u_comb (.clk(clk), .we(bus_we), .addr(bus_addr), .dec(dec_comb));

  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) if (!f_past_valid) assume (!rst_n);
  always @(posedge clk) begin
    if (f_past_valid) begin
      assert (dec_reg == dec_comb);
      if ($past(bus_we)) assert (!bus_we);
    end
  end
endmodule
