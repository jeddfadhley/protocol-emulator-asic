# Pipelined PEMU clock estimate on IHP sg13cmos5l

The implementation target is **80 MHz (12.5 ns)**. Under the project's Tiny Tapeout I/O constraints the projected slow-corner limit is **about 85–90 MHz**. The longest projected paths run from the instruction register to pin control and into the packet SRAM address. The pipelined RTL has no extracted post-route timing result yet.

## Pipeline boundaries

The shelved `origin/v5-pipe` experiment (`d02d7fb`) supplied the one-word
execute register and sequential prefetch design. Its taken-redirect rule
gave the two outcomes of a conditional JMP different instruction costs.
This build reserves a refill from the instruction encoding and its program
location before either outcome is known. Each engine also holds the words
at TRAP and WRAP_BOTTOM in dedicated registers. Both outcomes of a direct
jump to either target can issue the next instruction on the following edge.
The [ISA timing tables](isa.md#21-ticks-and-timing) cover all target classes,
prefixes, stalls and host writes.

The packet SRAM drives a 16-bit response register. The DMA channel and MAC
read tags travel alongside each request, so consecutive consumers get the
right word. TX DMA reserves FIFO space from issue through delivery. SPI
starts its pre-read early and retains the host response until the next
pre-read, including when the external SCK pauses.

The 12.5 ns constraint is a physical design target. The bundled protocol
demonstrations still use their documented 50 MHz system clock. Running a
demo at 80 MHz requires recalculating its divider or instruction delays.
For example, the five-clock 10BASE-T transmitter needs eight clocks per
100 ns bit at 80 MHz.

## Logic depth

Yosys 0.69+post, revision `143eb14f9`, synthesized the same top for both revisions with its default generic ABC mapping. Each combinational cell counts as one level. The cut points are flop outputs and the four SRAM macros. “No path” means the graph ends at a register before reaching the named destination. A depth of zero means a direct connection to a capture flop.

| Launch → destination | v5, `10a86d3` | Pipelined |
|---|---:|---:|
| Instruction SRAM DOUT → pin OUT/OE registers | 59 | No path |
| Instruction SRAM DOUT → instruction SRAM address | 53 | No path |
| Instruction SRAM DOUT → any register input | 59 | 2 |
| Packet SRAM DOUT → any register input | 23 | 0 |
| Instruction register IQ → pin OUT/OE registers | — | 59 |
| Instruction register IQ → instruction SRAM address | — | 62 |
| Any register → any register input | 94 | 93 |

All 16 packet SRAM output bits go directly into the response register. DMA, MAC and SPI consume the registered word. The registered response reaches the MAC result through 22 levels. The two instruction capture levels select the prefetched or cached word. The longest register-to-register cone in the generic graph ends at the MAC's shifted/clamped result register, in both designs. Its accumulated carry and mux depths depend strongly on the cell mapping. Generic storage grew from 2,219 to 2,416 flop bits and the combinational cell count grew from 24,581 to 26,736.

To reproduce from the worktree root, use the same Yosys and ABC for both runs.

```sh
export TMPDIR="$(mktemp -d)"
mkdir "$TMPDIR/base"
git archive 10a86d3 src | tar -x -C "$TMPDIR/base"
(
  cd "$TMPDIR/base" &&
  yosys -Q -q -p "read_verilog -DSYNTHESIS src/*.v; synth -flatten -top tt_um_jeddfadhley_protocol_emu; write_json $TMPDIR/v5.json"
)
yosys -Q -q -p "read_verilog -DSYNTHESIS src/*.v; synth -flatten -top tt_um_jeddfadhley_protocol_emu; write_json $TMPDIR/pipe.json"
python3 tools/pipeline_depth.py "$TMPDIR/v5.json"
python3 tools/pipeline_depth.py "$TMPDIR/pipe.json"
```

## Reviewed fixes on v6

The same flattened synthesis command above, using Yosys 0.69+post and
generic ABC, gives the following longest paths for the v6 port of
`v5-final` (`06d2a4a`). The baseline is the immediately preceding
v6 implementation (`f619c3e`).

| Launch → destination, generic levels | v6 before port | v6 with fixes |
|---|---:|---:|
| IQ → architectural pin OUT/OE inputs | 59 | 59 |
| IQ → rising-edge A7 pad control inputs | — | 60 |
| IQ → instruction SRAM address | 62 | 65 |
| Register → physical data pad | 1 | 2 |
| Register → packet SRAM address | 18 | 18 |
| Instruction / packet SRAM output → any register | 2 / 0 | 2 / 0 |
| Any register → any register input | 93 | 92 |

All 16 packet SRAM outputs still drive only their response flop.
Storage changes from 2,416 to 2,479 bits, and generic combinational cells
from 26,736 to 27,202. The old pad function maps to a generic mux. Its
replacement maps to monotonic AND/OR logic driven by the two registered
controls and the falling-edge sample. The IQ-to-fetch cone is deeper
than either IQ-to-pin cone, so v6 keeps its existing engine priority
merge. These counts measure structure. The frequency estimates below
describe round 1 and await a routed timing comparison.

## Slow-corner forecast

The baseline is the supplied routed `nom_slow_1p08V_125C.max.rpt` from the 20 ns v3 layout trial on the v5 RTL. Its limiting setup path required **17.699 ns (56.50 MHz)**. For each old critical cone, the estimate scales its measured post-SRAM logic and wire delay by the ratio of new to old generic depth. It substitutes a **0.324 ns** flop clock-to-Q, the median among the 33 flop-launched paths in that report's first 1,000 checks. It carries forward the old cone's net setup, skew and uncertainty. The source paths are lines 7–215 (instruction to pins), 7,464–7,625 (instruction to fetch), 114,069–114,196 (packet output), and 151,646–151,806 (packet input). The late pad check is at lines 6,597–6,654.

| Path | Routed v5 components (ns) | Estimate for pipeline (ns) |
|---|---|---:|
| Instruction → pins | 6.494 SRAM + 10.677 logic/wire + 0.528 clock/setup | 0.324 + 10.677 × 59/59 + 0.528 ≈ **11.53** |
| Instruction → fetch address | 6.617 SRAM + 9.660 logic/wire − 0.355 net clock/setup | 0.324 + 9.660 × 62/53 − 0.355 ≈ **11.27** |
| Packet SRAM → response flop | 7.547 routed SRAM clock-to-Q; the old path had 5.001 ns of following logic/wire | **~8.1**, using the old endpoint's ~0.57 ns clock/setup allowance |

The old register-to-packet-SRAM address path also required 11.434 ns. The **IQ-to-pin path and packet SRAM input arbitration** give the longest projected full-cycle delays, closely followed by IQ-to-fetch. The MAC datapath also needs mapped timing. At 80 MHz they have roughly 1 ns of estimated margin. The forecast does not resolve tenths of a nanosecond. The new cache controls, instruction fanout, placement and hold repair can change the post-register delays by more than that margin.

### Falling-edge pad budget

The project's Tiny Tapeout flow uses LibreLane's `scripts/base.sdc`. It sets both input and output delays to `CLOCK_PERIOD × IO_DELAY_CONSTRAINT / 100`. The resolved configuration of the 60 MHz layout trial (run `48036449405`, LibreLane `3.1.0.dev8`) uses `IO_DELAY_CONSTRAINT = 20` and the default PnR and sign-off SDC. Its routed slow report gives an external delay of exactly 3.3334 ns at a 16.667 ns period. The same contract gives **2.5 ns** at 80 MHz.

The worst falling-edge path in the 20 ns reference route runs from pin 10 to `uo_out[2]`. Removing the 4 ns external delay leaves 2.394 ns for clock insertion, clock-to-Q, output logic, wire and uncertainty. At 80 MHz the estimated slack is **6.25 − 2.5 − 2.394 = +1.356 ns**. The new physical implementation still needs setup and hold checks on both pad phases across all three corners.

A board requiring a **fixed 4 ns** output delay has a different budget. That contract would limit the old pad path to **78.2 MHz** (period 12.787 ns). Twelve of its 15 falling-edge outputs would miss 80 MHz by 0.001–0.144 ns (report lines 6,597–7,463). On `uo_out[2]` the NAND2, O21AI and final buffer contribute 0.101, 0.148 and 0.244 ns respectively. The buffer drives only the output port. A physical trial for that board can place and size the final logic at the port and measure whether it can drive the load directly while meeting slew and minimum delay.

## Round-1 verification on 8 December 2026

| Check | Result |
|---|---|
| `formal/run.sh` | Both SRAM configurations passed structural checks. FIFO, engine, DMA, MAC, line decoder and host decode passed BMC and induction at depth 20, and the full core passed at depth 8. |
| `formal/ni_run.sh` | All three non-interference theorems passed. Opposite branch, cancellation and timeout outcomes reached the refill covers. |
| `formal/ni_pad.sh` | All six default groups passed, including rising/falling-edge equivalence, pad footprints, two-chip timing and the concrete UART. |
| `formal/mac_run.sh` | MAC constant timing passed BMC and induction at depth 12. All six intentional timing mutations were detected. |
| Verilator `test/test_cosim.py` | All nine tests passed, including 40 random 3,000-clock runs, cycle-by-cycle fetch-cache and packet checks, and recogniser contention. |
| Additional full-chip SPI tests | A `RAM_DATA` read with concurrent DMA passed at minimum SCK timing, through SCK pauses and an aborted word. The BERT overflow test passed its original cutoff bounds and exact error-position checks. |
| `cd sw && python3 -m pytest -q` | 899 passed, 2 failed, 0 skipped in 44 min 45 s, including real captures and all five real-speed decoders. Both failures were the playground tour and editor browser tests. Chrome exited with `SIGABRT` before loading either page in this environment. The generated playground and JavaScript/Python equivalence tests passed. |

The 50 MHz Ethernet trigger retained its 485-clock nominal latency and passed all 150 phase, frequency and jitter trials. The adjacent kick, snare, hat and rest comparison matched all 1,594 v5 pin transitions and four FIFO word boundaries relative to the first PULL.


## Verification after the reviewed fixes

| Check | v6 result |
|---|---|
| Core and subsystem formal | Both SRAM builds passed structural checks. BMC and induction passed at the default depths, including the full core. |
| Engine timing non-interference | Three theorems passed BMC and induction. All seven refill covers were reached, including taken versus annulled on both target classes and distinct PCs at the successor evaluation. All 17 non-interference sanity checks found counterexamples. |
| Pad timing non-interference | All six groups passed. All 48 intentional changes produced counterexamples. |
| MAC constant time | BMC and induction passed. The solver caught all six timing mutations. |
| Manchester refinement | The reviewed monitor passed 128 clocks of BMC and unbounded induction at step 2. The three covers reached steps 5, 5 and 100. |
| Verilator core | All 13 co-simulation cases and 15 directed engine/decoder cases passed, including the 40-seed × 3,000-clock random lockstep. |
| Icarus pad regression | Restoring the old mux produced a 0→1→0 pulse at 280 ns. With A7, the first transition was at the 290 ns falling edge. |
| Icarus full-chip review checks | 16 expected results, including three out-of-spec SPI examples marked expected failures. In-spec skewed and minimum-phase SPI reads, banked bursts, paused reads under DMA, and the differential-pad transition trace passed. |
| Full Python suite | 933 passed, 2 failed, 0 skipped in 47 min 33 s, including the 61 JavaScript/Python traces and all five real-speed decoders. The tour and editor browser tests both received SIGABRT from Chrome before it returned a page, reproducing round 1. |
