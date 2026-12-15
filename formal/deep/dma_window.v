// SPDX-License-Identifier: Apache-2.0
// Independent per-channel address and remaining-word model. A transfer uses
// the old descriptor, even when the host updates fields on the same edge.
`default_nettype none
module dma_window(input wire clk, rst_n, input wire [8:0] tx_level, rx_level,
    input wire [2:0] host_push, host_commit, addr_we, count_we,
    input wire host_ram_we, host_ram_pre, input wire [1:0] reg_we,
    input wire [15:0] wdata);
  wire [2:0] pop;
  wire ram_we, ram_re;
  wire [1:0] sel;
  wire [9:0] ram_addr;
  wire [68:0] chs;
  pe_dma dut(.clk(clk), .rst_n(rst_n), .tx_level(tx_level), .rx_level(rx_level),
      .host_push(host_push), .host_commit(host_commit), .addr_we(addr_we),
      .count_we(count_we), .host_ram_we(host_ram_we), .host_ram_pre(host_ram_pre),
      .reg_we(reg_we), .wdata(wdata), .pop(pop), .sel(sel), .ram_addr(ram_addr),
      .ram_we(ram_we), .ram_re(ram_re), .chs(chs));

  reg valid = 0;
  always @(posedge clk) valid <= 1;
  always @(*) if (!valid) assume (!rst_n);
  always @(*) if (valid) begin
    assert (ram_we == (|pop));
    if (ram_re || ram_we) assert (sel < 3 && !(host_ram_we || host_ram_pre));
  end

  wire [2:0] legacy_we = {1'b0, reg_we};
  genvar i;
  generate for (i = 0; i < 3; i = i + 1) begin: channel
    reg legacy, receive;
    reg [9:0] cursor;
    reg [10:0] remaining;
    wire issued = (ram_we || ram_re) && sel == i;
    always @(posedge clk) begin
      if (!rst_n) begin
        legacy <= 0;
        receive <= 0;
        cursor <= 0;
        remaining <= 0;
      end else if (legacy_we[i]) begin
        legacy <= 1;
        receive <= wdata[15];
        cursor <= {3'b0, wdata[6:0]};
        remaining <= (&wdata[14:7]) ? 11'h7ff : {3'd0, wdata[14:7]};
      end else begin
        if (addr_we[i]) begin
          legacy <= 0;
          receive <= wdata[15];
          cursor <= wdata[9:0];
        end else if (issued) begin
          cursor <= (legacy && cursor == 127) ? 0 : cursor + 1'b1;
        end
        if (count_we[i] && !addr_we[i]) remaining <= wdata[10:0];
        else if (issued && remaining != 11'h7ff) remaining <= remaining - 1'b1;
      end
    end

    always @(*) if (valid) begin
      // This is an asserted refinement relation, including inactive channels.
      assert (chs[23*i +: 23] == {legacy, receive, remaining, cursor});
      if (legacy) assert (cursor < 128);
      if (issued) begin
        assert (ram_addr == cursor && remaining != 0);
        assert (ram_we == receive && ram_re == !receive);
        if (legacy) assert (ram_addr < 128);
      end
      if (pop[i]) assert (issued && receive);
    end
    always @(posedge clk) if (valid && rst_n) begin
      if (i < 2) cover (issued && ram_we && legacy && cursor == 127);
      cover (issued && ram_we && !legacy && cursor == 1023 && remaining == 1);
    end
  end endgenerate
endmodule
