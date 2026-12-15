# Round 1 — methodology, ambiguities and limitations

## Independence and validation

Only the six supplied non-directory files were inspected: `BRIEF.md`, `API.md`, `spec/isa.md`, `spec/programming.md`, `tools/pemu_asm.py`, and the permitted example `examples/test_example_uart_tx_bit_time.py`. No implementation, RTL, model, repository, existing project tests, protocol examples outside the kit, or web sources were accessed. No accidental exposure occurred. The supplied example informed API use only; its UART test was not duplicated.

The ISA is the normative source. Assembly is used as a convenience, not as evidence for expected behavior. Tests 05–07 and 60 use independently derived raw instruction words to exercise hardware encodings and instruction memory selection. All assembly source strings were checked using the supplied assembler. Every Python file was parsed and compiled; the single `async def test(bench)` entry point, assert messages, docstring fields and exact quoted text were checked. Test 36 was changed to measure FIFO levels at two single-step checkpoints rather than assuming the value semantics of a narrow OUT to ISR. CRC expected values are calculated by a small recurrence derived directly from section 2.3, not with a vendor library. No expected result was fitted to an execution of the chip.

No actual model, RTL or FPGA execution was possible with this kit. Syntax/assembly validation is not proof that the tests pass or that the chip is correct. No stand-in implementation is included or used as a substitute for the real backends. No pass/fail result about the chip itself is asserted here.

Tests target short programs, finite waits, and a nominal RTL SPI access budget under 20,000 clocks each. This is an estimate, not a measured upper bound: host-access costs are unspecified. The largest raw instruction memory loads are 64 words (roughly 12–14k clocks for one command plus 16 bits per word at clk/8, before backend overhead). FPGA host latency may be substantially larger, as API.md warns. The hard 200,000-clock limit cannot be guaranteed from the kit alone. No test uses a host access duration to derive a timing expectation; recorded edges, TIME, step, stable final states and sufficiently long stalls are used instead. A recorder is given baseline samples before starting an engine. Tests with raw `bench.spi` are expected to SKIP on the model, as API.md specifies.

## Ambiguities and interpretive decisions

### 1. Input synchronizer and tick sampling (test 17 — low confidence)

ISA 1: “Inputs pass through a 2-flop synchronizer, so engines see a pin change two clocks after it happens.”

API 5: “The external drive returned for clock `t` is applied immediately (still in the second half of clock `t`), so the chip's input flops capture it first at rising edge `t + 1`.”

If the engine evaluates on the same rising edge using the old synchronized register value, the first flop captures at t+1, the second updates at t+2, the WAIT succeeds at t+3, and the subsequent SET produces a marker at t+4. If “engines see ... two clocks after it happens” means the instruction itself evaluates the newly updated synchronized value at t+2, the marker is at t+3. Test 17 explicitly tests the first reading; a one-clock difference is an ambiguity to resolve, not automatic evidence of a chip bug. Recommend explicitly specifying when a synchronized input is visible to the instruction evaluator relative to both flop updates and the callback timeline.

### 2. Simultaneous restart and clock-divider phase (tests 11, 31, 55 — medium confidence)

ISA 2.1: “With `CLKDIV = N`, a tick happens every N+1 clocks.” ISA 4: “**Restart** resets PC, the delay counter, ISR, OSR (count 16, empty), the timeout counter, the edge-armed bit and recorded level, the armed WAKE condition, a pending SKIP cancel, TIME and the clock divider.” The CTRL entry says “Write-only pulses, acting on the clock after the write”.

The natural reading is that both divider-zero engines started/restarted by one CTRL write evaluate in phase. However, the specification does not literally state first-tick phase or whether restart and an evaluation may occur on the same edge. Tests 11 (side-set during a delay), 31 (DMA arbitration) and 55 (event flag priority) rely on aligned ticks, not on the absolute time of the first tick. A differing first-tick phase could invalidate the simultaneous-collision premise. The DMA test intentionally directs both RX channels to the same RAM address to make ordering observable even after slow host reads. A final word matching the expected value does not on its own prove that at most one transfer happened per clock. The specification could explicitly state shared restart phase and the priority of restart vs. a tick.

