# Automated mutation campaign: results

> This page records the pre-declared run (271/300, 5 Dec) on an earlier commit. On the lock commit the same seed killed 282 of 300; of its 18 survivors, 15 are equivalent (12 proved, 3 by argument) and 3 were test gaps, now covered ([docs/verification.md, section 4a](../docs/verification.md#4a-the-tool-chosen-mutants-that-survived)). The 279 and 29 below are that earlier commit's numbers.

Bugs chosen by a tool, not by us: Yosys's `mutate` command samples cells and
bits evenly across the synthesised design and applies one of five standard
netlist mutations (`test/mutate_auto.py`).

**Parameters, fixed in the script before the first run: seed 20261205,
N = 300, Yosys 0.70+286** (the OSS CAD Suite 2026-11-01 release that the dev
container and `.github/workflows/mutation.yaml` pin). The sample depends on
the Yosys version: the Mac's Homebrew Yosys 0.69 samples different mutants
with the same seed, so every re-run below used the dev-container image
(Yosys 0.70+286), and its sample fingerprint (`7a05f0afc5ddcdc7`) and mutant
descriptions match the campaign's.

## Score

| | |
|---|---|
| **Pre-declared score** (GitHub Actions run 47550608043, 20 shards, 2026-12-05) | **271/300 killed = 90.3%** |
| build errors | 0 |
| survivors | 29 |
| of which provably or demonstrably **equivalent** (no pin or bus difference possible) | 21 |
| of which **real test gaps** | 8 |
| **After adding 5 tests** (the 8 gap mutants re-run, all killed) | **279/300 = 93.0%** |
| killed among the 279 mutants that are not equivalent | 279/279 |

The 271/300 stays the published, pre-declared number. 279/300 is "after
adding 5 tests that were written after seeing the survivors", so it is not
a blind score.

How the 271 were caught: co-simulation 225, chip-test subset 199, only
co-simulation 65, only the chip subset 39, first by the full chip suite 4,
first by formal 3 (27 of the kills are hangs: the run never finished, which
CI also fails).

### Per module

| module | pre-declared | after adding 5 tests | equivalent survivors |
|---|---|---|---|
| pe_core | 67/68 | 67/68 | 1 |
| pe_dma | 27/28 | 27/28 | 1 |
| pe_engine | 124/134 | 127/134 | 7 |
| pe_fifo | 12/14 | 12/14 | 2 |
| pe_spi | 21/27 | 25/27 | 2 |
| top (project.v) | 20/29 | 21/29 | 8 |
| **total** | **271/300** | **279/300** | **21** |

## The 29 survivors

Yosys's mutation modes: `inv` inverts a bit, `const0`/`const1` tie it,
`cnot0`/`cnot1` invert it whenever another bit of the same cell (the control
bit) is 0/1.

How equivalence was checked (column "check"):
- **proof (pins)**: top-level mutants. The mutated top against the original,
  with `pe_core` and `pe_spi` as identical black boxes and internal wire
  names hidden, so only the chip's pins are compared (Yosys `equiv_make` +
  `equiv_simple`; now built into `mutate_auto.py --classify`). The same check
  correctly reports [189] (a real gap) as different.
- **proof (module)**: `mutate_auto.py --classify`: the mutated module against
  the original at the module's outputs (`equiv_simple -seq 8`,
  `equiv_induct -seq 8`). Equivalent at the module's outputs means
  equivalent at the pins.
- **identical netlist**: the mutated cell only feeds a formal `assert`; after
  the assertions are removed the mutant's netlist is byte-for-byte the
  unmutated one.
- **argument**: the module-level check cannot prove it (the module's
  internal state really differs), but the difference can never reach a pin
  or a bus read; the reason is given.

Every one of the 21 equivalent mutants was also run against the 5 new tests,
and all still pass (no new test "kills" a mutant we call equivalent).

