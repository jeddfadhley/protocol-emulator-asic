`default_nettype none
`timescale 1ns / 1ps

// Core-level testbench for lockstep co-simulation against the Python model
// (test_cosim.py). The host bus is driven directly, bypassing SPI.
module tb_core ();

  initial begin
    $dumpfile("tb_core.fst");
    $dumpvars(0, tb_core);
    #1;
  end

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

  // v5: the SRAMs keep their contents through reset; the model starts them
  // at zero, so clear every word whenever reset is asserted
  integer k;
  always @(negedge rst_n) begin
    for (k = 0; k < 512; k = k + 1) begin
      dut.u_imem0.mem[k] = 16'h0000;
      dut.u_imem1.mem[k] = 16'h0000;
      dut.u_imem2.mem[k] = 16'h0000;
    end
    for (k = 0; k < 1024; k = k + 1) dut.u_pram.mem[k] = 16'h0000;
  end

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
      .bus_dec  (bus_dec)
  );

  // v5-speed: the bus decode of this clock's bus (on the chip it is
  // registered from the SPI slave's next values; formal/hostdec.v proves the
  // two equal)
  wire [67:0] bus_dec;
  pe_hostdec #(.REG(0)) u_dec (.clk(clk), .we(bus_we), .addr(bus_addr), .dec(bus_dec));

endmodule