### 3. Restart, FIFO contents and sticky status

ISA 4: “**Restart** resets PC, the delay counter, ISR, OSR (count 16, empty), the timeout counter, the edge-armed bit and recorded level, the armed WAKE condition, a pending SKIP cancel, TIME and the clock divider. It does not affect the DMA channels. It keeps X, Y, CRC and the configuration. **Step** runs one tick of a disabled engine. **Flush** empties both FIFOs of an engine.”

FIFO contents are not in either the reset or explicit keep list. Since FLUSH is separately specified, several tests preload TX before `bench.start`, interpreting restart as preserving the FIFOs. The same reasoning suggests sticky overflow/timeout bits persist until W1C, but the interaction of RESTART with sticky bits is not explicitly listed. No test requires a particular raw OSR value after restart (only the empty-count semantics); the phrase “OSR (count 16, empty)” could mean the stored word is zero or merely logically empty. Initial ISR reset value is taken to mean zero; test 56 checks it explicitly after restart. The reset table uses “-” for ISR, OSR, STATUS and FIFO; explicitly listing their initial values and count states would remove ambiguity.

### 4. Step, delay and restart arbitration

ISA 4: “**Step** runs one tick of a disabled engine.” This supports stepping stalled instructions and advancing TIME even when EN=0. The spec does not explicitly describe STEP with an enabled engine, nonzero CLKDIV, simultaneous RESTART/STEP/FLUSH pulses, or whether a step should update the divider phase. Tests use disabled, divider-zero engines and separate pulses to avoid these unspecified interactions. API 2 guarantees pulse effects have occurred by the time write returns, so the subsequent read is legitimate.

### 5. WAIT PIN/EDGE index wrapping

ISA 3 WAIT table: “pin `IN_BASE + index` == pol”; for EDGE, “`index[2:0]` selects pin `IN_BASE + index[2:0]`.” ISA 3 Pin writes: “Writing n bits at base b sets pin `(b + k) mod 16` to bit k of the value.”

The modulo rule is explicit for writes and PINS sources are rotated right by IN_BASE. It is not explicit for WAIT PIN/EDGE indexes that sum to 16 or more. Likely they wrap, but they might be reserved or use another interpretation. Tests use valid unwrapped WAIT input indexes and exercise write wrapping separately. Recommend stating the rule for relative input indexes.

### 6. Differential pair wrapping and order of writes

ISA 1: “With `PINCFG.DIFF` set, every write an engine makes to pin `OUT_BASE` (value or direction, from any instruction or side-set) is also applied to pin `OUT_BASE + 1`: the value inverted, the direction the same. The mirrored write replaces any other write by that engine to `OUT_BASE + 1` in the same tick.”

It does not explicitly define the pair for OUT_BASE=15, whose second member is index16 if addition is not modulo. Test 53 avoids that case. Another edge case is an instruction and side-set both writing OUT_BASE plus an independent side-set write to the paired pin; the combination of side-set precedence and mirror precedence suggests mirror the final OUT_BASE write after intra-engine arbitration, but the spec does not state the ordering algorithm. No test expects an outcome for that three-way conflict. The guide says the paired pin “always carries the inverse” whereas the normative text only guarantees engine writes to OUT_BASE are mirrored. The guide should not be read as prohibiting a later unrelated host write to the paired pin.

### 7. What counts as a late-flag-clearing write?

ISA 1: “Each pin remembers whether its last value write was late (`PIN_LATE`). Any other value write, by an engine or the host, clears that.” ISA 4: PIN_SET is “write only: `PIN_OUT |= value`” and PIN_CLR is “write only: `PIN_OUT &= ~value`”.

