# Pin timing on PEMU v5

With the same program, timing settings, host accesses and control decisions, changing the data can only suppress a pin edge. The permitted edge times stay the same for runs of any length. You can calculate them from the program and the manual. [Pad assertions](../formal/ni_pad_chip.vh) · [Instruction timing](isa.md#2-engines)

<!-- draw-summary -->

Outside AI programmers wrote ten transmitters chosen by public draw after the hardware froze. In pre-silicon tests, sigrok decoded **10/10 on the reference model**. The project’s decoder harness accepted **9/10 through SPI in full-chip simulation**. [Model verdicts](https://github.com/jeddfadhley/protocol-emulator-asic/blob/6053262/stranger/results2/results.md) · [RTL verdicts](https://github.com/jeddfadhley/protocol-emulator-asic/blob/6053262/stranger/README.md#rule-8-reruns-on-the-rtl)

<!-- /draw-summary -->

<!-- hero-actions -->

## Serial playground

Engine 0 sends each byte with the same UART program. Engine 1 reads it back. Change the second byte to compare the two pin traces. [Transmitter](../sw/programs/uart_tx.pasm) · [Receiver](../sw/programs/uart_rx.pasm)

<!-- playground -->

## Maple Bus

Maple uses two wires. Each takes a turn carrying a bit while the other signals when to read it. The frame ends with the exclusive-or (XOR) of its header and payload bytes. PEMU has no XOR instruction. The programmer set the CRC polynomial to x⁸ + 1, so shifting the bytes through the checksum unit computes their XOR. The host supplies the header and payload. [Programmer’s notes](../stranger/maple_bus/NOTES.md) · [Host setup](../stranger/maple_bus/attempt.py)

<!-- maple -->

The decoder recovered **24 of 24 payload bytes** across six frames with zero warnings. The complete functional gate-level trace matched the RTL for all 41,221 clocks. The program follows sigrok’s byte order. Interoperation with a Dreamcast would need a separate test. [RTL result](../stranger/results-rule8/test2/maple_bus.rtl.json) · [Gate-level result](../stranger/results-rule8/test2/maple_bus.gl.json) · [Byte order](../stranger/maple_bus/NOTES.md)

## Protocol draw results

For the second draw, the rules and hardware were frozen before a public random number selected ten of the 28 remaining eligible decoders. Each transmitter had a fresh AI programmer with no project history or human help during the attempt. The programmer could read the manual, examples, assembler, model, judge and target decoder. The host could load firmware and supply data. The firmware had to do the protocol work. [Draw and rules](../stranger/README.md#stranger-test-2-2026-12-07) · [Agent instructions](../stranger/prompt.txt)

Sigrok-cli judged the reference-model traces. For the second verdict, the unchanged host program used the simulated chip’s SPI port at its fastest specified rate. The project ran the sigrok decoder on the resulting pins with its own harness. [Sigrok run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47897966685) · [RTL workflow run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47921036859)

<!-- draws -->

**FlexRay ran out of data mid-frame.** Its transmitter consumes one byte every 50 clocks, a two-byte FIFO word every 100 ([firmware](../stranger/flexray/flexray_tx.pasm)). The model bench can write in one clock. A write through the SPI port takes about 220 clocks. The FIFO empties before the host can refill it. This program still fails on the simulated chip. [Host-rate experiment](../test/stranger_slowhost.py) · [Failure analysis](../stranger/README.md#rule-8-reruns-on-the-rtl)

## The timing guarantee

For each of the 15 protocol outputs, the proof establishes a common set of permitted clock edges for two runs of any length. Each pin can change only within its set, in either run. A data value can leave a pin at its current level. Output enables change only on permitted rising edges. The set includes side-set writes, differential mirrors, host pin writes and reset. A `mov pins, src late` can write on a falling edge. The host’s serial return pin (SPI MISO) is outside the theorem. [Pin assertions](../formal/ni_pad_chip.vh) · [Chip harness](../formal/ni_pad.v)

**What the two runs share.** Both start in reset with the chip enabled. Reset, the instruction word at each corresponding engine, and the addresses, strobes and clocks of host register accesses match. Host data must match on writes to CTRL, CTRL2, BANK, IMEM_SEL and engine register offsets 0–6 (including the clock divider, pin setup and timeout). Other payloads may differ. The harness abstracts the SPI register interface, memory read data, multiply-accumulate outputs and line-decoder outputs. [Matched inputs and abstractions](../formal/ni_pad.v)

**What the program can depend on.** Theorem P allows any program when the decisions it consults agree, including branches and their targets, waits and wake conditions, FIFO and multiplier readiness, and skips that cancel control instructions. Theorem C restricts the instruction sequence so that matching environmental answers suffice. It excludes conditional jumps, computed program-counter writes, multiplier accesses, non-environmental wake conditions and skips directly before control or shift-count operations. [Conditions for P and C](../formal/ni_pad_lib.v)

**Counting the clocks.** An instruction takes one engine tick plus its encoded delay and any stalls. In the shipped UART transmitter, each data bit takes eight ticks. After setup, for any shared schedule of FIFO push attempts, different byte values have identical TX write opportunities. The UART proof establishes that the blocking pull and bit counter agree. [Timing manual](isa.md#2-engines) · [UART proof](../formal/ni_uart.v)

**Limits of the proof.** Arbitrary changes in host traffic, other engines’ activity or RAM contention can affect timing. An instruction-memory write can freeze an engine. Contention can delay FIFO service or a multiply-accumulate result. The proof covers digital RTL edges. Physical clock-to-pad delay and glitch freedom on the routed chip are outside its scope. [Host and memory rules](isa.md) · [Proof boundary](../formal/ni_pad.sh)

To check it, run `bash formal/ni_pad.sh` from the repository root. The script checks induction as well as examples that reach the relevant pin writes. [Proof runner](../formal/ni_pad.sh) · [Recorded formal run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47858421343)

## Hardware and area

The host loads three engines over SPI. Each has 512 words of instruction memory, a CRC unit and a receive line decoder. All three share a 1,024-word packet RAM with DMA and a multiply-accumulate unit. The engines drive seven output pins and eight bidirectional pins. [Architecture](isa.md) · [Pin assignments](../info.yaml) · [27 protocols implemented in firmware](new-protocols.md#every-program-with-its-size)

<!-- area -->

The routed 8 × 4 tile is constrained and signed off at 66 MHz (15.15 ns clock period, setup checked at every corner, [src/config.json](../src/config.json)); run it at 50 MHz, so the difference is margin. Two placements of this design used 56.9% and 61.1% of the placement area. Their fast-corner hold margins were +0.05 ns and +0.31 ns respectively. The latter layout was submitted. [Layout notes](v5-layout-notes.md#option-1-working-repair-at-the-slow-corner-6-dec-evening) · [Sign-off run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47723215536)

## Verification

### Formal

**Eight firmware programs checked against their protocol specifications.** [Firmware proofs](../formal/prog/run.sh) · [Formal run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47858421343)

The firmware proofs cover bounded runs. The separate pad-timing proof uses induction. Its negative checks include deliberate faults in the harness and changes to its assumptions. [Negative checks](../formal/ni_pad_sanity.sh)

### Constrained random

**150 random seeds in CI, with 34 named coverage conditions.** [CI run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47643074279)

The checker compares engine state and pins each clock, checks one rotating packet-RAM address each clock, and checks every address at seed end. [Lockstep checker](../test/test_cosim.py)

### AI-assisted

**A reviewer found that a recording could start inverted.** A regression now varies the start phase. [Regression test](../sw/tests/test_autodetect.py#L377-L401) · [Review account](ai-usage.md)

An outside agent wrote 60 blind tests from the public specification and 120 more for named coverage areas. In the local v5 rerun, RTL passed 164 and failed 16. The model passed 162, failed 16 and skipped two raw-SPI tests. Eleven failures expected the host RAM pointer to wrap at word 127. [Test accounting and triage](verification-details.md#5-outside-tests-written-from-the-spec-alone-sealed)

## Limits and reproduction

The draw tested transmitters in simulation. Physical pin captures, receiver behaviour and interoperability with real devices remain unmeasured by this experiment. [Rerun scope](../stranger/README.md#rule-8-reruns-on-the-rtl) · [Receive-test plan](../stranger/RECEIVE-PLAN.md)

The recorded RTL run used commit `9710d38`. The verdict files are in `6053262`. With the toolchain installed, run each command from the repository root at `6053262`. The ten-protocol command exits with status 1 because FlexRay fails. [RTL runner](../test/stranger_rtl.py) · [CI environment](../.github/workflows/stranger-rtl.yaml) · [Tested revision and verdicts](../stranger/README.md#rule-8-reruns-on-the-rtl)

```sh
python3 test/stranger_rtl.py maple_bus  # 24/24 payload bytes
python3 test/stranger_rtl.py test2      # 9 pass, FlexRay fails
./reproduce.sh                         # quick suite, 40 random seeds
```

The quick suite and the 150-seed CI run use different random-test budgets. [Suite options](../tools/reproduce.py) · [Workflow index](https://github.com/jeddfadhley/protocol-emulator-asic/actions)
