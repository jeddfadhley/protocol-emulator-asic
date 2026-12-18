`default_nettype none
`timescale 1ns / 1ps

// Stand-in for the Basys 3 in the board-all test (sw/pemu/boardall.py sim):
// the board variant's portable part (pemu_rec_top) with the chip, driven
// over its UART exactly as the PC drives the board, from a script:
//
//   T <text>   send the text's bytes (the recorder protocol is ASCII)
//   B <hex>    send these bytes (binary: the bridge's 'S' commands)
//   R <n>      receive n reply bytes and write them as one line to +out
//   W          wait until the run is done
//   E          end
//
// The UART runs at CLK_HZ / 8 baud so the simulation is quicker; nothing
// else differs from the board build (same modules, same parameters).
module tb_rec ();

  localparam integer CLK_HZ = 50_000_000;
  localparam integer BIT    = 8;            // clocks per UART bit

  reg  clk = 1'b0;
  reg  rst_n = 1'b0;
  reg  uart_rx = 1'b1;
  wire uart_tx, act, run_active;
  wire [7:0] uo_out, uio_out, uio_oe;
  wire [7:0] uio_in;

  genvar i;
  generate
    for (i = 0; i < 8; i = i + 1) begin : g_pad
      assign uio_in[i] = uio_oe[i] ? uio_out[i] : 1'b1;
    end
  endgenerate

  always #10 clk = ~clk;

  pemu_rec_top #(
      .CLK_HZ (CLK_HZ),
      .BAUD   (CLK_HZ / BIT)
  ) dut (
      .clk          (clk),
      .rst_n_in     (rst_n),
      .uart_rx      (uart_rx),
      .uart_tx      (uart_tx),
      .uart_activity(act),
      .run_active   (run_active),
      .ui_ext       (8'hFF),
      .uo_out       (uo_out),
      .uio_in       (uio_in),
      .uio_out      (uio_out),
      .uio_oe       (uio_oe)
  );

  // ---------------- UART receiver: every reply byte into a buffer ----------------
  reg [7:0] rbuf [0:262143];
  integer   rcount = 0;
  integer   k;
  reg [7:0] rb;
  initial begin
    forever begin
      @(negedge uart_tx);
      repeat (BIT / 2) @(posedge clk);
      if (uart_tx == 1'b0) begin
        for (k = 0; k < 8; k = k + 1) begin
          repeat (BIT) @(posedge clk);
          rb[k] = uart_tx;
        end
        repeat (BIT) @(posedge clk);     // stop bit
        rbuf[rcount] = rb;
        rcount = rcount + 1;
      end
    end
  end

  task send_byte(input [7:0] b);
    integer j;
    begin
      @(posedge clk);
      uart_rx = 1'b0;
      repeat (BIT) @(posedge clk);
      for (j = 0; j < 8; j = j + 1) begin
        uart_rx = b[j];
        repeat (BIT) @(posedge clk);
      end
      uart_rx = 1'b1;
      repeat (BIT) @(posedge clk);
      repeat (2) @(posedge clk);          // a little idle between bytes
    end
  endtask

  function integer hexv(input [7:0] c);
    hexv = (c >= "a") ? c - "a" + 10 : (c >= "A") ? c - "A" + 10 : c - "0";
  endfunction

  // ---------------- fault injection (negative controls only) ----------------
  // +glitch=<clock>: in every run, flip uo_out[0] as the recorder sees it
  // on that chip clock: a board fault the comparison must catch.
  integer glitch = -1;
  reg [7:0] gv;
  initial begin
    if ($value$plusargs("glitch=%d", glitch)) begin
      forever begin
        @(negedge clk);
        if (dut.u_rec.live && dut.u_rec.rstate == 3'd3 && dut.u_rec.u_recd.clocks == glitch) begin
          gv = dut.uo_out;
          force dut.uo_out = gv ^ 8'h01;
          @(posedge clk);
          #1 release dut.uo_out;
        end
      end
    end
  end

  // ---------------- script ----------------
  integer fd, fo, rc, n, len, m;
  reg [8*8-1:0]     op;
  reg [8*8192-1:0]  arg;
  reg [7:0]         ch;
  reg [8*512-1:0]   script, outname;

  initial begin
    if (!$value$plusargs("script=%s", script)) begin
      $display("tb_rec: +script=<file> needed");
      $finish;
    end
    if (!$value$plusargs("out=%s", outname)) outname = "rec_out.txt";
    fd = $fopen(script, "r");
    fo = $fopen(outname, "w");
    rst_n = 1'b0;
    repeat (10) @(posedge clk);
    rst_n = 1'b1;
    repeat (300) @(posedge clk);         // power-on reset (256 clocks)
    forever begin
      arg = 0;
      rc = $fscanf(fd, "%s", op);
      if (rc != 1) begin
        $fclose(fo);
        $finish;
      end
      if (op[7:0] == "E") begin
        $fclose(fo);
        $finish;
      end else if (op[7:0] == "W") begin
        while (dut.u_rec.rstate != 3'd4) @(posedge clk);
        repeat (4) @(posedge clk);
      end else if (op[7:0] == "T" || op[7:0] == "B") begin
        rc = $fscanf(fd, "%s", arg);
        len = 0;
        for (m = 8191; m >= 0; m = m - 1)
          if (len == 0 && arg[8*m +: 8] != 8'd0) len = m + 1;
        if (op[7:0] == "T") begin
          for (m = len - 1; m >= 0; m = m - 1) send_byte(arg[8*m +: 8]);
        end else begin
          for (m = len - 1; m >= 1; m = m - 2)
            send_byte(hexv(arg[8*m +: 8]) * 16 + hexv(arg[8*(m-1) +: 8]));
        end
      end else if (op[7:0] == "R") begin
        rc = $fscanf(fd, "%d", n);
        while (rcount < n) @(posedge clk);
        for (m = 0; m < n; m = m + 1) $fwrite(fo, "%c", rbuf[m]);
        $fwrite(fo, "\n");
        $fflush(fo);
        rcount = 0;
      end else begin
        $display("tb_rec: bad script op %s", op);
        $finish;
      end
    end
  end

endmodule
