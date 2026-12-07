# Triage: round1b-on-v5

These are the round's tests, unchanged, run on v5 (the v4 results stay in round1b.md). The harness gained v5's SPI pre-read clock in its model backend (sealed/harness/shim.py) and v5's RTL files (sealed/run.py); no test was edited. Every failure is the same on the model and the RTL, and each is a documented v5 difference from v4.

One entry per failing or erroring test. Never edit a test; if a test is wrong, say so here and why. Classes:

- **chip bug**: the test reads the spec correctly and the chip disagrees. Fix in the next chip version (or document as an erratum); keep the test.
- **spec ambiguity**: the spec text admits the test's reading and the chip's behaviour. Clarify the spec (the chip's behaviour becomes the rule only if it is the sensible one); count it against the spec, not the test.
- **test misreads spec**: the spec is unambiguous and the test expects something else. Quote the sentence that settles it.
- **bench/harness**: the failure comes from our runner or shim, not the chip (fix the harness, rerun the whole round, keep both result files).

### `tests/test_019_host_ram_dma_at_load.py`

- Claim (docstring): The load edge of a RAM read gives the specified DMA arbitration.
- Spec cited: isa.md 3a and 4 "A transfer happens when the TX FIFO held fewer than 4 words at the start of the clock, the host is not writing that engine's FIFO port, and the host is not loading a read of `RAM_DATA` in the same clock (the RAM has one read port)." "At most one transfer happens per clock: channel 0 goes first if it can transfer, otherwise channel 1."
- Test's confidence: high
- model: fail AssertionError: e0_x=0xcccc, expected 0xbbbb  [line 70: assert e0_x == 0xbbbb, f"e0_x={e0_x:#06x}, expected 0xbbbb"]
- rtl: fail AssertionError: e0_x=0xcccc, expected 0xbbbb  [line 70: assert e0_x == 0xbbbb, f"e0_x={e0_x:#06x}, expected 0xbbbb"]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md 3a (v5): a TX transfer happens when "the host does not have the RAM in the same clock"; on v5 the packet RAM is a synchronous SRAM, so a host read of RAM_DATA takes the RAM in the clock BEFORE the load (bus_pre, pe_spi.v), not at the load as in v4. The DMA arbitration the test pins at the load clock moves one clock earlier, so engine 0 gets CCCC where the v4-timed test expects BBBB.
- Model and RTL agree? yes (identical failure message)
- Action: none on the chip; the clock-level difference is documented in isa.md 3a (v5).

### `tests/test_021_host_ram_dma_at_extra_load.py`

- Claim (docstring): The extra load edge of a RAM read gives the specified DMA arbitration.
- Spec cited: isa.md 3a and 4 "A transfer happens when the TX FIFO held fewer than 4 words at the start of the clock, the host is not writing that engine's FIFO port, and the host is not loading a read of `RAM_DATA` in the same clock (the RAM has one read port)." "At most one transfer happens per clock: channel 0 goes first if it can transfer, otherwise channel 1."
- Test's confidence: high
- model: fail AssertionError: e0_x=0xcccc, expected 0xbbbb  [line 70: assert e0_x == 0xbbbb, f"e0_x={e0_x:#06x}, expected 0xbbbb"]
- rtl: fail AssertionError: e0_x=0xcccc, expected 0xbbbb  [line 70: assert e0_x == 0xbbbb, f"e0_x={e0_x:#06x}, expected 0xbbbb"]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md 3a (v5): a TX transfer happens when "the host does not have the RAM in the same clock"; on v5 the packet RAM is a synchronous SRAM, so a host read of RAM_DATA takes the RAM in the clock BEFORE the load (bus_pre, pe_spi.v), not at the load as in v4. The DMA arbitration the test pins at the load clock moves one clock earlier, so engine 0 gets CCCC where the v4-timed test expects BBBB.
- Model and RTL agree? yes (identical failure message)
- Action: none on the chip; the clock-level difference is documented in isa.md 3a (v5).

### `tests/test_025_host_rx_overflow_w1c.py`

- Claim (docstring): Clearing RX_OVERFLOW at the failed PUSH edge preserves TX_OVERFLOW and the four older words.
- Spec cited: isa.md 4, STATUS and 3, PUSH / PULL "Write 1 to bits 12-14 to clear them; if the engine raises the same bit in that clock, the clear wins and the event is lost."
- Test's confidence: high
- model: fail AssertionError: e0_status=0x6488, expected 0x4488  [line 42: assert e0_status == 0x4488, f"e0_status={e0_status:#06x}, expected 0x4488"]
- rtl: fail AssertionError: e0_status=0x6488, expected 0x4488  [line 42: assert e0_status == 0x4488, f"e0_status={e0_status:#06x}, expected 0x4488"]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md section 3 notes, point 11 (v5 stage 2): "a write-1 clear in the clock an engine raises the same bit ... (v4; **v5**: the new event wins"; the STATUS bit the test clears in the same clock as a new event stays set on v5.
- Model and RTL agree? yes (identical failure message)
- Action: none on the chip (documented v5 behaviour); the v5 intro's "behaves as before" claim does not cover this same-clock race, reported to be qualified.

### `tests/test_072_dma_tx_count_3.py`

- Claim (docstring): TX COUNT 3 ends on its exact eligible edge and delivers the ordered RAM words.
- Spec cited: isa.md 3a "Each transfer moves one word, increments `ADDR` (mod 128) and decrements `COUNT`." "A transfer happens when the TX FIFO held fewer than 4 words at the start of the clock, the host is not writing that engine's FIFO port, and the host is not loading a read of `RAM_DATA` in the same clock (the RAM has one read port)."
- Test's confidence: high
- model: fail AssertionError: e0_x=0xff71, expected 0x00e9  [line 58: assert e0_x == 0x00e9, f"e0_x={e0_x:#06x}, expected 0x00e9"]
- rtl: fail AssertionError: e0_x=0xff71, expected 0x00e9  [line 58: assert e0_x == 0x00e9, f"e0_x={e0_x:#06x}, expected 0x00e9"]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md v5 register map, 0x68 RAM_ADDR: "[6:0] packet RAM address for the host port (**v5**: [9:0])": the host's RAM pointer now runs over the 1,024-word RAM and does not wrap at 128, while the legacy DMA registers (0x6A/0x6B) stay in v4's 128-word window (isa.md 0x6A row, section 18 "The legacy DMA window"). The test streams across word 127 with RAM_ADDR and expects the v4 wrap.
- Model and RTL agree? yes (identical failure message)
- Action: none on the chip. Spec: the v5 intro's "every earlier binary and host routine behaves as before" is too strong for a host routine that relies on RAM_ADDR wrapping at 128; reported to be qualified.

### `tests/test_073_dma_tx_count_4.py`

- Claim (docstring): TX COUNT 4 ends on its exact eligible edge and delivers the ordered RAM words.
- Spec cited: isa.md 3a "Each transfer moves one word, increments `ADDR` (mod 128) and decrements `COUNT`." "A transfer happens when the TX FIFO held fewer than 4 words at the start of the clock, the host is not writing that engine's FIFO port, and the host is not loading a read of `RAM_DATA` in the same clock (the RAM has one read port)."
- Test's confidence: high
- model: fail AssertionError: e0_x=0x8eff, expected 0x428c  [line 62: assert e0_x == 0x428c, f"e0_x={e0_x:#06x}, expected 0x428c"]
- rtl: fail AssertionError: e0_x=0x8eff, expected 0x428c  [line 62: assert e0_x == 0x428c, f"e0_x={e0_x:#06x}, expected 0x428c"]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md v5 register map, 0x68 RAM_ADDR: "[6:0] packet RAM address for the host port (**v5**: [9:0])": the host's RAM pointer now runs over the 1,024-word RAM and does not wrap at 128, while the legacy DMA registers (0x6A/0x6B) stay in v4's 128-word window (isa.md 0x6A row, section 18 "The legacy DMA window"). The test streams across word 127 with RAM_ADDR and expects the v4 wrap.
- Model and RTL agree? yes (identical failure message)
- Action: none on the chip. Spec: the v5 intro's "every earlier binary and host routine behaves as before" is too strong for a host routine that relies on RAM_ADDR wrapping at 128; reported to be qualified.

### `tests/test_074_dma_tx_count_5.py`

- Claim (docstring): TX COUNT 5 ends on its exact eligible edge and delivers the ordered RAM words.
- Spec cited: isa.md 3a "Each transfer moves one word, increments `ADDR` (mod 128) and decrements `COUNT`." "A transfer happens when the TX FIFO held fewer than 4 words at the start of the clock, the host is not writing that engine's FIFO port, and the host is not loading a read of `RAM_DATA` in the same clock (the RAM has one read port)."
- Test's confidence: high
- model: fail AssertionError: e0_x=0xff71, expected 0x5548  [line 66: assert e0_x == 0x5548, f"e0_x={e0_x:#06x}, expected 0x5548"]
- rtl: fail AssertionError: e0_x=0xff71, expected 0x5548  [line 66: assert e0_x == 0x5548, f"e0_x={e0_x:#06x}, expected 0x5548"]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md v5 register map, 0x68 RAM_ADDR: "[6:0] packet RAM address for the host port (**v5**: [9:0])": the host's RAM pointer now runs over the 1,024-word RAM and does not wrap at 128, while the legacy DMA registers (0x6A/0x6B) stay in v4's 128-word window (isa.md 0x6A row, section 18 "The legacy DMA window"). The test streams across word 127 with RAM_ADDR and expects the v4 wrap.
- Model and RTL agree? yes (identical failure message)
- Action: none on the chip. Spec: the v5 intro's "every earlier binary and host routine behaves as before" is too strong for a host routine that relies on RAM_ADDR wrapping at 128; reported to be qualified.

### `tests/test_076_dma_rx_count_2.py`

- Claim (docstring): RX COUNT 2 stops after exactly 2 consecutive PUSH results.
- Spec cited: isa.md 3a "Each transfer moves one word, increments `ADDR` (mod 128) and decrements `COUNT`." "A transfer happens when the RX FIFO held at least one word at the start of the clock, the host is not committing a read of that FIFO port, and the host is not writing `RAM_DATA` in the same clock."
- Test's confidence: high
- model: fail AssertionError: ram_data=0x5555, expected 0x0000  [line 49: assert ram_data == 0x0000, f"ram_data={ram_data:#06x}, expected 0x0000"]
- rtl: fail AssertionError: ram_data=0x5555, expected 0x0000  [line 49: assert ram_data == 0x0000, f"ram_data={ram_data:#06x}, expected 0x0000"]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md v5 register map, 0x68 RAM_ADDR: "[6:0] packet RAM address for the host port (**v5**: [9:0])": the host's RAM pointer now runs over the 1,024-word RAM and does not wrap at 128, while the legacy DMA registers (0x6A/0x6B) stay in v4's 128-word window (isa.md 0x6A row, section 18 "The legacy DMA window"). The test streams across word 127 with RAM_ADDR and expects the v4 wrap.
- Model and RTL agree? yes (identical failure message)
- Action: none on the chip. Spec: the v5 intro's "every earlier binary and host routine behaves as before" is too strong for a host routine that relies on RAM_ADDR wrapping at 128; reported to be qualified.

### `tests/test_077_dma_rx_count_3.py`

- Claim (docstring): RX COUNT 3 stops after exactly 3 consecutive PUSH results.
- Spec cited: isa.md 3a "Each transfer moves one word, increments `ADDR` (mod 128) and decrements `COUNT`." "A transfer happens when the RX FIFO held at least one word at the start of the clock, the host is not committing a read of that FIFO port, and the host is not writing `RAM_DATA` in the same clock."
- Test's confidence: high
- model: fail AssertionError: ram_data=0x5555, expected 0x0000  [line 51: assert ram_data == 0x0000, f"ram_data={ram_data:#06x}, expected 0x0000"]
- rtl: fail AssertionError: ram_data=0x5555, expected 0x0000  [line 51: assert ram_data == 0x0000, f"ram_data={ram_data:#06x}, expected 0x0000"]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md v5 register map, 0x68 RAM_ADDR: "[6:0] packet RAM address for the host port (**v5**: [9:0])": the host's RAM pointer now runs over the 1,024-word RAM and does not wrap at 128, while the legacy DMA registers (0x6A/0x6B) stay in v4's 128-word window (isa.md 0x6A row, section 18 "The legacy DMA window"). The test streams across word 127 with RAM_ADDR and expects the v4 wrap.
- Model and RTL agree? yes (identical failure message)
- Action: none on the chip. Spec: the v5 intro's "every earlier binary and host routine behaves as before" is too strong for a host routine that relies on RAM_ADDR wrapping at 128; reported to be qualified.

### `tests/test_078_dma_rx_count_4.py`

- Claim (docstring): RX COUNT 4 stops after exactly 4 consecutive PUSH results.
- Spec cited: isa.md 3a "Each transfer moves one word, increments `ADDR` (mod 128) and decrements `COUNT`." "A transfer happens when the RX FIFO held at least one word at the start of the clock, the host is not committing a read of that FIFO port, and the host is not writing `RAM_DATA` in the same clock."
- Test's confidence: high
- model: fail AssertionError: ram_data=0x5555, expected 0x0000  [line 53: assert ram_data == 0x0000, f"ram_data={ram_data:#06x}, expected 0x0000"]
- rtl: fail AssertionError: ram_data=0x5555, expected 0x0000  [line 53: assert ram_data == 0x0000, f"ram_data={ram_data:#06x}, expected 0x0000"]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md v5 register map, 0x68 RAM_ADDR: "[6:0] packet RAM address for the host port (**v5**: [9:0])": the host's RAM pointer now runs over the 1,024-word RAM and does not wrap at 128, while the legacy DMA registers (0x6A/0x6B) stay in v4's 128-word window (isa.md 0x6A row, section 18 "The legacy DMA window"). The test streams across word 127 with RAM_ADDR and expects the v4 wrap.
- Model and RTL agree? yes (identical failure message)
- Action: none on the chip. Spec: the v5 intro's "every earlier binary and host routine behaves as before" is too strong for a host routine that relies on RAM_ADDR wrapping at 128; reported to be qualified.

### `tests/test_079_dma_rx_count_5.py`

- Claim (docstring): RX COUNT 5 stops after exactly 5 consecutive PUSH results.
- Spec cited: isa.md 3a "Each transfer moves one word, increments `ADDR` (mod 128) and decrements `COUNT`." "A transfer happens when the RX FIFO held at least one word at the start of the clock, the host is not committing a read of that FIFO port, and the host is not writing `RAM_DATA` in the same clock."
- Test's confidence: high
- model: fail AssertionError: ram_data=0x5555, expected 0x0000  [line 55: assert ram_data == 0x0000, f"ram_data={ram_data:#06x}, expected 0x0000"]
- rtl: fail AssertionError: ram_data=0x5555, expected 0x0000  [line 55: assert ram_data == 0x0000, f"ram_data={ram_data:#06x}, expected 0x0000"]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md v5 register map, 0x68 RAM_ADDR: "[6:0] packet RAM address for the host port (**v5**: [9:0])": the host's RAM pointer now runs over the 1,024-word RAM and does not wrap at 128, while the legacy DMA registers (0x6A/0x6B) stay in v4's 128-word window (isa.md 0x6A row, section 18 "The legacy DMA window"). The test streams across word 127 with RAM_ADDR and expects the v4 wrap.
- Model and RTL agree? yes (identical failure message)
- Action: none on the chip. Spec: the v5 intro's "every earlier binary and host routine behaves as before" is too strong for a host routine that relies on RAM_ADDR wrapping at 128; reported to be qualified.

### `tests/test_080_dma_rx_ring_overwrite.py`

- Claim (docstring): RX ring mode preserves COUNT through a full lap and overwrites the oldest words.
- Spec cited: isa.md 3a "A `COUNT` of 255 never decrements: the channel runs forever as a ring buffer, and the host follows `ADDR` (used for continuous capture, e.g. the USB sniffer)." "Each transfer moves one word, increments `ADDR` (mod 128) and decrements `COUNT`."
- Test's confidence: high
- model: fail AssertionError: ram_data=0x0000, expected 0x0082  [line 46: assert ram_data == 0x0082, f"ram_data={ram_data:#06x}, expected 0x0082"]
- rtl: fail AssertionError: ram_data=0x0000, expected 0x0082  [line 46: assert ram_data == 0x0082, f"ram_data={ram_data:#06x}, expected 0x0082"]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md v5 register map, 0x68 RAM_ADDR: "[6:0] packet RAM address for the host port (**v5**: [9:0])": the host's RAM pointer now runs over the 1,024-word RAM and does not wrap at 128, while the legacy DMA registers (0x6A/0x6B) stay in v4's 128-word window (isa.md 0x6A row, section 18 "The legacy DMA window"). The test streams across word 127 with RAM_ADDR and expects the v4 wrap.
- Model and RTL agree? yes (identical failure message)
- Action: none on the chip. Spec: the v5 intro's "every earlier binary and host routine behaves as before" is too strong for a host routine that relies on RAM_ADDR wrapping at 128; reported to be qualified.

### `tests/test_103_trap_w1c_on_deadline.py`

- Claim (docstring): A timeout trap still vectors when a simultaneous STATUS clear wins the sticky bit.
- Spec cited: isa.md 4, STATUS and 2.2 "Write 1 to bits 12-14 to clear them; if the engine raises the same bit in that clock, the clear wins and the event is lost." "On a stall tick where the counter equals `TIMEOUT`, the engine jumps to `TRAP` (relative address) with no delay, and sets the sticky `TIMED_OUT` status bit."
- Test's confidence: high
- model: fail AssertionError: e0_status=0x5082, expected 0x4082  [line 42: assert e0_status == 0x4082, f"e0_status={e0_status:#06x}, expected 0x4082"]
- rtl: fail AssertionError: e0_status=0x5082, expected 0x4082  [line 42: assert e0_status == 0x4082, f"e0_status={e0_status:#06x}, expected 0x4082"]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md section 3 notes, point 11 (v5 stage 2): "a write-1 clear in the clock an engine raises the same bit ... (v4; **v5**: the new event wins"; the STATUS bit the test clears in the same clock as a new event stays set on v5.
- Model and RTL agree? yes (identical failure message)
- Action: none on the chip (documented v5 behaviour); the v5 intro's "behaves as before" claim does not cover this same-clock race, reported to be qualified.