The natural reading is that an ordinary value write to a pin clears its late flag, even if the logical value does not change. For PIN_SET/CLR, a zero mask bit is either an untouched pin (thus its late flag stays) or part of a whole-register write (thus all late flags clear). Test 52 clears the single pin with an explicitly asserted mask bit and does not require preservation of unrelated late flags. Direction-only writes should not clear PIN_LATE because they are not value writes, but the pad timing when direction changes on a pin with a stored late value is not specified in detail. The behavior of a late flag during value writes that are overridden by another source is likewise worth formalizing.

### 8. DMA concurrency and host writes

ISA 3a: “A host write to a `DMAn` register in the same clock as a transfer wins over the channel's own update; FLUSH empties the FIFOs after any transfer in that clock.” For TX, transfer requires that “the host is not writing that engine's FIFO port, and the host is not loading a read of `RAM_DATA` in the same clock”; for RX, it requires that “the host is not committing a read of that FIFO port, and the host is not writing `RAM_DATA` in the same clock.”

The register update winner is clear, but the phrase “wins over the channel's own update” could mean that an already eligible transfer still moves a word while only its address/count update is discarded, or that rewriting DMAn suppresses the transfer entirely. The first reading fits the literal text best. Neither is tested because API 2 provides no guarantee about the clock on which a host access lands. Tests 31, 47 and 48 probe observable arbitration, sustained transfer, terminal counts, ring operation and addressing without host timing assumptions. Exact same-clock host-versus-DMA collisions and host-versus-engine write priority remain untested (see below).

### 9. Shift register overflow and bit ordering

ISA 2 state table gives an ISR/OSR bit count “of 0-16”. ISA 2.4 says “after an `IN` that brings the ISR count to `PUSH_THRESH` or more” and “before an `OUT`, if the OSR count is at least `PULL_THRESH`”. It does not explicitly say what happens to counts if more than 16 bits are shifted without push/pull. Saturation at 16 is a plausible reading of the state range, but the behavior is not fully specified. Counts in dedicated count tests remain at or below 16. Some CRC tests exceed 16 cumulative IN bits with AUTOPUSH disabled, but their assertions depend only on completed one-bit instructions feeding CRC, not on the ISR count. The normal interpretation of narrow right IN is that the low n source bits preserve their order when inserted at the top of the ISR. OUT destinations describe a destination and count but do not explicitly define zero-extension for every narrow register write. Test 36 checks the ISR count without requiring a narrow assignment value. Tests 34, 35 and 38 use the conventional preserved-order/zero-extended interpretation.

### 10. Stalled evaluation and side effects

ISA 2.4: “If the RX FIFO is full, the IN stalls instead.” ISA 2.1: “A stalled instruction runs again on the next tick.” Together these imply a threshold-crossing stalled IN does not commit the shift, so that repeated evaluations do not corrupt the ISR (test 39). CRC_IN is explicitly tied to “every completed `IN src, 1`”, so repeated stalled evaluations should not advance it. A more explicit transactional rule for all stalled instructions and CRC side effects would be useful; side-set, WAIT arm state and timeout counters are intentional exceptions to a blanket no-side-effect rule. A combined CRC-with-stalled-autopush case is not included in this round.

### 11. Sticky overflow and stalled status

ISA 4 STATUS has `[11] STALLED, [12] TIMED_OUT, [13] RX_OVERFLOW, [14] TX_OVERFLOW. Write 1 to bits 12-14 to clear them.` It is not explicit whether STALLED reports the previous evaluation, a current condition independent of evaluation, or whether it changes during a delay tick, after disable, or exactly on a trap. Tests read STALLED only after a stable running blocked state (and do not assert the exact tick it clears). W1C is tested with TIMED_OUT; RX/TX overflow are tested as sticky reports of dropped data, but their W1C interactions with simultaneous new overflow are not tested.

### 12. Event flag ordering vs. condition sampling

