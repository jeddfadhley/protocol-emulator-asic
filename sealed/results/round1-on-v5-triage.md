# Triage: round1-on-v5

These are the round's tests, unchanged, run on v5 (the v4 results stay in round1.md). The harness gained v5's SPI pre-read clock in its model backend (sealed/harness/shim.py) and v5's RTL files (sealed/run.py); no test was edited. Every failure is the same on the model and the RTL, and each is a documented v5 difference from v4.

One entry per failing or erroring test. Never edit a test; if a test is wrong, say so here and why. Classes:

- **chip bug**: the test reads the spec correctly and the chip disagrees. Fix in the next chip version (or document as an erratum); keep the test.
- **spec ambiguity**: the spec text admits the test's reading and the chip's behaviour. Clarify the spec (the chip's behaviour becomes the rule only if it is the sensible one); count it against the spec, not the test.
- **test misreads spec**: the spec is unambiguous and the test expects something else. Quote the sentence that settles it.
- **bench/harness**: the failure comes from our runner or shim, not the chip (fix the harness, rerun the whole round, keep both result files).

### `tests/test_46_ram_stream_wrap.py`

- Claim (docstring): RAM_DATA streams across the 127-to-0 address boundary.
- Spec cited: isa.md 3a "a write stores the word at `RAM_ADDR` and increments it; a read returns the word at `RAM_ADDR` and increments it when the word commits (an aborted read does not advance). Addresses wrap at 128."
- Test's confidence: high
- model: fail AssertionError: (130, [45351, 49152, 53249], 130)  [line 18: assert (a,words,b)==(2,[0xB127,0xC000,0xD001],2),(a,words,b)]
- rtl: fail AssertionError: (130, [45351, 49152, 53249], 130)  [line 18: assert (a,words,b)==(2,[0xB127,0xC000,0xD001],2),(a,words,b)]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md v5 register map, 0x68 RAM_ADDR: "[6:0] packet RAM address for the host port (**v5**: [9:0])": the host's RAM pointer now runs over the 1,024-word RAM and does not wrap at 128, while the legacy DMA registers (0x6A/0x6B) stay in v4's 128-word window (isa.md 0x6A row, section 18 "The legacy DMA window"). The test streams across word 127 with RAM_ADDR and expects the v4 wrap.
- Model and RTL agree? yes (identical failure message)
- Action: none on the chip. Spec: the v5 intro's "every earlier binary and host routine behaves as before" is too strong for a host routine that relies on RAM_ADDR wrapping at 128; reported to be qualified.

### `tests/test_47_dma_tx_stream_no_stall.py`

- Claim (docstring): TX DMA sustains one word every 16 clocks, without stalls, across RAM wrap.
- Spec cited: isa.md 3a "A TX DMA keeps up to 4 words queued, so an engine can stream one word per 16 clocks or slower without ever stalling."; "Each transfer moves one word, increments `ADDR` (mod 128) and decrements `COUNT`."
- Test's confidence: high
- model: fail AssertionError: [(76, 1), (92, 0)]  [line 40: assert len(e)==6 and [v for _,v in e]==[1,0,1,0,1,0] and [b[0]-a[0] for a,b in zip(e,e[1:])]==[16]*5,e]
- rtl: fail AssertionError: [(3107, 1), (3123, 0)]  [line 40: assert len(e)==6 and [v for _,v in e]==[1,0,1,0,1,0] and [b[0]-a[0] for a,b in zip(e,e[1:])]==[16]*5,e]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md v5 register map, 0x68 RAM_ADDR: "[6:0] packet RAM address for the host port (**v5**: [9:0])": the host's RAM pointer now runs over the 1,024-word RAM and does not wrap at 128, while the legacy DMA registers (0x6A/0x6B) stay in v4's 128-word window (isa.md 0x6A row, section 18 "The legacy DMA window"). The test streams across word 127 with RAM_ADDR and expects the v4 wrap.
- Model and RTL agree? yes (identical failure message)
- Action: none on the chip. Spec: the v5 intro's "every earlier binary and host routine behaves as before" is too strong for a host routine that relies on RAM_ADDR wrapping at 128; reported to be qualified.

### `tests/test_48_dma_rx_ring_wrap.py`

- Claim (docstring): RX DMA ring count 255 does not decrement and its address wraps.
- Spec cited: isa.md 3a "A `COUNT` of 255 never decrements: the channel runs forever as a ring buffer, and the host follows `ADDR`"; "increments `ADDR` (mod 128)"
- Test's confidence: high
- model: fail AssertionError: (12, '0xff82', [7, 12, 0, 0])  [line 47: assert (s&0x700,d,got)==(0,0xFF82,[7,12,19,28]),(s,hex(d),got)]
- rtl: fail AssertionError: (12, '0xff82', [7, 12, 0, 0])  [line 47: assert (s&0x700,d,got)==(0,0xFF82,[7,12,19,28]),(s,hex(d),got)]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md v5 register map, 0x68 RAM_ADDR: "[6:0] packet RAM address for the host port (**v5**: [9:0])": the host's RAM pointer now runs over the 1,024-word RAM and does not wrap at 128, while the legacy DMA registers (0x6A/0x6B) stay in v4's 128-word window (isa.md 0x6A row, section 18 "The legacy DMA window"). The test streams across word 127 with RAM_ADDR and expects the v4 wrap.
- Model and RTL agree? yes (identical failure message)
- Action: none on the chip. Spec: the v5 intro's "every earlier binary and host routine behaves as before" is too strong for a host routine that relies on RAM_ADDR wrapping at 128; reported to be qualified.

### `tests/test_59_reset_high_strap_reset_map.py`

- Claim (docstring): High reset strap initializes dedicated output values high and OE disabled.
- Spec cited: isa.md 1 Pins; 4 register map "`PIN_OE` resets to 0, so pins 0-7 float until configured. `PIN_OUT` resets to 0, except that pins 8-14 (`uo_out[6:0]`, which are always driven) take the level of `ui_in[7]` while reset is held"; "Reset 3 (both)."
- Test's confidence: high
- model: fail AssertionError: [32512, 0, 3, 20549, 5]  [line 13: assert got==[0x7F00,0,3,0x5045,4],got]
- rtl: fail AssertionError: [32512, 0, 3, 20549, 5]  [line 13: assert got==[0x7F00,0,3,0x5045,4],got]
- Classification: **intended v5 change (v4 tests on v5)**
- Justification (quote the spec): isa.md register map, 0x6E VERSION: "read only: `0x0005` (v4: `0x0004`)"; README.md "Rounds": a round-1 test that checks VERSION == 4 is expected to fail on v5. Every other reset value in the test matched.
- Model and RTL agree? yes
- Action: none

