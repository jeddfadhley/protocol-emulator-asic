# Sealed outside tests: selftest2

- Run: 2026-12-05T22:31:52
- Chip revision: `v3-frozen-115-gca1e6fc` at `pemu-v5-astra` (v5: VERSION 0x0005; FEATURES as read by the tests)
- Received from: `sealed/selftest2`
- Assembler behind bench.assemble() identical to the kit's tools/pemu_asm.py (kit2/build/kit2/): yes
- Manifest: `sealed/build/received/selftest2/MANIFEST.sha256` (sha256 of the manifest: `ccf870aa0f4373a909fcb1003d1d3b69cc934e204cf93b8e48163b71088778eb`)
- Tests run unmodified: 14
- Backends: model: 10 pass, 4 skip, rtl: 10 pass, 4 skip

Status: pass, FAIL (an assertion in the test failed), ERROR (the test raised something else, or ran out of clocks/time), SKIP (the test needs a feature the backend does not have, e.g. raw SPI on the model).

| Test | Conf. | Spec cited | model | rtl | Message |
|---|---|---|---|---|---|
| `test_aligned_access_needs_lead.py` | high | API.md 4a "t must be at least bench.now + 400 when you call; otherwise the call raises ValueError". | pass | pass |  |
| `test_example_aligned_enable_time.py` | high | isa-v4.md 2.1 "The divider is held at 0 while the engine is disabled, so if `EN` is set by a write at clock edge w, ticks fall at edges w + 1 + N, w + 1 + N + ( ... | pass | pass |  |
| `test_example_far_jump.py` | high | v5.md 3: "a far jump is `page n` followed by `jmp`: one tick more than a jump within the page"; "JMP's 6-bit target ... select a word in the page of the jumping ... | pass | pass |  |
| `test_example_imem_write_costs_a_clock.py` | high | v5.md 2.1: "If an `IMEM` write at edge t reaches the memory of an engine that is enabled ..., that engine does not tick at edge t + 1 ... and its clock divider  ... | pass | pass |  |
| `test_example_uart_tx_bit_time.py` | high | programming.md "Worked example: UART transmitter": "One bit is 8 ticks"; isa-v4.md 2.1 "With CLKDIV = N, a tick happens every N+1 clocks" and "every instruction ... | pass | pass |  |
| `test_fifo_read_empty_then_push_keeps_word.py` | high | isa.md 4 "A read of a FIFO port pops the RX FIFO only when the 16th bit of the word has been clocked, and only if the FIFO held data when the word started. ...  ... | pass | pass |  |
| `test_flag_set_beats_engine_clear_same_clock.py` | high | isa.md 3 Event flags "Both engines evaluate their instructions with the flags as they were before the clock ... The changes then apply: engine 0 first, then eng ... | pass | pass |  |
| `test_pin_set_beats_engine_same_clock.py` | medium | isa.md 3 Pin writes "a host write to `PIN_OUT`/`PIN_OE` wins over both"; register map: PIN_SET "`PIN_OUT \|= value`", PIN_CLR "`PIN_OUT &= ~value`". API.md 4a:  ... | pass | pass |  |
| `test_v5_crc32_check_value.py` | high | v5.md 6.1: "For a byte sequence D, after feeding D the value `bitrev32(~{V, H})` equals the standard CRC-32 of D (as computed by `zlib.crc32`)"; Ethernet exampl ... | SKIP | SKIP | **model**: Unsupported: chip lacks crc32 (FEATURES = 0x0010) / **rtl**: Unsupported: chip lacks crc32 (FEATURES = 0x0010) |
| `test_v5_engine2_sets_pin.py` | high | v5.md 8: "With `BANK.ENG` = 1 ...: 0x40-0x4F is engine 2's block", "`IMEM_SEL[2]` selects engine 2's instruction memory", "CTRL2 ... [0] EN2 ... [4] RESTART2",  ... | SKIP | SKIP | **model**: Unsupported: chip lacks engine2 (FEATURES = 0x0010) / **rtl**: Unsupported: chip lacks engine2 (FEATURES = 0x0010) |
| `test_v5_line_nrz_rx_bit.py` | high | v5.md 9: "With `LINECFG.EN` = 1 it replaces that engine's view of input pins 12-14", "12 \| RX_BIT: the last decoded, destuffed data bit", "NRZ: the bit is L",  ... | SKIP | SKIP | **model**: Unsupported: chip lacks line (FEATURES = 0x0010) / **rtl**: Unsupported: chip lacks line (FEATURES = 0x0010) |
| `test_v5_mac_mul_stalls_busy_time.py` | high | v5.md 7.3: "9 \| MULA \| `A` <- value ... \| 0", "10 \| MUL \| `ACC` <- `A` x value \| 2"; 7.2 "With `CLKDIV` = 0, an `mget` right after an `mput` stalls exactl ... | SKIP | SKIP | **model**: Unsupported: chip lacks mac (FEATURES = 0x0010) / **rtl**: Unsupported: chip lacks mac (FEATURES = 0x0010) |
| `test_v5_version_features.py` | high | v5.md 1: "VERSION \| read only \| `0x0005`"; FEATURES "[5:3] ENGINES the number of engines (2 or 3)", "[7:6] RAM ... 0 = 1,024 words", "[15:8] - 0". | pass | pass |  |
| `test_v5_wide_dma_wraps_at_1024.py` | high | v5.md 2.2 "`RAM_ADDR` wraps from 0x3FF to 0x000"; v5.md 4 "wide (after a write to `DMAn_ADDR`): `ADDR` wraps from 0x3FF to 0x000"; "`DMAn` (legacy) reads `{DIR, ... | pass | pass |  |

Triage of every FAIL/ERROR: `sealed/results/selftest2-triage.md`.
