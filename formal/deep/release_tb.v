// SPDX-License-Identifier: Apache-2.0
// Core-bus reproducer for the candidate "data always stable when OE falls".
// Run against test/tb_core.v with -DNO_DUMP. The optional +assert_stable
// enables the deliberately too-strong assertion at the demonstrated edge.
`timescale 1ns/1ps
module release_tb;
  tb_core t();
  always #5 t.clk = !t.clk;
  task write_reg(input [6:0] addr, input [15:0] word);
    begin
      @(negedge t.clk);
      t.bus_we = 1; t.bus_addr = addr; t.bus_wdata = word;
      @(negedge t.clk);
      t.bus_we = 0;
    end
  endtask
  reg prev_oe, prev_data;
  integer tick;
  initial begin
    t.clk = 0; t.rst_n = 0; t.pins_ext = 0;
    t.bus_we = 0; t.bus_re = 0; t.bus_pre = 0; t.bus_rc = 0;
    t.bus_addr = 0; t.bus_wdata = 0;
    repeat (2) @(negedge t.clk);
    t.rst_n = 1;
    write_reg('h70, 1);       // select engine 0 instruction memory
    write_reg('h00, 'he001);  // SET PINS, 1 SIDE 0
    write_reg('h43, 'h290);   // SET_COUNT=1, SIDE_COUNT=1, SIDE_PINDIR
    write_reg('h64, 1);       // drive pin 0 low
    write_reg('h60, 1);       // enable engine 0
    for (tick = 0; tick < 8; tick = tick + 1) begin
      prev_oe = t.pin_oe[0]; prev_data = t.pin_pad[0];
      @(posedge t.clk); #1;
      if (prev_oe && !t.pin_oe[0]) begin
        if ({prev_data,t.pin_pad[0]} !== 2'b01) $fatal(1, "unexpected data");
        $display("t=%0t ps pin 0 OE 1->0, data 0->1, reset deasserted", $time);
        if ($test$plusargs("assert_stable")) $fatal(1, "data changed on OE release");
        $finish;
      end
    end
    $fatal(1, "release was never reached");
  end
endmodule
