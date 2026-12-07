# PEMU round 1b verification notes

The submission contains 120 independently authored tests. All expectations come from the supplied round 1b kit. I used the supplied assembler, guide, examples and interface definition. I did not consult the project implementation, repository, previous submissions or backend results. The project’s references to them appear in the kit.

| Area | Tests | Count |
|---|---|---:|
| Host collisions | 001–026 | 26 |
| Conditions and their instruction forms | 027–046 | 20 |
| Differential values and directions | 047–056 | 10 |
| Late writes and physical pad timing | 057–069 | 13 |
| DMA lengths, end conditions and consumers | 070–082 | 13 |
| Live configuration | 083–094 | 12 |
| Wait timeouts | 095–104 | 10 |
| Combined v4 instructions and pulses | 105–120 | 16 |

## Readings that affect a verdict

**Masked host pin writes.** ISA §3 says “Across engines, engine 1 wins over engine 0, and a host write to `PIN_OUT`/`PIN_OE` wins over both.” The register-map operations are `PIN_OUT |= value` and `PIN_OUT &= ~value`. ISA §1 describes a write to a particular pin by “`PIN_SET`/`PIN_CLR` with that pin's bit set.” One reading composes each named host bit with the engines’ results. Another computes a whole new output word from the pre-edge latch and lets that word win. These readings differ on an unselected pin that an engine changes at the same edge. Tests **002, 003, 056 and 066** use per-pin composition and carry low confidence. Tests 058–059 exercise the explicit per-bit late-flag rule on a later edge.

**A configuration change while a WAIT is already stalled.** ISA §2.1 says “A stalled instruction runs again on the next tick.” ISA §2.2 says “On a stall tick where the counter equals `TIMEOUT`, the engine jumps to `TRAP` (relative address) with no delay, and sets the sticky `TIMED_OUT` status bit.” Reading those names as current register values makes a write on an earlier stall effective on the eventual deadline. A design could instead retain a timeout or vector selected on entry to the WAIT. Tests **093–094** use the live-register reading and carry low confidence. They change one field at a time, several ticks before expiry, and observe the handler on a physical pin. Tests 095–104 establish timeout behaviour with the configuration in place beforehand.

## Ordering left open by the supplied text

| Subject and source text | Readings and treatment |
|---|---|
| Same-edge operand forwarding. API §4a says “the register holds the new value from clock `t` on”. ISA §3 explicitly uses old values for simultaneous flag reads. | A same-edge instruction reading X, Y or CRC could sample the pre-edge register or a forwarded host value. Tests 087–089 admit either complete word in the first destination and require the new word in the destination sampled one tick later. Simultaneous host and instruction writes to the same scratch register have no stated winner. |
| Running divider phase. ISA §2.1 says “With `CLKDIV = N`, a tick happens every N+1 clocks.” It specifies the first tick after enable and restart. | A live divider change could retain the partial count or begin another interval. Test 092 changes from zero to six and measures the later steady seven-clock spacing. It assigns no expected transition edge. |
| Live decode and fetch. ISA §2.1 says “If the delay counter is non-zero it decrements, and nothing else happens.” It also specifies the fetch at “`(ORIGIN + PC) mod 64`”. | A fetch concurrent with a configuration write could see old or new fields. Tests 083–086 and 090 put the write on an interior delay tick. They check the stored delay and the next instruction. Test 091 clears AUTOPULL during repeated stalls and checks eventual completion, allowing either decision on the write edge. |
| OUT direction width. ISA §3 lists “`0 PINS` (n bits at `OUT_BASE`), `1 X`, `2 Y`, `3 NULL`, `4 PINDIRS`”. | PINS explicitly names the instruction’s bit count. PINDIRS could inherit that width or use the configured window by analogy with MOV. Test 052 makes both widths four. Test 048 uses unequal widths for OUT PINS, whose width is explicit. |
| Same-address RAM collision. ISA §3a excludes “loading a read of `RAM_DATA`” for TX and “writing `RAM_DATA`” for RX. | TX DMA and a host RAM write can coincide. The text does not specify old or new data when both address the same word. Test 009 uses distinct addresses. Tests 019–021 use two DMA channels accessing one word on successive granted edges. The order then determines the word without any same-edge RAM read/write assumption. |
| Host/engine FIFO boundary bypass. ISA §4 describes a host FIFO write as “dropped and `TX_OVERFLOW` set when full”. ISA §3a explicitly refers to the FIFO level “at the start of the clock” for DMA. | A full TX queue plus a simultaneous engine PULL could reject the host append on old occupancy or use the slot being freed. Likewise, a PULL on an empty queue could stall or accept a simultaneous host word. Test 026 starts with one queued word, where both old and new occupancy permit the operations. Tests 016–018 check the separately specified empty host *read* rule. |
| FIFO read eligibility across DMA consumption. ISA §4 says a read pops “only if the FIFO held data when the word started”. | The host might remember an eligibility bit or reserve the particular head. If DMA removes that head and a replacement arrives before commit, the distinction can matter. Tests 022–024 keep replacement data out of E0 during that interval. They check load data, arbitration and final occupancy. |
| STEP, FLUSH and pending guards. ISA §4 says “**Flush** empties both FIFOs of an engine.” ISA §2.5 says a guarded WAIT can complete “on any evaluation where the armed condition holds”. | Test 117 uses a FIFO-dependent predicate that is true when armed and false after FLUSH. It establishes evaluation against current FIFO contents. That particular trace cannot distinguish retaining a now-false guard from discarding it. Test 118 independently exercises retention of a guard across WAIT stalls. |