ISA 3: “Engine 0 applies first, then engine 1, then a host write to `FLAGS`, `FLAG_SET` or `FLAG_CLR` applies on top.” This describes write precedence, but not whether engine 1's condition evaluation sees a flag set by engine 0 on the very same tick or the preceding state. Test 55 only asserts final writes, not this read-after-write timing. Likewise, the priority of a host flag write and a WAIT flag auto-clear in the same clock is clear for writes but is difficult to align via the portable API.

### 13. SPI write-only and read-only registers, partial-word boundaries

ISA 4 explicitly says IMEM “Reads return 0.” PIN_SET/CLR and FLAG_SET/CLR are labeled “write only”, but a returned value for reading those registers is not explicitly defined. CTRL pulse bits are “Write-only pulses”; they could read zero or be unspecified. Test 60 asserts the documented zero IMEM reads only. Tests 57 and 58 check a FIFO read aborted at 15 data bits and ordinary/streaming burst addressing. RAM aborted-read increment is explicitly documented but not separately tested. The SPI rule for address increment does not specify the address after 0x7F, or behavior of incomplete write words. These boundary cases should be specified before a strict test assumes an answer.

### 14. Condition timing and reserved encodings

ISA 2.5: “the next instruction is **cancelled**: it does nothing ... but it still takes its `1 + delay` ticks and still drives its side-set.” This is clear for WAIT and JMP. A question not tested is whether a pending WAKE is consumed by a cancelled WAIT and how a skipped WAKE affects a prior armed state, especially when the previous instruction itself was a SKIP or WAKE. The ordinary next-completion rule suggests it is consumed. ISA 3 says MOV op 3 for destinations other than PINS/X/Y “acts as none”; it also labels SET destination 7 reserved (NOP). The assembler has no canonical spelling for many such encodings. Tests use only documented encodings and avoid assuming behavior of unspecified/reserved operand bits. OUT destination 7 is described as NULL, though the assembler does not expose it; an additional raw-word test would be useful.

## Coverage limitations / suggested follow-up

This round contains 60 tests, at the upper end of the requested range. It prioritizes exact tick behavior, annul/wake/timeout interactions, count-based FIFO edge cases, address encoding, arbitration, CRC, physical pin timing and host commit behavior rather than attempting full exhaustive coverage of every state combination.

The API deliberately does not guarantee which clock a host access lands on. Consequently, exact host/engine and host/DMA same-clock conflicts, host write to DMAn during a transfer, FLUSH coincident with transfer, an empty FIFO read during the arrival of a new word, and exact host read sampling time were not asserted. A portable scheduled host-commit primitive (or a trace containing host-commit clock numbers) would allow reliable directed tests. Current raw SPI could potentially align an engine to an SPI clock-derived event, but SPI input pins 12–14 are explicitly forbidden as inputs by API.md, and no generic commit-time callback is exposed. Randomizing host-access phase would not guarantee the intended collision and was not used.

Pin arbitration between engines is indirectly exercised through side-set versus a later engine write; no separate same-tick conflicting pin-value test is included. Other follow-ups include OUT_COUNT=0 (16), engine1's standalone DMA TX/RX modes, simultaneous TX and RX requests, DMA COUNT=254 exhaustion, aborting RAM reads, full 128-word RAM pattern testing, restart clearing a pending WAKE or edge arm, TIME rollover at 65536 ticks, nonzero CLKDIV single stepping, full CRC polynomial matrix, and a combined CRC+autopush stall test. Raw SPI model skips are intentional, not missing model behavior. The two actual SPI tests should be classified by RTL/FPGA outcomes, not inferred from model behavior.

For every failure, distinguish a chip/RTL defect from an ambiguous interpretation and a test defect. Confidence is about the interpretation of the spec, not the probability that the chip fails. Test 17 is explicitly low-confidence. Tests 11, 31 and 55 are medium-confidence due to alignment. Other tests are high-confidence under their stated assumptions; the notes above identify additional situations in which a result should be examined carefully before classification.
