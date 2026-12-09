`default_nettype none
`timescale 1ns / 1ps

// Core-level testbench for lockstep co-simulation against the Python model
// (test_cosim.py). The host bus is driven directly, bypassing SPI.
module tb_core ();

  // NO_DUMP turns the waveform off (Verilator without WAVES=1)
`ifndef NO_DUMP
  initial begin
    $dumpfile("tb_core.fst");
    $dumpvars(0, tb_core);
    #1;
  end
`endif

  reg         clk;
  reg         rst_n;
  reg  [15:0] pins_ext;
  reg         bus_we;
  reg         bus_re;
  reg         bus_pre;
  reg         bus_rc;
  reg  [6:0]  bus_addr;
  reg  [15:0] bus_wdata;
  wire [15:0] bus_rdata;
  wire [15:0] pin_out;
  wire [15:0] pin_pad;
  wire [15:0] pin_oe;

  // v5: the SRAMs keep their contents through reset; test_cosim.py sets
  // every word at each reset (power_up: zero, or seeded random with
  // PEMU_MEMINIT) and gives the Python model the same contents

  pe_core dut (
      .clk      (clk),
      .rst_n    (rst_n),
      .pins_ext (pins_ext),
      .pin_out  (pin_out),
      .pin_pad  (pin_pad),
      .pin_oe   (pin_oe),
      .bus_we   (bus_we),
      .bus_re   (bus_re),
      .bus_pre  (bus_pre),
      .bus_rc   (bus_rc),
      .bus_addr (bus_addr),
      .bus_wdata(bus_wdata),
      .bus_rdata(bus_rdata),
      .bus_dec  (bus_dec),
      .fifo_port()
  );

  // v5-speed: the bus decode of this clock's bus (on the chip it is
  // registered from the SPI slave's next values; formal/hostdec.v proves the
  // two equal)
  wire [67:0] bus_dec;
  pe_hostdec #(.REG(0)) u_dec (.clk(clk), .we(bus_we), .addr(bus_addr), .dec(bus_dec));

endmodule
