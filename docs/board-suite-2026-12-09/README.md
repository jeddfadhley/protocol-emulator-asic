# Board suite on a Basys 3, 2026-12-09

Digilent Basys 3, the `basys3` bitstream of the lock RTL, the chip clocked at 50.000 MHz (the bridge's `C` reply).
Only no-wiring commands were run: nothing was connected to the Pmods except a XIAO RP2040 with every pin an input.
Each log is the terminal output of `python3 -m pemu.fpga <command>` (in `sw/`); the program prints the code name PEMU.

| Command | What it checks | Result | Log |
|---|---|---|---|
| `check` | the host reaches the chip through the UART-SPI bridge | chip ID 0x5045, version 5, 50.000 MHz | [check.log](check.log) |
| `selftest` | on-chip UART loopback: one engine sends, another receives | PASS | [selftest.log](selftest.log) |
| `bringup` | UART, record/replay, USB and Ethernet self-tests | all 4 PASS | [bringup.log](bringup.log) |
| `replay-selftest` | record a signal, replay it, record it again | 24 edges, every interval exact | [replay-selftest.log](replay-selftest.log) |
| `usb-selftest` | USB low-speed packets sent and decoded on-chip | PASS | [usb-selftest.log](usb-selftest.log) |
| `eth-selftest` | a 10BASE-T frame from engine 0 to engine 1 on-chip | PASS | [eth-selftest.log](eth-selftest.log) |
| `demo-all` | the 7 no-wiring checks, including a 240-tick lockstep against the model | 7 of 7 PASS | [demo-all_fixed.log](demo-all_fixed.log) |
| `xray self` at CLKDIV 9, 15, 31 | the UART receiver hit with glitches, against the prediction from its program | 1,275 + 3,567 + 15,311 = 20,153 cells, 0 differ | [9](xray_self_full_fixed.log), [15](xray_self_clkdiv15.log), [31](xray_self_clkdiv31.log) |
| `bert --bits 10000000`, PRBS-7 and PRBS-15 | every bit checked through the on-chip loopback at 142 kbit/s | 65,300,826 + 65,857,583 bits, 0 errors | [7](bert_prbs7_10M.log), [15](bert_prbs15_10M.log) |
| `wire --demo prbs` | the PC names a PRBS-7 signal recorded on-chip and decodes it live | PASS | [wire_demo_prbs.log](wire_demo_prbs.log) |

The first `demo-all` and `xray self --quick` runs failed on a host-tool bug (bytes missing when the tool did not wait for posted writes;
fixed in `sw/pemu/fpga.py`): [demo-all_verbose.log](demo-all_verbose.log), [xray_self_quick.log](xray_self_quick.log); after the fix:
[xray_self_quick_fixed.log](xray_self_quick_fixed.log). No chip fault was found.
