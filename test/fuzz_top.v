// Test-only parallel loader. After bring-up the SPI slave and its registered
// decoder drive the core exactly as in project.v. All outputs are passive taps.
module fuzz_top(
    input clk, rst_n, loading, input [15:0] pins, data, input [6:0] address,
    output [6:0] addr, output [15:0] wd, rd, pin_out, pad, oe,
    output [3:0] strobes, output [7:0] flags, output [17:0] levels,
    output [26:0] pcs, output [2:0] annulled, timeout_event,
    output [11:0] issued, output ram_we, output [9:0] ram_addr,
    output [15:0] ram_data, output [2:0] imem_we,
    output [47:0] imem_wdata, output [26:0] imem_addrs,
    output [11:0] status, output miso
);
    wire we, re, rc, pre, next_we, port_sel;
    wire [6:0] spi_addr, next_addr;
    wire [15:0] spi_data;
    wire [67:0] spi_dec, load_dec;
    pe_spi spi(.clk(clk), .rst_n(rst_n), .cs_n_in(pins[12]), .sck_in(pins[13]),
        .mosi_in(pins[14]), .miso(miso), .bus_we(we), .bus_re(re),
        .bus_rc(rc), .bus_pre(pre), .bus_addr(spi_addr), .bus_wdata(spi_data),
        .bus_rdata(rd), .fifo_port(port_sel), .bus_we_d(next_we), .bus_addr_d(next_addr));
    pe_hostdec #(.REG(1)) serial_decode(clk, next_we, next_addr, spi_dec);
    pe_hostdec #(.REG(0)) loader_decode(clk, loading, address, load_dec);
    assign strobes = loading ? 4'b0001 : {pre, rc, re, we};
    assign addr = loading ? address : spi_addr;
    assign wd = loading ? data : spi_data;
    pe_core core(.clk(clk), .rst_n(rst_n), .pins_ext(pins), .pin_out(pin_out),
        .pin_pad(pad), .pin_oe(oe), .bus_we(strobes[0]), .bus_re(strobes[1]),
        .bus_rc(strobes[2]), .bus_pre(strobes[3]), .bus_addr(addr),
        .bus_wdata(wd), .bus_rdata(rd), .fifo_port(port_sel),
        .bus_dec(loading ? load_dec : spi_dec));
    assign flags = core.flags;
    assign levels = {core.rxl2, core.txl2, core.rxl1, core.txl1, core.rxl0, core.txl0};
    assign pcs = {core.u_e2.pc, core.u_e1.pc, core.u_e0.pc};
    assign ram_we = core.u_pram.we;
    assign ram_addr = core.u_pram.addr;
    assign ram_data = core.u_pram.wdata;
    assign imem_we = {core.u_imem2.we, core.u_imem1.we, core.u_imem0.we};
    assign imem_addrs = {core.u_imem2.addr, core.u_imem1.addr, core.u_imem0.addr};
    assign imem_wdata = {core.u_imem2.wdata, core.u_imem1.wdata, core.u_imem0.wdata};
    `define STATUS(e) {e.tx_ovf, e.rx_ovf, e.timed_out, e.stalled}
    assign status = {`STATUS(core.u_e2), `STATUS(core.u_e1), `STATUS(core.u_e0)};
    `undef STATUS
    assign annulled = {core.u_e2.f_eval & core.u_e2.annul,
                       core.u_e1.f_eval & core.u_e1.annul,
                       core.u_e0.f_eval & core.u_e0.annul};
    assign timeout_event = {core.u_e2.ev_timed_out, core.u_e1.ev_timed_out, core.u_e0.ev_timed_out};
    // High bit marks an executed opcode (exclude retries, annuls and delay ticks).
    `define ISSUE(e) {e.f_eval && e.done && !e.annul, e.instr[15:13]}
    assign issued = {`ISSUE(core.u_e2), `ISSUE(core.u_e1), `ISSUE(core.u_e0)};
    `undef ISSUE
endmodule
