/*
 * Copyright (c) 2026 Jedd Fadhley
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// Board test variant of the Basys 3 build: the same chip (src/, unchanged),
// the same UART-to-SPI bridge (fpga/rtl/uart_spi_bridge.v, unchanged) and
// the same pins as pemu_basys3.v, plus an in-fabric PLAYER and RECORDER for
// the board-all test (sw/pemu/boardall.py, test/board/declarations/):
//
//   player    plays a stored input waveform into the chip's inputs (ui_in,
//             SPI pins included, and uio_in) from the clock reset is
//             released, at the chip clock (50 MHz). Program format:
//             sw/pemu/recplay.py. 32768 entries of 36 bits.
//   recorder  samples the chip's inputs and outputs (uo_out with MISO,
//             uio_out, uio_oe) every chip clock, stores each change with its
//             clock number (72-bit entries, 4096 per window), counts every
//             change and keeps CRC-32s of inputs and outputs over every clock.
//
// The PC talks to both over the same USB-UART as the bridge. Recorder
// commands are lowercase letters with hex digits, which the bridge ignores;
// the recorder skips the payload of the bridge's 'S' commands. Both UART
// transmitters are wired-AND onto RsTx (the PC waits for each reply).
//
// During a run the chip's inputs come from the player only: the board's
// input pins (JC, the JA pads as inputs, the XADC pair) are ignored. The
// outputs still reach their pads as in pemu_basys3.v (JA, JB, Ethernet
// TD pair, VGA, LEDs). Nothing needs to be connected.
//
// PEMU_REC_SIM leaves out the board top (vendor primitives) for simulation.
//
// Both test memories are built from memories of 4096 words of 8 bits
// (rec_ram, at the end of this file, says why). Two macros exist for the
// regression test only (sw/tests/test_rec_parity.py); a bitstream is never
// built with either:
//   PEMU_REC_LANE=<n>     lane width (default 8). 72 is the first layout:
//                         one memory per word.
//   PEMU_REC_PARITY_DROP  model the first fault: in every memory, each bit
//                         whose index is 8 modulo 9 reads as 0.
`ifndef PEMU_REC_LANE
`define PEMU_REC_LANE 8
`endif

`ifndef PEMU_REC_SIM
module pemu_basys3_rec (
    input  wire        clk,       // 100 MHz, W5
    input  wire        btnC,      // reset, active high
    input  wire        RsRx,
    output wire        RsTx,
    inout  wire [7:0]  JA,
    output wire [6:0]  JB,
    input  wire [3:0]  JC,
    input  wire        eth_rx_p,
    input  wire        eth_rx_n,
    output wire        eth_td_p,
    output wire        eth_td_n,
    output wire [15:0] led,
    output wire [3:0]  vgaRed,
    output wire [3:0]  vgaGreen,
    output wire [3:0]  vgaBlue,
    output wire        Hsync,
    output wire        Vsync
);

  // ---------------- 100 MHz -> 50 MHz (as pemu_basys3.v) ----------------
  wire clk_fb, clk50_unbuf, clk50, pll_locked;

  PLLE2_ADV #(
      .BANDWIDTH         ("OPTIMIZED"),
      .COMPENSATION      ("ZHOLD"),
      .CLKIN1_PERIOD     (10.0),
      .DIVCLK_DIVIDE     (1),
      .CLKFBOUT_MULT     (10),
      .CLKFBOUT_PHASE    (0.0),
      .CLKOUT0_DIVIDE    (20),
      .CLKOUT0_PHASE     (0.0),
      .CLKOUT0_DUTY_CYCLE(0.5),
      .STARTUP_WAIT      ("FALSE")
  ) u_pll (
      .CLKIN1  (clk),
      .CLKIN2  (1'b0),
      .CLKINSEL(1'b1),
      .CLKFBIN (clk_fb),
      .CLKFBOUT(clk_fb),
      .CLKOUT0 (clk50_unbuf),
      .CLKOUT1 (),
      .CLKOUT2 (),
      .CLKOUT3 (),
      .CLKOUT4 (),
      .CLKOUT5 (),
      .LOCKED  (pll_locked),
      .PWRDWN  (1'b0),
      .RST     (1'b0),
      .DADDR   (7'd0),
      .DCLK    (1'b0),
      .DEN     (1'b0),
      .DI      (16'd0),
      .DWE     (1'b0),
      .DO      (),
      .DRDY    ()
  );

  BUFG u_bufg (.I(clk50_unbuf), .O(clk50));

  // ---------------- I/O buffers (as pemu_basys3.v) ----------------
  wire [7:0] uio_in, uio_out, uio_oe;
  wire [7:0] uo_out;
  wire       eth_rx;

  genvar i;
  generate
    for (i = 0; i < 8; i = i + 1) begin : g_ja
      IOBUF u_iobuf (.I(uio_out[i]), .T(~uio_oe[i]), .O(uio_in[i]), .IO(JA[i]));
    end
  endgenerate

  IBUFDS #(.DIFF_TERM("FALSE"), .IBUF_LOW_PWR("FALSE")) u_eth_rx (
      .I(eth_rx_p), .IB(eth_rx_n), .O(eth_rx));

  assign JB = uo_out[6:0];
  OBUFT u_td_p (.I(uio_out[0]), .T(~uio_oe[0]), .O(eth_td_p));
  OBUFT u_td_n (.I(uio_out[1]), .T(~uio_oe[1]), .O(eth_td_n));

  wire [7:0] vga = (uio_out & uio_oe) | (~uio_oe & 8'b1000_1000);
  assign vgaRed   = {vga[0], vga[4], vga[0], vga[4]};
  assign vgaGreen = {vga[1], vga[5], vga[1], vga[5]};
  assign vgaBlue  = {vga[2], vga[6], vga[2], vga[6]};
  assign Vsync    = vga[3];
  assign Hsync    = vga[7];

  // ---------------- PEMU + bridge + player/recorder ----------------
  wire uart_activity, run_active;

  pemu_rec_top #(
      .CLK_HZ(50_000_000),
      .BAUD  (1_000_000)
  ) u_top (
      .clk          (clk50),
      .rst_n_in     (pll_locked & ~btnC),
      .uart_rx      (RsRx),
      .uart_tx      (RsTx),
      .uart_activity(uart_activity),
      .run_active   (run_active),
      .ui_ext       ({JC[3], 3'b111, JC[2:0], eth_rx}),
      .uo_out       (uo_out),
      .uio_in       (uio_in),
      .uio_out      (uio_out),
      .uio_oe       (uio_oe)
  );

  // ---------------- LEDs ----------------
  // LED15: UART activity; LED14..8: uo_out[6:0]; LED7..1: pads; LED0: a run
  reg [20:0] blink = 21'd0;
  always @(posedge clk50) begin
    if (uart_activity)   blink <= 21'h1FFFFF;
    else if (blink != 0) blink <= blink - 21'd1;
  end

  assign led[7:1]  = uio_in[7:1];
  assign led[0]    = run_active;
  assign led[14:8] = uo_out[6:0];
  assign led[15]   = blink != 0;

endmodule
`endif


// Portable part: POR, bridge, chip, player/recorder. Plain Verilog-2005.
module pemu_rec_top #(
    parameter integer CLK_HZ       = 50_000_000,
    parameter integer BAUD         = 1_000_000,
    parameter integer SCK_HALF     = 5,
    parameter integer TIMEOUT_CLKS = CLK_HZ / 2,
    parameter integer PAW          = 15,          // player entries: 2**PAW
    parameter integer RAW          = 12           // recorder entries: 2**RAW
) (
    input  wire       clk,
    input  wire       rst_n_in,
    input  wire       uart_rx,
    output wire       uart_tx,
    output wire       uart_activity,
    output wire       run_active,
    input  wire [7:0] ui_ext,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe
);

  // Power-on reset (as pemu_fpga_top.v)
  reg [1:0] rst_sync = 2'b00;
  reg [7:0] por_cnt  = 8'd0;
  reg       rst_n    = 1'b0;

  always @(posedge clk or negedge rst_n_in) begin
    if (!rst_n_in) rst_sync <= 2'b00;
    else           rst_sync <= {rst_sync[0], 1'b1};
  end

  always @(posedge clk) begin
    if (!rst_sync[1]) begin
      por_cnt <= 8'd0;
      rst_n   <= 1'b0;
    end else if (por_cnt != 8'hFF) begin
      por_cnt <= por_cnt + 8'd1;
      rst_n   <= 1'b0;
    end else begin
      rst_n   <= 1'b1;
    end
  end

  wire cs_n, sck, mosi, bridge_rst_n, bridge_tx, rec_tx, act_b, act_r;

  uart_spi_bridge #(
      .CLK_HZ      (CLK_HZ),
      .BAUD        (BAUD),
      .SCK_HALF    (SCK_HALF),
      .TIMEOUT_CLKS(TIMEOUT_CLKS)
  ) u_bridge (
      .clk       (clk),
      .rst_n     (rst_n),
      .uart_rx   (uart_rx),
      .uart_tx   (bridge_tx),
      .spi_cs_n  (cs_n),
      .spi_sck   (sck),
      .spi_mosi  (mosi),
      .spi_miso  (uo_out[7]),
      .pemu_rst_n(bridge_rst_n),
      .activity  (act_b)
  );

  wire        hold;
  wire [15:0] play;

  rec_ctl #(.CLK_HZ(CLK_HZ), .BAUD(BAUD), .PAW(PAW), .RAW(RAW)) u_rec (
      .clk       (clk),
      .rst_n     (rst_n),
      .uart_rx   (uart_rx),
      .uart_tx   (rec_tx),
      .activity  (act_r),
      .active    (run_active),
      .hold      (hold),
      .play      (play),
      .uo_out    (uo_out),
      .uio_out   (uio_out),
      .uio_oe    (uio_oe)
  );

  assign uart_tx       = bridge_tx & rec_tx;
  assign uart_activity = act_b | act_r;

  reg pemu_rst_n = 1'b0;
  always @(posedge clk) pemu_rst_n <= rst_n & bridge_rst_n & ~hold;

  wire [7:0] chip_ui  = run_active ? play[15:8] : {ui_ext[7], mosi, sck, cs_n, ui_ext[3:0]};
  wire [7:0] chip_uio = run_active ? play[7:0]  : uio_in;

  tt_um_jeddfadhley_protocol_emu u_pemu (
      .ui_in  (chip_ui),
      .uo_out (uo_out),
      .uio_in (chip_uio),
      .uio_out(uio_out),
      .uio_oe (uio_oe),
      .ena    (1'b1),
      .clk    (clk),
      .rst_n  (pemu_rst_n)
  );

  wire _unused = &{ui_ext[6:4], 1'b0};

endmodule


// Command parser, replies, player and recorder.
//
// Commands (bytes from the PC; arguments are lowercase hex digits):
//   z            player write pointer to 0; reply "k"
//   w + 9 hex    write one 36-bit player entry at the pointer, pointer + 1
//   n + 8 hex    run length T in clocks
//   m + 10 hex   change mask (40 bits: in16 << 24 | out24)
//   j + 8 hex    window: the first event number stored
//   r + 4 hex    inputs held during reset (in16)
//   g            run; reply "k"
//   q            status: "q" + 42 hex + "k" (sw/pemu/recplay.py STATUS_FIELDS)
//   d + 4 + 4    dump entries [addr, addr + count): "d" + 18 hex each + "k"
//   v            reply "vrec1k"
//   S hi lo ...  the bridge's SPI command: its payload is skipped here
module rec_ctl #(
    parameter integer CLK_HZ = 50_000_000,
    parameter integer BAUD   = 1_000_000,
    parameter integer PAW    = 15,
    parameter integer RAW    = 12
) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        uart_rx,
    output wire        uart_tx,
    output wire        activity,
    output wire        active,
    output wire        hold,
    output wire [15:0] play,
    input  wire [7:0]  uo_out,
    input  wire [7:0]  uio_out,
    input  wire [7:0]  uio_oe
);
  localparam integer BIT_CLKS = (CLK_HZ + BAUD / 2) / BAUD;

  wire       rx_valid;
  wire [7:0] rx_data;
  reg        tx_go;
  reg  [7:0] tx_byte;
  wire       tx_busy;

  bridge_uart_rx #(.BIT_CLKS(BIT_CLKS)) u_rx (
      .clk(clk), .rst_n(rst_n), .rx(uart_rx), .valid(rx_valid), .data(rx_data));
  bridge_uart_tx #(.BIT_CLKS(BIT_CLKS)) u_tx (
      .clk(clk), .rst_n(rst_n), .start(tx_go), .data(tx_byte), .busy(tx_busy), .tx(uart_tx));

  assign activity = rx_valid | tx_go;

  // ---------------- run control ----------------
  localparam [2:0] R_IDLE = 3'd0, R_PREP = 3'd1, R_REL = 3'd2, R_RUN = 3'd3, R_DONE = 3'd4;
  reg  [2:0]  rstate;
  reg  [31:0] run_len;
  reg  [39:0] mask;
  reg  [31:0] skip;
  reg  [15:0] reset_in;
  reg  [7:0]  prep_cnt;
  reg         go;            // one-clock start pulse from the parser

  wire        p_ready;       // player: FIFOs primed
  wire        r_done;        // recorder: T clocks recorded

  assign active = rstate == R_PREP || rstate == R_REL || rstate == R_RUN;
  assign hold   = rstate == R_PREP;

  always @(posedge clk) begin
    if (!rst_n) begin
      rstate   <= R_IDLE;
      prep_cnt <= 8'd0;
    end else begin
      case (rstate)
        R_IDLE, R_DONE: if (go) begin
          rstate   <= R_PREP;
          prep_cnt <= 8'd0;
        end
        R_PREP: begin
          if (prep_cnt != 8'hFF) prep_cnt <= prep_cnt + 8'd1;
          if (prep_cnt >= 8'd64 && p_ready) rstate <= R_REL;   // hold drops now
        end
        R_REL: rstate <= R_RUN;                                // player computes clock 0
        R_RUN: if (r_done) rstate <= R_DONE;
        default: rstate <= R_IDLE;
      endcase
    end
  end

  // ---------------- player ----------------
  reg              pw_en;
  reg  [PAW-1:0]   pw_addr;
  reg  [35:0]      pw_data;
  wire             p_underrun, p_err;

  rec_player #(.AW(PAW)) u_play (
      .clk(clk), .rst_n(rst_n),
      .we(pw_en), .waddr(pw_addr), .wdata(pw_data),
      .reset_in(reset_in), .clear(go),
      .prime(rstate == R_PREP), .start(rstate == R_REL), .running(rstate == R_RUN),
      .ready(p_ready), .val(play), .underrun(p_underrun), .err(p_err));

  // ---------------- recorder ----------------
  wire [RAW-1:0] rd_addr;
  wire [71:0]    rd_data;
  wire [31:0]    r_events, r_crc_in, r_crc_out, r_clocks;
  wire [RAW:0]   r_stored;
  wire           r_full;

  // The chip samples `play` at the rising edge of clock t. One clock later
  // its outputs show the result of edge t; the recorder takes both then.
  reg [15:0] play_d;
  reg        live;
  always @(posedge clk) begin
    play_d <= play;
    live   <= rstate == R_RUN;      // the chip has sampled clock t (in play_d) while live
  end

  rec_recorder #(.AW(RAW)) u_recd (
      .clk(clk), .rst_n(rst_n),
      .clear(go), .sample(live && rstate != R_DONE), .run_len(run_len),
      .mask(mask), .skip(skip),
      .s({play_d, uo_out, uio_out, uio_oe}),
      .done(r_done), .events(r_events), .stored(r_stored), .full(r_full),
      .crc_in(r_crc_in), .crc_out(r_crc_out), .clocks(r_clocks),
      .raddr(rd_addr), .rdata(rd_data));

  // ---------------- parser ----------------
  localparam [3:0] P_IDLE = 4'd0, P_ARG = 4'd1, P_SLH = 4'd2, P_SLL = 4'd3, P_SKIP = 4'd4,
                   P_REPLY = 4'd5;
  reg [3:0]  pstate;
  reg [7:0]  cmd;
  reg [3:0]  need;
  reg [39:0] acc;
  reg [15:0] skip_left;
  reg [PAW:0] wptr;

  // replies
  localparam [2:0] Y_K = 3'd0, Y_Q = 3'd1, Y_D = 3'd2, Y_V = 3'd3;
  reg [2:0]   ykind;
  reg [6:0]   yidx;          // character index within the reply (or entry)
  reg [167:0] snap;
  reg [15:0]  d_addr, d_left;
  reg [71:0]  d_word;
  reg [1:0]   d_phase;       // 0: start 'd', 1: fetch, 2: wait, 3: chars
  reg         y_pend;

  assign rd_addr = d_addr[RAW-1:0];

  function [3:0] hexval;
    input [7:0] c;
    begin
      hexval = (c >= "a") ? (c - "a" + 4'd10) : (c - "0");
    end
  endfunction
  function is_hex;
    input [7:0] c;
    begin
      is_hex = (c >= "0" && c <= "9") || (c >= "a" && c <= "f");
    end
  endfunction
  function [7:0] hexchar;
    input [3:0] v;
    begin
      hexchar = (v < 4'd10) ? ("0" + v) : ("a" + v - 4'd10);
    end
  endfunction

  wire [3:0] q_nib = snap[167 - 4 * yidx -: 4];
  wire [3:0] d_nib = d_word[71 - 4 * yidx -: 4];

  wire can_send = !tx_go && !tx_busy && !y_pend;

  always @(posedge clk) begin
    tx_go <= 1'b0;
    pw_en <= 1'b0;
    go    <= 1'b0;
    if (tx_busy) y_pend <= 1'b0;
    if (!rst_n) begin
      pstate   <= P_IDLE;
      need     <= 4'd0;
      acc      <= 40'd0;
      wptr     <= {(PAW+1){1'b0}};
      run_len  <= 32'd0;
      mask     <= 40'h00_00FF_FFFF;
      skip     <= 32'd0;
      reset_in <= 16'h10FF;
      y_pend   <= 1'b0;
      d_phase  <= 2'd0;
    end else begin
      case (pstate)
        P_IDLE: if (rx_valid) begin
          cmd <= rx_data;
          acc <= 40'd0;
          case (rx_data)
            "S": pstate <= P_SLH;
            "z": begin wptr <= {(PAW+1){1'b0}}; ykind <= Y_K; yidx <= 7'd0; pstate <= P_REPLY; end
            "w": begin need <= 4'd9;  pstate <= P_ARG; end
            "n": begin need <= 4'd8;  pstate <= P_ARG; end
            "m": begin need <= 4'd10; pstate <= P_ARG; end
            "j": begin need <= 4'd8;  pstate <= P_ARG; end
            "r": begin need <= 4'd4;  pstate <= P_ARG; end
            "d": begin need <= 4'd8;  pstate <= P_ARG; end
            "g": begin
              if (!active) go <= 1'b1;
              ykind <= Y_K; yidx <= 7'd0; pstate <= P_REPLY;
            end
            "q": begin
              snap <= {1'b0, rstate, 1'b0, p_err, r_full, p_underrun,
                       {(15-PAW){1'b0}}, wptr, r_events,
                       {(15-RAW){1'b0}}, r_stored, r_crc_in, r_crc_out, r_clocks};
              ykind <= Y_Q; yidx <= 7'd0; pstate <= P_REPLY;
            end
            "v": begin ykind <= Y_V; yidx <= 7'd0; pstate <= P_REPLY; end
            default: ;
          endcase
        end

        P_ARG: if (rx_valid) begin
          if (!is_hex(rx_data)) begin
            pstate <= P_IDLE;                      // malformed: dropped
          end else begin
            acc  <= {acc[35:0], hexval(rx_data)};
            need <= need - 4'd1;
            if (need == 4'd1) begin
              pstate <= P_IDLE;
              case (cmd)
                "w": begin
                  pw_en   <= !wptr[PAW];
                  pw_addr <= wptr[PAW-1:0];
                  pw_data <= {acc[31:0], hexval(rx_data)};
                  if (!wptr[PAW]) wptr <= wptr + 1'b1;
                end
                "n": run_len  <= {acc[27:0], hexval(rx_data)};
                "m": mask     <= {acc[35:0], hexval(rx_data)};
                "j": skip     <= {acc[27:0], hexval(rx_data)};
                "r": reset_in <= {acc[11:0], hexval(rx_data)};
                "d": begin
                  d_addr  <= acc[27:12];
                  d_left  <= {acc[11:0], hexval(rx_data)};
                  d_phase <= 2'd0;
                  ykind   <= Y_D;
                  yidx    <= 7'd0;
                  pstate  <= P_REPLY;
                end
                default: ;
              endcase
            end
          end
        end

        P_SLH: if (rx_valid) begin skip_left[15:8] <= rx_data; pstate <= P_SLL; end
        P_SLL: if (rx_valid) begin
          skip_left[7:0] <= rx_data;
          pstate <= ({skip_left[15:8], rx_data} == 16'd0) ? P_IDLE : P_SKIP;
        end
        P_SKIP: if (rx_valid) begin
          skip_left <= skip_left - 16'd1;
          if (skip_left == 16'd1) pstate <= P_IDLE;
        end

        P_REPLY: begin
          case (ykind)
            Y_K: if (can_send) begin
              tx_byte <= "k"; tx_go <= 1'b1; y_pend <= 1'b1; pstate <= P_IDLE;
            end
            Y_V: if (can_send) begin
              case (yidx)
                7'd0: tx_byte <= "v";
                7'd1: tx_byte <= "r";
                7'd2: tx_byte <= "e";
                7'd3: tx_byte <= "c";
                7'd4: tx_byte <= "1";
                default: tx_byte <= "k";
              endcase
              tx_go <= 1'b1; y_pend <= 1'b1;
              yidx <= yidx + 7'd1;
              if (yidx == 7'd5) pstate <= P_IDLE;
            end
            Y_Q: if (can_send) begin
              tx_byte <= (yidx == 7'd0) ? "q" : (yidx == 7'd43) ? "k" : hexchar(snap[167 - 4 * (yidx - 7'd1) -: 4]);
              tx_go <= 1'b1; y_pend <= 1'b1;
              yidx <= yidx + 7'd1;
              if (yidx == 7'd43) pstate <= P_IDLE;
            end
            default: begin   // Y_D
              case (d_phase)
                2'd0: if (can_send) begin
                  tx_byte <= "d"; tx_go <= 1'b1; y_pend <= 1'b1;
                  d_phase <= 2'd1;
                end
                2'd1: begin
                  if (d_left == 16'd0) begin
                    if (can_send) begin
                      tx_byte <= "k"; tx_go <= 1'b1; y_pend <= 1'b1;
                      pstate <= P_IDLE;
                    end
                  end else begin
                    d_phase <= 2'd2;               // rd_addr = d_addr now
                  end
                end
                2'd2: begin
                  d_word  <= rd_data;              // registered read of d_addr
                  yidx    <= 7'd0;
                  d_phase <= 2'd3;
                end
                default: if (can_send) begin
                  tx_byte <= hexchar(d_nib); tx_go <= 1'b1; y_pend <= 1'b1;
                  yidx <= yidx + 7'd1;
                  if (yidx == 7'd17) begin
                    d_addr  <= d_addr + 16'd1;
                    d_left  <= d_left - 16'd1;
                    d_phase <= 2'd1;
                  end
                end
              endcase
            end
          endcase
        end

        default: pstate <= P_IDLE;
      endcase
    end
  end

  wire _unused = &{q_nib, acc[39:36], 1'b0};

endmodule


// Player: a fetcher walks the program (loops on a 2-deep stack) and queues
// CHANGE and BYTE items with their absolute clock numbers; the output
// stage applies each item on its clock.
module rec_player #(
    parameter integer AW = 15
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          we,
    input  wire [AW-1:0] waddr,
    input  wire [35:0]   wdata,
    input  wire [15:0]   reset_in,
    input  wire          clear,     // a new run: clear the flags
    input  wire          prime,     // reset state: fetch ahead, val = reset_in
    input  wire          start,     // compute the value for clock 0
    input  wire          running,   // compute the value for each next clock
    output wire          ready,
    output reg  [15:0]   val,
    output reg           underrun,
    output reg           err
);
  // program memory (block RAM in byte lanes, see rec_ram: registered read)
  wire [35:0] q;               // = mem[pc] when qv
  reg          qv;
  reg [AW-1:0] npc;           // the entry to read at this edge (combinational)
  wire         factive;
  rec_ram #(.AW(AW), .W(36)) u_mem (
      .clk(clk), .we(we), .waddr(waddr), .wdata(wdata),
      .re(factive), .raddr(npc), .rdata(q));

  // item queues: CHANGE {t, value}, BYTE {t, flags, byte}
  reg [47:0] cq [0:15];
  reg [41:0] bq [0:15];
  reg [4:0]  cwp, crp, bwp, brp;
  wire c_empty = cwp == crp;
  wire b_empty = bwp == brp;
  wire c_full  = (cwp[4] != crp[4]) && (cwp[3:0] == crp[3:0]);
  wire b_full  = (bwp[4] != brp[4]) && (bwp[3:0] == brp[3:0]);
  wire [47:0] c_head = cq[crp[3:0]];
  wire [41:0] b_head = bq[brp[3:0]];

  // fetcher: one entry per clock. q holds mem[pc]; npc picks the next.
  reg          fend;           // END reached or program error
  reg [AW-1:0] pc;
  reg [31:0]   acc_t;
  reg [AW-1:0] s_pc0, s_pc1;
  reg [17:0]   s_rem0, s_rem1;
  reg [1:0]    sp;
  wire [1:0]  op = q[35:34];
  wire [17:0] dt = q[33:16];
  wire [31:0] t_new = acc_t + {14'd0, dt};
  wire        top_hit = (sp == 2'd1 && s_pc0 == pc) || (sp == 2'd2 && s_pc1 == pc);
  wire [17:0] top_rem = (sp == 2'd2) ? s_rem1 : s_rem0;

  assign ready = fend || c_full || b_full;
  assign factive = rst_n && (prime || start || running);

  // what the fetcher does with q this clock
  reg f_cpush, f_bpush, f_err, f_end, f_pop, f_push, f_dec;
  always @(*) begin
    npc = pc;
    f_cpush = 1'b0; f_bpush = 1'b0; f_err = 1'b0; f_end = 1'b0;
    f_pop = 1'b0; f_push = 1'b0; f_dec = 1'b0;
    if (qv && !fend) begin
      case (op)
        2'd0: if (!c_full) begin f_cpush = 1'b1; npc = pc + 1'b1; end
        2'd2: if (!b_full) begin f_bpush = 1'b1; npc = pc + 1'b1; end
        2'd1: begin
          if (top_hit) begin
            if (top_rem == 18'd1) begin f_pop = 1'b1; npc = pc + 1'b1; end
            else begin f_dec = 1'b1; npc = pc - q[AW-1:0]; end
          end else if (sp == 2'd2 || dt == 18'd0 || q[15:0] == 16'd0 || {1'b0, q[15:0]} > {1'b0, pc}) begin
            f_err = 1'b1;
          end else begin
            f_push = 1'b1; npc = pc - q[AW-1:0];
          end
        end
        default: f_end = 1'b1;
      endcase
    end
  end

  // output stage
  reg [31:0] tnext;            // the clock whose value is computed at this edge
  reg        sh_on;            // a BYTE is being shifted out
  reg [6:0]  sh_t;             // offset of clock tnext from the BYTE's clock
  reg [9:0]  sh_pl;            // {LAST, FIRST, byte}
  wire c_due  = !c_empty && c_head[47:16] == tnext;
  wire b_due  = !b_empty && b_head[41:10] == tnext;
  wire c_late = !c_empty && c_head[47:16] < tnext;
  wire b_late = !b_empty && b_head[41:10] < tnext;
  wire step   = (start || running);

  // the shifter's step at offset sh_t (sw/pemu/recplay.py _byte_steps)
  wire [6:0] sh_p    = sh_t - (sh_pl[8] ? 7'd4 : 7'd0);
  wire       sh_pre  = sh_pl[8] && sh_t < 7'd4;
  wire       sh_bit  = sh_on && !sh_pre && sh_p < 7'd64 && sh_p[1:0] == 2'b00;
  wire       sh_sckl = sh_on && !sh_pre && sh_pl[9] && sh_p == 7'd64;
  wire       sh_csh  = sh_on && !sh_pre && sh_pl[9] && sh_p == 7'd68;
  wire [6:0] sh_end  = (sh_pl[8] ? 7'd4 : 7'd0) + (sh_pl[9] ? 7'd68 : 7'd60);

  reg [15:0] nv;
  always @(*) begin
    nv = val;
    if (sh_bit) begin
      nv[13] = sh_p[2];                          // SCK: low on even steps
      nv[14] = sh_pl[{1'b0, 3'd7 - sh_p[5:3]}];          // MOSI
    end
    if (sh_sckl) nv[13] = 1'b0;
    if (sh_csh)  nv[12] = 1'b1;
    if (b_due) begin
      if (b_head[8]) nv[12] = 1'b0;              // FIRST: CS_N low, bits HALF later
      else begin
        nv[13] = 1'b0;
        nv[14] = b_head[7];
      end
    end
    if (c_due) nv = c_head[15:0];
  end

  always @(posedge clk) begin
    if (!rst_n || !(prime || start || running)) begin
      fend     <= 1'b0;
      qv       <= 1'b0;
      pc       <= {AW{1'b0}};
      acc_t    <= 32'd0;
      sp       <= 2'd0;
      cwp <= 5'd0; crp <= 5'd0; bwp <= 5'd0; brp <= 5'd0;
      tnext    <= 32'd0;
      sh_on    <= 1'b0;
      val      <= reset_in;
      if (!rst_n || clear) begin underrun <= 1'b0; err <= 1'b0; end
    end else begin
      // ---- fetch ----
      qv <= 1'b1;
      pc <= npc;
      if (f_cpush) begin cq[cwp[3:0]] <= {t_new, q[15:0]}; cwp <= cwp + 5'd1; acc_t <= t_new; end
      if (f_bpush) begin bq[bwp[3:0]] <= {t_new, q[9:0]};  bwp <= bwp + 5'd1; acc_t <= t_new; end
      if (f_err) begin err <= 1'b1; fend <= 1'b1; end
      if (f_end) fend <= 1'b1;
      if (f_pop) sp <= sp - 2'd1;
      if (f_dec) begin
        if (sp == 2'd2) s_rem1 <= s_rem1 - 18'd1;
        else            s_rem0 <= s_rem0 - 18'd1;
      end
      if (f_push) begin
        if (sp == 2'd0) begin s_pc0 <= pc; s_rem0 <= dt; end
        else            begin s_pc1 <= pc; s_rem1 <= dt; end
        sp <= sp + 2'd1;
      end

      // ---- output: the value for clock tnext ----
      if (step) begin
        val   <= nv;
        tnext <= tnext + 32'd1;
        if (c_due) crp <= crp + 5'd1;
        if (b_due) brp <= brp + 5'd1;
        if (c_late || b_late) underrun <= 1'b1;
        if (b_due) begin
          sh_on <= 1'b1;
          sh_pl <= b_head[9:0];
          sh_t  <= 7'd1;
        end else if (sh_on) begin
          if (sh_t == sh_end) sh_on <= 1'b0;
          else                sh_t  <= sh_t + 7'd1;
        end
      end
    end
  end


endmodule


// Recorder: change-compressed samples with clock numbers, event count,
// CRC-32 (zlib) of the inputs and of the outputs over every clock.
module rec_recorder #(
    parameter integer AW = 12
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          clear,
    input  wire          sample,
    input  wire [31:0]   run_len,
    input  wire [39:0]   mask,
    input  wire [31:0]   skip,
    input  wire [39:0]   s,          // {in16, uo_out, uio_out, uio_oe}
    output wire          done,
    output reg  [31:0]   events,
    output reg  [AW:0]   stored,
    output reg           full,
    output wire [31:0]   crc_in,
    output wire [31:0]   crc_out,
    output reg  [31:0]   clocks,
    input  wire [AW-1:0] raddr,
    output wire [71:0]   rdata
);
  reg        wen;
  reg [AW-1:0] waddr;
  reg [71:0] wdata;
  rec_ram #(.AW(AW), .W(72)) u_mem (
      .clk(clk), .we(wen), .waddr(waddr), .wdata(wdata),
      .re(1'b1), .raddr(raddr), .rdata(rdata));

  reg [39:0] prev;
  reg [31:0] ci, co;
  assign crc_in  = ~ci;
  assign crc_out = ~co;
  assign done    = clocks == run_len;

  function [31:0] crc_bytes16;
    input [31:0] c;
    input [15:0] d;
    integer i;
    reg [31:0] x;
    begin
      x = c;
      for (i = 0; i < 16; i = i + 1) begin
        // bytes big end first, each byte LSB first (zlib)
        x = (x[0] ^ d[15 - 8 * (i / 8) - 7 + (i % 8)]) ? ((x >> 1) ^ 32'hEDB88320) : (x >> 1);
      end
      crc_bytes16 = x;
    end
  endfunction
  function [31:0] crc_bytes24;
    input [31:0] c;
    input [23:0] d;
    integer i;
    reg [31:0] x;
    begin
      x = c;
      for (i = 0; i < 24; i = i + 1) begin
        x = (x[0] ^ d[23 - 8 * (i / 8) - 7 + (i % 8)]) ? ((x >> 1) ^ 32'hEDB88320) : (x >> 1);
      end
      crc_bytes24 = x;
    end
  endfunction

  wire first = clocks == 32'd0;
  wire ev    = first || (((s ^ prev) & mask) != 40'd0);
  wire keep  = ev && events >= skip && !stored[AW];

  always @(posedge clk) begin
    wen <= 1'b0;
    if (!rst_n || clear) begin
      events <= 32'd0;
      stored <= {(AW+1){1'b0}};
      full   <= 1'b0;
      clocks <= 32'd0;
      ci     <= 32'hFFFFFFFF;
      co     <= 32'hFFFFFFFF;
      prev   <= 40'd0;
    end else if (sample && !done) begin
      prev   <= s;
      clocks <= clocks + 32'd1;
      ci     <= crc_bytes16(ci, s[39:24]);
      co     <= crc_bytes24(co, s[23:0]);
      if (ev) events <= events + 32'd1;
      if (keep) begin
        wen    <= 1'b1;
        waddr  <= stored[AW-1:0];
        wdata  <= {clocks, s};
        stored <= stored + 1'b1;
      end
      if (ev && events >= skip && stored[AW]) full <= 1'b1;
    end
  end

endmodule


// Test memory: 2**AW words of W bits, one write port, one registered read
// port (old data on a read of the word being written).
//
// It is built only from memories of 4096 words of 8 bits, the one shape
// that is proven on the board with the open-source flow:
//   - a word is split into lanes of 8 bits, so no bit is placed on a block
//     RAM parity pin (a wider memory lost every ninth bit);
//   - a memory deeper than 4096 words is split into banks of 4096, chosen
//     by the top address bits (a 32768 x 8 memory came out in another block
//     RAM mode, in which address bit 0 was stuck at 1 on the board);
//   - a last lane narrower than 8 bits holds its bits twice and reads the
//     AND of the two copies, so that it too is a full 4096 x 8 memory.
// With PEMU_REC_LANE other than 8 (the regression test only) the word is
// stored as the first layout did: one memory per LANE bits, full depth.
module rec_ram #(
    parameter integer AW   = 12,
    parameter integer W    = 36,
    parameter integer LANE = `PEMU_REC_LANE
) (
    input  wire          clk,
    input  wire          we,
    input  wire [AW-1:0] waddr,
    input  wire [W-1:0]  wdata,
    input  wire          re,
    input  wire [AW-1:0] raddr,
    output wire [W-1:0]  rdata
);
  localparam integer NL  = (W + LANE - 1) / LANE;
  localparam integer BAW = (LANE == 8 && AW > 12) ? 12 : AW;   // address bits within a bank
  localparam integer NB  = 1 << (AW - BAW);                    // banks

  // the bank a word is in, and the bank of the word last read
  wire [AW:0] wa_x = {1'b0, waddr};
  wire [AW:0] ra_x = {1'b0, raddr};
  wire [AW-BAW:0] wbank = wa_x[AW:BAW];
  wire [AW-BAW:0] rbank = ra_x[AW:BAW];
  reg  [AW-BAW:0] rsel;
  always @(posedge clk) if (re) rsel <= rbank;

  wire [NB*W-1:0] bq;          // every bank's word, bank 0 lowest

  genvar g, k;
  generate
    for (k = 0; k < NB; k = k + 1) begin : g_bank
      for (g = 0; g < NL; g = g + 1) begin : g_lane
        localparam integer LW  = (W - g * LANE < LANE) ? (W - g * LANE) : LANE;
        localparam integer PAD = (LANE == 8 && LW == 4);       // stored twice
        localparam integer SW  = PAD ? 8 : LW;
        reg  [SW-1:0] mem [0:(1 << BAW) - 1];
        reg  [SW-1:0] q;
        wire [LW-1:0] d = wdata[g * LANE +: LW];
        wire [SW-1:0] wd;
        wire [SW-1:0] qf;                                      // q as the board reads it
        wire [LW-1:0] qo;
        always @(posedge clk) begin
          if (we && wbank == k) mem[waddr[BAW-1:0]] <= wd;
          if (re) q <= mem[raddr[BAW-1:0]];
        end
        if (PAD) begin : g_pad
          assign wd = {d, d};
          assign qo = qf[SW-1:LW] & qf[LW-1:0];
        end else begin : g_nopad
          assign wd = d;
          assign qo = qf;
        end
`ifdef PEMU_REC_PARITY_DROP
        genvar b;
        for (b = 0; b < SW; b = b + 1) begin : g_bit
          assign qf[b] = (b % 9 == 8) ? 1'b0 : q[b];
        end
`else
        assign qf = q;
`endif
        assign bq[k * W + g * LANE +: LW] = qo;
      end
    end
  endgenerate

  assign rdata = bq[rsel * W +: W];

endmodule
