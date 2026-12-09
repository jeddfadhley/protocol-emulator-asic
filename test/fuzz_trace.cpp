// Binary trace for one isolated power-up. Fields are little-endian uint16s.
#include "Vfuzz_top.h"
#include <array>
#include <cstdio>

static unsigned get(const unsigned char* p) { return p[0] | (p[1] << 8); }

int main(int argc, char** argv) {
    VerilatedContext context;
    context.threads(1);
    context.commandArgs(argc, argv);
    Vfuzz_top dut{&context};
    std::array<unsigned char, 6> input;
    while (const auto n = std::fread(input.data(), 1, input.size(), stdin)) {
        if (n != input.size()) return 2;
        dut.pins = get(input.data());
        dut.data = get(input.data() + 2);
        dut.address = input[4];
        dut.rst_n = input[5] & 1;
        dut.loading = input[5] >> 1;
        dut.clk = 0;
        dut.eval();
        unsigned bus = dut.strobes | (dut.addr << 4);
        unsigned wd = dut.wd, rd = dut.rd, miso = dut.miso;
        unsigned wa = dut.ram_we ? dut.ram_addr : 0xffff;
        unsigned wdata = dut.ram_we ? dut.ram_data : 0;
        unsigned iwe = dut.imem_we;
        unsigned iaddr[3]{}, idata[3]{};
        for (unsigned e = 0; e < 3; ++e) {
            if ((iwe >> e) & 1) {
                iaddr[e] = (dut.imem_addrs >> (e * 9)) & 511;
                idata[e] = (dut.imem_wdata >> (e * 16)) & 65535;
            }
        }
        unsigned issued = dut.issued, annul = dut.annulled, timeout = dut.timeout_event;
        dut.clk = 1;
        dut.eval();
        unsigned early = dut.pad;
        dut.clk = 0;
        dut.eval();
        const unsigned fields[] = {bus, wd, rd, miso, wa, wdata, iwe,
            iaddr[0], idata[0], iaddr[1], idata[1], iaddr[2], idata[2],
            issued, annul, timeout, early, dut.pad, dut.pin_out, dut.oe,
            dut.flags, dut.status, dut.levels & 65535u, dut.levels >> 16, dut.pcs & 511u,
            (dut.pcs >> 9) & 511u, dut.pcs >> 18};
        unsigned char output[sizeof(fields) / sizeof(fields[0]) * 2];
        unsigned i = 0;
        for (unsigned v : fields) {
            output[i++] = v & 255;
            output[i++] = v >> 8;
        }
        if (std::fwrite(output, 1, sizeof(output), stdout) != sizeof(output)) return 3;
    }
    dut.final();
    return std::ferror(stdin) || std::fflush(stdout);
}