| # | mutation | verdict | why | check |
|---|---|---|---|---|
| 30 | cnot1 `pe_engine` side-set value bit 2 (ctrl bit 3), line 566 | equivalent | bit 2 survives the mask only when SIDE_COUNT = 3, and then `side_val` = sd >> 2 has bit 3 = 0, so it is never flipped | proof (module) |
| 36 | cnot0 `pe_core` decode `bus_addr == 0x60` (CTRL), addr bit 0 (ctrl bit 6) | equivalent | the flip happens only when addr bit 6 = 0, and then the address can never equal 0x60 anyway | proof (pe_core, submodules black-boxed; the full flattened check timed out) |
| 41 | const0 `pe_spi` reset value of `data_phase` | equivalent | the reset value is already 0: the mutant is the same circuit | proof (module) |
| 46 | const0 top `pin_out[3]` | equivalent | the top never uses `pin_out` (only `_unused`); the pads come from `pin_pad` | proof (pins) |
| 49 | const1 `pe_spi` `load` ignores the SCK fall | **TEST GAP** | the read word is reloaded every clock until the next SCK rise, so a register that changes after the falling edge leaks into the word (the spec: the word is taken at the falling edge) | killed by `test_spi_read_snapshot` |
| 56 | const0 `pe_dma` `ram_we` in `assert(!(ram_we && host_ram_we))` | equivalent | the cell exists only inside a formal assertion | identical netlist |
| 58 | inv `pe_spi` `shift_in[8]` register output | **TEST GAP** | the stored bit toggles on every clock between SCK rises; with an SCK period of an even number of clocks (the bench always used exactly 8) the toggles cancel, with an odd period writes and command bytes are corrupted. A real host's SCK has no fixed relation to the chip clock | killed by `test_spi_uneven_sck` |
| 71 | const1 `pe_spi` `rw` while the command byte is shifting in | equivalent | `rw` is only used in the data phase, and it is always reloaded from the command byte (bit count 7) before the data phase starts; its value during the command byte is never read | argument |
| 96 | const0 top `pin_pad[15]` | equivalent | pin 15 has no pad (input only); `pin_pad[15]` goes only to `_unused` | proof (pins) |
| 107 | cnot1 `pe_engine` `rotl16(wmask, OUT_BASE)` for MOV to pins, top bit (ctrl bit 22) | **TEST GAP** | with OUT_BASE = 0, the write mask's bit 15 is flipped when bit 6 of the mask is set: MOV pins with 7-15 pins clears PIN_OUT[15], with 16 pins leaves it unwritten. Visible in PIN_OUT/PIN_OE reads and in loopback | killed by `test_engine_corners` |
| 108 | const0 `pe_engine` `rx_push` mux input | equivalent | that mux input is already the constant 0 | proof (module) |
| 126 | cnot1 `pe_engine` diff pair `(late_val & mb) != 0`, bit 9 (ctrl bit 0) | equivalent | `mb` is one-hot; bit 9 is set only when bit 0 already is, and the OR of the bits does not change | proof (module) |
| 127 | const0 `pe_engine` `x == 0` ignores X bit 12 (JMP !x) | **TEST GAP** | `jmp !x` jumps when X = 0x1000. Co-simulation's random X values almost never have only bit 12 set | killed by `test_engine_corners` |
| 134 | cnot1 `pe_fifo` reset clear of word 2, bit 0 (ctrl = word 3 bit 2: same enable) | equivalent | word 2 bit 0 is no longer cleared by reset. A FIFO word is only ever read through the head when the FIFO holds data (host reads of an empty FIFO return 0, PULL/OUT stall, DMA and RAM writes need a non-empty FIFO), and a counted word was always written after reset. The reset clear exists only so that gate-level simulation never sees X | argument |
| 149 | const1 top `pin_out[10]` | equivalent | `pin_out` unused at the top | proof (pins) |
| 151 | cnot1 top `pin_out[6]` (ctrl bit 11) | equivalent | `pin_out` unused at the top | proof (pins) |
| 178 | cnot1 `pe_engine` diff pair `(out_val & mb) != 0`, bit 0 (ctrl bit 6) | equivalent | as #126: one-hot `mb` | proof (module) |
| 185 | cnot1 `pe_engine` `late_val & mb`, bit 0 (ctrl bit 8) | equivalent | as #126: feeds only `!= 0` of a one-hot-masked word | proof (module) |
| 189 | cnot1 top `uio_oe[1]` (ctrl = `pin_oe[15]`) | **TEST GAP** | `uio_oe[1]` = PIN_OE[1] xor PIN_OE[15]: setting the (meaningless) direction bit of input-only pin 15 turns pin 1 into an output | killed by `test_pin_register_isolation` |
| 195 | const0 top `pin_oe[13]` | equivalent | `pin_oe[15:8]` unused at the top (pins 8-15 are fixed direction) | proof (pins) |
| 203 | cnot1 `pe_engine` condition decode `cc == 4` (txdata), bit 1 (ctrl bit 0) | equivalent | the flip needs cc bit 0 = 1, and then cc cannot equal 4 anyway | proof (module) |
| 216 | inv `pe_spi` `shift_in[1]` register output | **TEST GAP** | as #58 | killed by `test_spi_uneven_sck` |
| 231 | const1 `pe_fifo` reset select of the write-data mux | equivalent | the other input is "don't care" (`x`); choosing the data input is a legal refinement | proof (module) |
| 242 | inv top `pin_pad[15]` | equivalent | as #96 | proof (pins) |
| 245 | cnot1 `pe_spi` next read address, bit 1 (ctrl bit 4) | **TEST GAP** | after each word of a read burst the address bit 1 flips when bit 4 is set: bursts through engine 1's registers (0x50-0x5F) and engine 1's FIFO port 0x5F go to the wrong address. Only engine 0 (bit 4 = 0) was ever burst-read | killed by `test_spi_engine1_bursts` |
| 266 | cnot0 `pe_engine` diff pair `out_val & ~mm`, bit 9 (ctrl bit 14) | **TEST GAP** | with a differential pair at OUT_BASE 13 (pins 13/14), the same instruction's write to pin 9 is forced to 0 | killed by `test_engine_corners` |
| 278 | const1 top `pin_out[2]` | equivalent | `pin_out` unused at the top | proof (pins) |
| 282 | const0 `pe_engine` `skip` mux input | equivalent | that mux input is already the constant 0 | proof (module) |
| 296 | const1 top `pin_oe[9]` | equivalent | as #195 | proof (pins) |