## Aligned access and observation limits

API §4a specifies three edges for a complete read. A read loaded at edge `r` returns the pre-edge word. Commit is at `r+124`. The second load at `r+128` returns no host-visible word, yet it still arbitrates for the relevant resource. Tests 019–024 distinguish all three edges by arranging for both channels to become eligible together. One channel overwrites the exact RAM word the other reads or writes. The final data identifies the winner. In particular, test 021 is sensitive to omitting the extra RAM load and test 023 is sensitive to letting RX DMA proceed at FIFO commit.

The section also says “Accesses never overlap” and “`t` must be at least `bench.now + 400` when you call”. Consecutive host reads cannot snapshot several registers around one collision. The collision trials use a single aligned access and schedule the engine independently with a GPIO11 callback. A drive change after edge `t−4` is captured at `t−3`, reaches the synchroniser output at `t−2`, and completes the gate WAIT at `t−1`. The target instruction then executes at `t`. Where several registers are read afterwards, the program parks or the DMA count has drained. Pin recorders retain evidence from the collision itself. Aligned accesses need a backend that supports them. The kit allows a backend to report SKIP when alignment is unavailable.

The input and output pads for pins 8–14 are separate in normal mode. Some tests use outputs 9–10 for markers while independently driving their inputs to release WAITs. Pin 15 has no output pad. Tests 047 and 053–054 observe its output latch and the wrapped physical pair pin 0 where applicable. Input pins 12–14 are excluded. The internal late flag can be read, and the two pad samples expose falling-edge behaviour. The interface lacks a simultaneous, non-consuming read of every internal register or FIFO head.

JMP has eight native predicates. SKIP and WAKE have a separate five-bit selector space. Tests 027–038 cover all 16 selectors with true and false inputs, positive and negated spellings, both instruction forms and flag-preservation checks. Tests 039–046 cover both target-page encodings for each native JMP predicate. For example, decrement-and-test has no SKIP/WAKE selector, and FLAG 7 has no native JMP condition. The suite exercises each condition through the forms that encode it.

The authorised kit contains no DUT timing trace, Python chip model or RTL. Every Python module compiled, and every embedded program assembled with the enclosed assembler. I also ran the unmodified tests on an independently written, private timing stand-in with ordinary host calls taking 3 clocks and 200 clocks. The largest trial used 2,428 and 14,248 clocks respectively. FPGA call durations vary, so these are harness measurements. As a sensitivity check, I deliberately changed eight rules in that stand-in. Tests 021, 023, 025, 054, 068, 079, 096 and 120 each rejected the corresponding change. Actual backend verdicts remain open.

