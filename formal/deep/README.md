# v5-final formal verification

**Measured on the pre-fix RTL (`65634bd`, before the pad-retention fix `4daffae`); rerun on the lock commit pending.** Only the per-pin release check (`ni_release`) has been rerun on the shipping RTL ([README](#what-the-counterexamples-establish)).
This campaign's RTL is commit `65634bd2c4ec5850bc263640696df5f0a6b53f34`.
The per-property results include the original shell entry points, their covers
and negative controls, and the additional proofs. All depths use the time unit
of the individual harness. [Campaign overview](overview.md) · [Unbounded results](theorems.md) · [Per-property comparisons](results.md) · [Timed attempts](attempts.tsv) ·
[Elaborated assertion and cover index](properties.tsv) · [Counterexample samples](witnesses.tsv) · [Directed replay inputs](replay_inputs.tsv)

## Original inventory

The shipping checkout contains 11 formal shell entry points and zero
SymbiYosys configuration files. They specify 146 SMT jobs across assertions,
inductive steps, covers, and 80 negative controls. Two additional Yosys
hierarchy checks exercise the ASIC and LUTRAM top levels.

| Original runner | Configured jobs | Stock BMC or cover horizon | Stock induction bound |
|---|---:|---|---|
| `run.sh` | 14 | 20 for FIFO, engine, DMA, MAC, line and host decode. Core 8. | Same as each base |
| `ni_run.sh` | 4 | 6 for each engine timing miter | 6 |
| `ni_pad.sh` | 15 | Clock rewrite 11, footprint 2, pin path 6, P/C 8, UART 6. Covers 16, 12 and 20. | Same as each base except the clock rewrite |
| `ni_sanity.sh` | 17 | 13 engine timing mutations at 12 and four RTL mutations at 6 | — |
| `ni_pad_sanity.sh` | 48 | Per-control depths 2, 10, 12, 14 or 20 | — |
| `speed_equiv.sh` | 2 | 5 half clocks | 5 |
| `manchester_spec.sh` | 4 | 128, short base 3 and cover 104 | 3 |
| `mac_run.sh` | 8 | 12, including six mutations | 12 for constant time |
| `prog/run.sh` | 24 | 12 program/configuration safety jobs and 12 covers, with each bound and cover skip in the results table | — |
| `prog/sanity.sh` | 8 | 60, 140 or 365, per mutated scenario | — |
| `superopt/run.sh` | 2 | 110 for the five-word UART and its cover | — |

The repository also contains earlier benchmark timings. Its pad table reports
13 min for P and 22–29 min for C at depth 8, including reset BMC and
induction on a shared 10-core Apple-silicon Mac. Its firmware table reports
WS2812 2 min, SPI dividers 0–3 respectively 30 min / 16 s / 21 s / 34 s,
UART RX 12.5 min, I²C 33 s or 24 min, IrDA 1 min and SENT 7 min at the
listed original bounds. Fresh runtimes on this checkout are in the results
table, including the time spent on interrupted queries.
[Historical pad measurements](../../docs/verification.md#L389) ·
[Historical firmware measurements](../../docs/verification.md#L509)

## What the counterexamples establish

* **Ethernet idle has a finite scope.** With an all-zero 18-bit frame, the
  stock monitor latches `idle_seen` at step 128. At step **786,575**, timeout
  number 12 has fired, the fetch address is 15, both output enables are high,
  and the early and late line states are both positive. The monitor's unit
  counter is saturated at 400. The pair releases again at step **786,580**.
  This five-clock, 100 ns normal link pulse is part of the shipping firmware.
  An indefinitely released pair would contradict the link-pulse requirement.
  The original 135-clock frame check ends long before this event.
  [Firmware](../../sw/programs/eth_tx.pasm) · [Ethernet specification](../../docs/ethernet.md) ·
  [Reproducer](eth_idle_tb.v)
* **A data write can coincide with OE release.** A real engine executes word
  `0xe001` with `PINCFG=0x0290`, SET and side-set based at pin 0. SET writes
  data one while side-set writes direction zero. Pin 0 was driving zero
  before the rising edge. In the core replay the sample at **126 ns** reads
  data one and OE zero. This campaign ran on `65634bd`. The pad-retention
  fix `4daffae` (in the shipping RTL) removes this case: on every release the
  data port keeps its previous value. The per-pin check `ni_release` now
  asserts that hold; its covers reach, on every pin, a release with no data
  write and one whose same-clock write the pad must not take (BMC and
  k-induction depth 24, checked on the shipping RTL).
  The external voltage after release depends on the
  board. [Pin contract](../../docs/isa.md) · [Reproducer](release_tb.v)
* **The original speed-equivalence miter cannot elaborate on this branch.**
  Its gold source is `origin/v5-fixes` at `2cf4d4d044a9`. Yosys cannot pair
  `chip.u_core.u_l2.man_pending.rise.CLK`. Compared with the revision that
  introduced this miter (`703b602`), the only changed Verilog source is
  `pe_line.v`. The additional comparison uses the shipping decoder on both
  sides to isolate the speed changes. The independent Manchester ISA proof
  checks the shipping decoder itself. A direct decoder miter confirms a
  reset-reachable functional difference at step 4. Reset at step 0, write
  LINECFG=0x1050 with pin 0 high at step 1, then BITINC=0x8000 with pin 0
  low at step 2. Step 3 has no write and reads LINESTAT with pin 0 still low. At
  step 4 the shipping/old RX vectors are 6/2 and LINESTAT reads 2/8.
  A second decoder replay puts 1,024 clocks between the two register writes.
  At step 1,027 both RX vectors equal 6 and LINESTAT reads 4/12. The
  writes and the addressed offsets agree in both replays.
  [Reproducer](line_delta.sh) · [Local witness](../build/line-delta/delta.vcd) · [Miter](../speed_equiv.sh) ·
  [Manchester contract](../manchester.md)

* **The five-word UART harness still used the v4 fetch interface.** It fed
  a six-bit next address directly back to the ROM and left the v5 freeze,
  extension-bank and MAC inputs floating. The combinational loop crosses
  instruction decode and next-PC selection. The original BMC fails at step
  14. At step 13, engine PC is zero, no byte has been pushed, and the
  next-address ROM presents address 1, word `0xe700`. The line is low one
  clock later with an empty monitor queue. Mapping that stale loop also
  gives an inconsistent assumption set at step 1. The corrected harness compiles
  the same registered nine-bit fetch, controls and monitor as the shipped
  UART, selecting the five-word ROM. The original model and the repaired
  comparison have separate rows. [Shared harness](../prog/uart_tx_spec.v)

## Reproduction

Run the shell entry points from the checkout with Yosys, Yices and Python on
PATH. Use one process at a time. The historical gold ref must be available for
the speed comparison. For a fresh private temporary directory and a single
worker in the pad mutation runner:

```sh
export TMPDIR="$(mktemp -d)" NI_JOBS=1
formal/deep/run.sh
formal/deep/spi_readback.sh
NI_PAD_ONLY="release xh_induct" formal/ni_pad.sh
NI_PAD_ONLY="P_induct C_induct" formal/ni_pad.sh
SPEED_COMMON_LINE=1 DEPTH=16 formal/speed_equiv.sh
SPEED_COMMON_LINE=1 SPEED_RELATION=1 formal/speed_equiv.sh
formal/deep/irda_tail.sh
formal/deep/terminal.sh
formal/deep/uart_induct.sh
formal/deep/sent_induct.sh
formal/deep/spi_master_induct.sh
formal/deep/eth_link.sh
formal/deep/line_delta.sh
```

The campaign ran on arm64 macOS 14.5 with Yosys 0.69+post (143eb14f9cc5),
Yices 2.7.0 and Icarus Verilog 12.0.
The ledger records the runner, solver arguments, model checksum, worktree
directory, last log-write timestamp and elapsed wall time. Five
measurements use the native log's creation and last-write timestamps,
including the first interrupted engine BMC and the original core induction. One I²C mutation finished writing its failing trace as its time cap expired.
The ledger identifies the timing source and marks unavailable exit codes.
One 64-step MAC BMC retry reused the preceding attempt's log filename.
Both runs passed. The structured result and 28.588 s monotonic timing survive
for the first attempt. The second attempt retains its full transcript and
took 28.908 s. The first ledger row leaves the raw log and timestamp blank.
The untouched stock five-word UART harness and its mapped legacy variant have
different model hashes. Models and constraints named `build/…` are relative to `formal/`.
The speed miter runs from the repository root. The full logs and VCDs from
this worktree are under `formal/build/evidence/`. Each source reference in the
property index is relative to the runner's elaboration directory. It groups
identical source locations across models. The mutation table identifies the
deliberately changed properties separately. The directed-replay input table
preserves the exact additional constraints used to obtain short mutation
witnesses. For example, extract the `p_rx_gate_replay` test stimulus with
`awk -F '\t' '$1=="p_rx_gate_replay" {print $3}' formal/deep/replay_inputs.tsv`
and pass it to the original mutation model with `--smtc`.

To reproduce an original SMT job, use the unmodified runner from
`65634bd2c4ec5850bc263640696df5f0a6b53f34` for elaboration. For the deeper
program models whose ledger directory is `formal/build/mapped/formal`, use
`FORMAL_MAP=1` with the recorded harness and solver flags. The new
`deep/` entry points elaborate their own protocol-only models on the frozen
engine. These harnesses drive decoded writes from their scripted host
transactions. The standalone host-decode theorem checks the registered chip
decoder against its combinational decode. The positive engine jobs discharge
the embedded FIFO and engine assertions separately.

The two concrete counterexamples can be replayed with Icarus. The first
command set fails on the overstrong OE assertion. The second one checks the
Ethernet monitor after each settled clock and fails on its first forbidden
post-idle positive level. Omitting the plusargs runs each witness to completion.

```sh
mkdir -p formal/build
iverilog -g2012 -DNO_DUMP -s release_tb -o formal/build/release_tb \
    src/*.v test/tb_core.v formal/deep/release_tb.v
vvp formal/build/release_tb +assert_stable
python3 formal/prog/gen.py eth_tx formal/build/eth_tx.vh out_base=0 set_base=0 \
    side_base=0 out_count=1 set_count=1 diff=1 out_right=1 autopull=1 \
    timeout=0xffff crc_init=11 y=11
iverilog -g2012 -gno-assertions -I formal/build -s eth_idle_tb -o formal/build/eth_idle \
    src/pe_fifo.v src/pe_engine.v formal/prog/eth_tx_spec.v formal/deep/eth_idle_tb.v
vvp formal/build/eth_idle +assert_idle
```

## Proof boundaries

* The FIFO standalone theorem assumes legal push/pop requests. Its instances
  inside the engine assert those obligations. The DMA theorem and its core
  integration cover the DMA-side preconditions. The new DMA checker uses its
  own address and remaining-count registers for each channel. It checks both
  the selected RAM address and the state after simultaneous host writes and
  transfers, including legacy wrap at 128 and extended wrap at 1,024.
  A finite count decreases once per issued transfer. The continuous-transfer
  sentinel `0x7ff` keeps the count fixed while the address advances.
* The host SPI checker counts synchronized SCK rising edges down from 8 for
  the command and 16 per data word. It uses the DUT's sampled direction to
  distinguish reads and writes. Its clock alternates every solver step, so
  the falling-edge synchronizer is active. CS deassertion abandons the
  partial count. The payload proof also reconstructs the direction, command
  address and 16-bit write data from synchronized MOSI. It checks the
  seven-bit address increment at read and write commits and the fixed
  addresses of streaming ports. Its 64-state reset base took 1.003 s and
  its one-predecessor induction step took 0.083 s. The cover-only stimulus
  exercises SCK at one eighth of clk. Four two-word traces reached the second
  read commit at half-step 653 or the second registered write at 655 in
  7.474 s. They exercise register address wrap from 0x7f to 0x00 and the
  fixed FIFO and RAM addresses 0x4f and 0x69. The writes deliver 0x1234
  followed by 0xbeef.
* The readback proof checks each physical MISO bit against the arbitrary
  16-bit bus value sampled on the read-load strobe. It also checks the SRAM
  prefetch one system clock before load, the load on the first bit and
  commit on the last bit. CS stays asserted for a burst of unlimited length.
  The host may launch on either system-clock edge and independently hold SCK
  high or low for any number of clocks once its four-clock minimum is met.
  The 320-half-clock base passed in 64.995 s and the k=8 step in 0.298 s.
  Both launch alignments reached three RAM reads returning 0xa55a, 0x0f31
  and 0xc087 at half-step 913, including a stretched high and stretched low
  phase. The two covers took 6.380 s together. A fixed-rate run also checked
  1,024 half-clocks in 11.055 s. [Readback checker](spi_readback.v) ·
  [Reproduction](spi_readback.sh)
* The clock-rewrite certificate checks that the two generated netlists have
  identical combinational logic, assignments and wiring after normalizing
  the clock guards. It counts **151 rising** and **one falling** register
  blocks. The one-bit induction proof checks each replacement with arbitrary
  D on every half clock, starting from the same zero initialization used by
  the direct miter. Applying that transition to every bit preserves equal
  register state and therefore equal feedback and outputs at the next step.
  The original monolithic comparison and wrong-edge mutation remain in the
  inventory.
* For fixed finite firmware transactions, a reset BMC checks the original
  protocol assertions throughout the transfer and proves entry to an idle
  invariant at its final step. A separate induction job asserts that same
  invariant and the waveform properties at every step. Both obligations
  must pass to obtain an unbounded result for the specified transaction.
  The three SPI divider cases use the stock back-to-back push schedule.
  The standalone engine and FIFO proofs cover their internal assertions.

* For arbitrary UART TX push times, the strengthened theorem relates the
  independent monitor’s bit index and queue to the engine’s PC, instruction
  delay, X, shift register and FIFO contents. The 32-clock reset base starts
  checking the configured state at clock 13. Both the six-word and five-word
  programs close with one predecessor state. The two-push limit is the stock
  stimulus contract. [UART relation](uart_relation.v)
* For SENT, seven clocks of external falling-edge history identify the
  synchronized WAIT, timestamp instructions and RX FIFO delivery. The
  pointer relation proves that the pushed interval reaches the monitored
  FIFO head. From the second falling edge onward the word equals the
  interval modulo 65,536. The stock pulse-width and spacing assumptions
  permit indefinitely many falling edges. [SENT relation](sent_relation.v)
* The divider-zero SPI firmware proof allows the two pushes at arbitrary
  clocks. It ties each SCK phase to the four firmware instructions, relates
  transmitted and received prefixes to the two shift registers, and counts
  the buffered words independently. The existing monitor checks arbitrary
  device bytes, garbage during settling, and every permitted per-bit delay.
  [SPI relation](spi_master_relation.v)
* The additional Ethernet theorem runs the original frame assertions through
  the first TP_IDL release and then checks both half clocks against an
  independent stopwatch. Each period comprises twelve groups of 65,537
  clocks and eight final clocks. The pair is released for 786,447 clocks and
  positive for five, giving **786,452 clocks (15.72904 ms)** per period.
  A 144-clock base checks the frame for every 18-bit value and establishes
  entry to this state. A one-predecessor step proves every later period.
  [Periodic pulse checker](eth_link.v) · [Ethernet specification](../../docs/ethernet.md)
* The scoped speed proof checks the original chip-level trigger at reset.
  It establishes equality of the clock and twelve retained register values,
  and proves that the nine gate mask registers equal the widths and rotations
  specified by PINCFG and PINMAP. The induction model checks this relation
  without assuming the original trigger. A separate one-state query with
  initialization disabled checks the original miter under the proved
  relation. It covers all 618 comparison outputs for the pads, cut register
  inputs and SRAM interfaces. [Retained-state relation](speed_relation.py)


### Full-chip pad timing

**Status: stale, fails locally on the frozen tree.** The split proof below
(`NI_PAD_ONLY=P_induct formal/ni_pad.sh`, [pad_induct.py](pad_induct.py))
predates the pad-retention fix: its helper invariant at `pad_induct.py:23-24`
equates `pad_if_high` with `pin_out | pin_late`, but `src/pe_core.v:463-464`
now holds the pad flops on a release. On the frozen tree its base case
fails (`Assert reset.smtc:10 failed`; reproduced by a reviewer with Yosys
0.69). The timings below are from the RTL before that fix. The direct k=8
proof of Theorems P and C in CI (`formal-pads` run 48342880770) is not
affected; it does not use these invariants.

The two original physical-pad miters run with their original input contracts
and memory, MAC, line-decoder and host-interface cuts. The split proof checks
the original assertions and 27 local register invariants for the first five
half-clocks. In each preservation query, both arbitrary predecessor states
satisfy that complete conjunction. Each successful query establishes a
group of conclusions at the next half-clock. Later queries may use those
proved conclusions at the same final state.

The last 13 groups check rising- and falling-edge data, OE, and the
falling-edge pin sample. A separate arbitrary-state query verifies that
their conjunction implies the five physical-pad assertions in the original
SMT model. The runner checks the complete original assertion inventory
before projecting the final goals. The matched-decision miter has 67
original assertions, a 1.656 s base and 31 successful step or recombination
queries totaling 59.603 s. The restricted-program miter has 76 original
assertions, a 1.407 s base and 34 successful queries totaling 52.512 s. Fresh runs through the public shell entrypoint, including
elaboration, completed in 69.229 s and 57.805 s respectively. The original
unsplit models also closed directly at k=4 with the bound increased to 16
half-clocks. The matched-decision case took 578.567 s and the
restricted-program case took 1,165.302 s. The depth-16 matched-decision
reset BMC discharged all eight states of the stock horizon and began
checking step 8 at 408 s, as shown by the solver's whole-second timestamps.
[Reproducible certificate](pad_induct.py) · [Original theorems](../ni_pad.v)
