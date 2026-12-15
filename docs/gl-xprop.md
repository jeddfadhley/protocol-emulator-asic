# Power-on with every flip-flop and memory word unknown

On silicon, flip-flops and SRAM words power up at arbitrary values. This
test starts the signed-off routed netlist with every flip-flop and every
SRAM word X (unknown) and checks that, after the reset the docs describe, no
X reaches a pin, an output enable or an engine's timing state.

All numbers come from GitHub Actions run
[48445324960](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48445324960),
workflow `.github/workflows/gl-xprop.yaml` on branch `gl-xprop`.

## Setup

- **Netlist:** the final netlist of gds run 48342849016 (`lock-candidate`,
  commit `05ab6850b`), with its typical-corner cell delays (SDF) at the
  documented 20 ns (50 MHz) clock. No SDF errors or warnings.
- **Flip-flops:** 2,430 (`sg13cmos5l_dfrbpq_1` 2,400, `_2` 30). The
  asynchronous reset pin of every one is tied high, so reset is synchronous
  logic. The PDK's flip-flop model has no initial value: every flip-flop
  starts X.
- **SRAMs:** `PEMU_MEMINIT=x` sets every word and output register of the
  four SRAM macros X.
- **Nothing else is initialised.** Each test is its own simulation, so each
  starts at power-on.
- **Sequence:** the clock runs, `rst_n` is held low for 10 clocks with
  `ui_in[7]` low, then released (`test/rtl_bench.py` `start_clock`), and the
  host loads and starts the program over SPI.
- **Tests (212):** each of the 67 programs in `sw/programs/` loaded into
  engine 0 with the default configuration, started, and run 3,000 clocks;
  and each protocol scenario (`sw/pemu/scenarios.py`) run whole with its own
  checks, except the three long BERT runs that every timed gate-level run
  leaves out.

From the clock edge where `rst_n` rises to the end of the test, the test
fails on any X or Z on `uo_out[6:0]`, `uio_out` or `uio_oe` at any value
change, or in any engine's PC, delay counter, clock-divider counter, divider
setting, timeout counter or timer flags, sampled before every rising edge.
MISO (`uo_out[7]`) is counted, not failed (below).

## Results

| Check | Result |
|---|---|
| Tests with an X on a pin, an enable or engine timing state after reset | 0 of 212 |
| Scenario checks failed | 0 |
| Rising edges with `rst_n` low before every pin and enable is defined | 2, in all 212 tests |
| Clocks with MISO X | 3,556 |

The pins and enables become defined after two clocks of reset, as
`docs/isa.md` states ("within 2 clocks").

**Where X remains.** At the end of the tests these named nets still held X:
`u_core.instr2` (210 tests), `u_core.dma_rdata` (167), `u_core.instr1`
(160), `u_core.instr0` (17). Each is an SRAM read path: the instruction
word fetched from an engine's unwritten instruction memory (a disabled
engine still fetches every clock), and the packet RAM's read data. The MISO
X comes from the same source: the SPI slave reads one word past the end of
a `RAM_DATA` access, and an unwritten word is X; it appears after the host's
last bit. All of these are within the documented limit "memories start
undefined at power-up; the host writes before use" (`docs/isa.md`,
"Memories: write before use"), which also states that reading an unwritten
word changes no register, pin, flag or FIFO. None of these X values reached
a pin, an enable or engine timing state.

## Limits

- Gate-level X is mostly pessimistic (a gate can give X where silicon
  gives a definite 0 or 1), which can add failures but not hide them. The
  SRAM macros' behavioural model is the exception that could be optimistic
  about X; it runs as written by the vendor.
- Before the first clock edge with `rst_n` low the outputs are X, as
  `docs/isa.md` states.