Summary: 21 equivalent (17 proven by an equivalence check, 1 identical
netlist, 1 proven with the submodules black-boxed, 2 by argument: #71, #134)
and 8 test gaps.

What the gaps have in common: 4 of 8 are in the SPI interface and depend on
host timing or addresses the bench never used (an SCK period other than
exactly 8 clocks, a register changing during the read's first SCK-low phase,
burst reads with address bit 4 set). Co-simulation cannot see these: it
starts at the register bus, below SPI. The other 4 are corner values that
random co-simulation rarely draws (X = 0x1000, OUT_BASE 0 with 16 pins, a
differential pair at OUT_BASE 13, PIN_OE bit 15).

## New tests (test/test.py)

All five run in about 13 s of simulator time on the RTL, use only the chip's
pins (so they also run on the gate-level netlist), and are in the chip-test
list that `mutate.py`/`mutate_auto.py` use (`mutkit.protocol_tests`).

| test | what it checks | kills |
|---|---|---|
| `test_spi_uneven_sck` | RAM burst writes and reads with SCK halves of 4-7 clocks: fixed 4/5, 5/4, 4/7 and random jitter (odd periods included) | 58, 216 |
| `test_spi_read_snapshot` | reading PIN_IN while MOSI (pin 14) changes half way through the first data bit's SCK-low phase: the word shows MOSI as it was at the falling edge | 49 |
| `test_spi_engine1_bursts` | burst writes and reads of CRCPOLY/CRC/X/Y on both engines (engine 1's addresses have bit 4 set), and a FIFO port burst on engine 1 | 245 |
| `test_pin_register_isolation` | every one-hot and one-cold PIN_OUT/PIN_OE value: each bit reaches exactly its own pad, bits 8-15 of PIN_OE and bit 15 reach none | 189 |
| `test_engine_corners` | the RTL matches the Python model on MOV to pins/pindirs at OUT_BASE 0 with 16, 8 and 7 pins, a differential pair at OUT_BASE 13 with 13 and 16 pins, and `jmp !x` for X = 0 and every one-bit X | 107, 127, 266 |

Confirmation (dev-container image, Yosys 0.70+286):

```
python3 test/mutate_auto.py --only 189,58,216,49,245,107,127,266 -j 4
[189] KILLED  cosim=survived subset=survived full=killed   (test_pin_register_isolation)
[ 58] KILLED  cosim=survived subset=survived full=killed   (test_spi_uneven_sck)
[216] KILLED  cosim=survived subset=survived full=killed   (test_spi_uneven_sck)
[ 49] KILLED  cosim=survived subset=survived full=killed   (test_spi_read_snapshot)
[245] KILLED  cosim=survived subset=survived full=killed   (test_spi_engine1_bursts)
[107] KILLED  cosim=survived subset=survived full=killed   (test_engine_corners)
[127] KILLED  cosim=survived subset=survived full=killed   (test_engine_corners)
[266] KILLED  cosim=survived subset=survived full=killed   (test_engine_corners)
KILLED 8/8
```

The unmutated design passes all five tests.

## Tool fixes found on the way

- `mutate_auto.py`'s description of `cnot0`/`cnot1` was wrong ("AND NOT / OR
  NOT"); Yosys inverts the bit when the control bit is 0/1. Fixed.
- `--classify` compared the top module by flattening the whole chip (too slow,
  and it matched internal wire names, so unused wires counted as
  differences). For the top it now compares only the pins, with the
  submodules as black boxes.
- Running the campaign with a different Yosys silently samples different
  mutants. Use the dev container (or the pinned OSS CAD Suite) for any
  re-run, and check the sample fingerprint.
