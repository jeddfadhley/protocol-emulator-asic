# Automated mutation campaign: the 9 survivors of run 48221255573

Run 48221255573 (`mutation.yaml`, branch v5-final, commit 65634bd2, seed
20261205, N = 300): 171 of 180 built mutants killed, 9 survived, 120 did not
build. Mutation modes: `inv` inverts a bit, `const0`/`const1` tie it,
`cnot0`/`cnot1` invert it whenever another bit of the same cell (the control
bit) is 0/1.

Verdicts: (a) equivalent, meaning no input sequence changes any output of
the chip; (b) a real test gap, now killed by a new test; (c) behaviour
outside the spec. No survivor fell in (c).

| id | mutation | what it changes | verdict | evidence |
|---|---|---|---|---|
| 3 | cnot1 `pe_engine.v:90` shl, Y[11] (ctrl Y[13]) | bit 11 of `t = {v,v} << s` in `rotl16(width_mask, ...)` (line 417) | (a) | `rotl16` returns `t[31:16]` only; Y[11] and Y[13] are in the unused low half; `--classify` proves it |
| 38 | const0 `pe_spi.v:111` procmux, B[7] | `if (cs_n) shift_out <= 16'h0000`: B is the constant 0 | (a) | ties a bit that is already 0; `--classify` proves it (equiv_simple/equiv_induct) |
| 124 | inv `pe_engine.v:201` gt, A[0] | `cfg_d[6:4] > 3'd5` with bit 4 inverted | (a) | for 3-bit v, v > 5 is v[2] & v[1]; bit 0 never matters (4,5 -> false; 6,7 -> true either way); `--classify` proves it |
| 146 | inv `pe_spi.v:94` procmux, A[1] | `bitcnt` resets to 2 instead of 0 | (a) | in reset `cs_s` is 11 and `data_phase` 0, which gate every output that reads `bitcnt`; the first clock after reset still sees `cs_n` = 1 and clears `bitcnt`. Yosys SAT miter on pe_spi's ports: no difference within 40 clocks after a reset, with `rst_n` free after clock 3 |
| 173 | const1 `pe_engine.v:276` shr, A[0] | `dmask = 5'b11111 >> side_count`: A is the constant 11111 | (a) | ties a bit that is already 1; `--classify` proves it |
| 180 | const0 `pe_engine.v:443` or, B[7] | `late_val[7]` loses `late[6] & pair_out[7]`: with the differential pair at OUT_BASE 6, a late MOV leaves pin 7 early | **(b)** | killed by the new test below (model and RTL) |
| 248 | cnot1 `pe_engine.v:288` eq, A[2] (ctrl A[0]) | `instr[2:0] == 3'b100` (MOV source 4) with bit 2 inverted when bit 0 is 1 | (a) | the compare needs bit 0 = 0, and then nothing is inverted; `--classify` proves it |
| 262 | inv `pe_engine.v:618` procmux, A[14] | the temporary `crc_w` is 0x4000 instead of 0 when no CRC step happens | (a) | `crc_w` outside its two CRC branches is read only by a formal assertion (line 1055, which needs `f_step`, i.e. a CRC step); with the formal code removed, Yosys deletes the cell as unused, so it is not in the chip |
| 288 | const0 `pe_engine.v:534` shiftx, A[12] | `pins_rot[{1'b0, instr[2:0]}]` with pin 12 tied 0 | (a) | the index is 3 bits, 0 to 7, so bit 12 is never selected; `--classify` proves it |

Cell connections were read from Yosys's netlist of commit 65634bd2
(`dump` by the cells' source locations). "`--classify` proves it" means
`test/mutate_auto.py --classify`'s check (equiv_simple -seq 8 and
equiv_induct on the mutated module) passed, run on the Mac's Yosys 0.69,
which names `$src/...` cells `$<type>$src/...$<n>` but gives them the same
numbers and source locations as the campaign's Yosys 0.70. For survivor
180 the same check reports a difference.

## The new test (survivor 180)

`differential_late_pair` in `test/pin_cases.py`, run on the model
(`sw/tests/test_review_fixes_pins.py::test_differential_late_pair`) and on
the RTL through the SPI pins (`test/test.py::test_differential_late_pair`).
For every OUT_BASE 0 to 15, including the pair that wraps from pin 15 to
pin 0, a `mov pins, x late` with the differential pair on must set PIN_LATE
to both pins of the pair. Checked on the Mac: passes on the model and the
RTL; with mutant 180 hand-applied to a scratch copy of the RTL it fails at
OUT_BASE 6 (PIN_LATE 0x0040, expected 0x00C0); with the same change made to
the model's pair mirroring it fails at OUT_BASE 6 too.

## Why 120 mutants did not build

All 120 were in `pe_core` (98) or the top level (22). The tool writes the
mutated module back as a Yosys netlist, and Yosys names instances of
parameterised modules by a derived name such as
`$paramod\pe_sram\AW=s32'00000000000000000000000000001001`.
`test/mutate_auto.py` mapped that name back to the source module only for
`pe_ram`, the memory of an earlier design. The current design instantiates
`pe_sram #(.AW(9|10))`, `pe_dma #(.N(3))` and `pe_hostdec #(.REG(0|1))`, so
iverilog found no such modules. A second problem stood behind the first:
the netlist is written from a design read with `-DFORMAL`, so `pe_core`'s
netlist connects `pe_sram`'s formal-only ports `f_addr_o`/`f_word_o`, which
do not exist in a normal build.

Fix (in `test/mutate_auto.py`, `make_mutant`): any
`$paramod\<module>\<P>=s32'<bits>...` instance becomes
`<module> #(.P(<value>), ...)`, and connections to `.f_*_o` ports are
wrapped in `` `ifdef FORMAL ``. With the fix, the unmutated netlist of
`pe_core` and of the top level both build and pass the 12-seed co-simulation (Mac, iverilog 12, Yosys 0.69), so a kill in those modules is a real test failure, not a netlist artefact. The sample of
300 does not change (same seed, same Yosys), so the next run scores the
same mutants with pe_core and the top level included.
