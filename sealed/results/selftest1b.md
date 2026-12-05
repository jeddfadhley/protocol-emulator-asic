# Sealed outside tests: selftest1b

- Run: 2026-12-05T18:06:42
- Chip revision: `v3-frozen-96-g4efb589-dirty` (VERSION register 0x0004 = v4)
- Received from: `sealed/selftest1b`
- Assembler behind bench.assemble() identical to the kit's tools/pemu_asm.py (kit1b/): yes
- Manifest: `sealed/build/received/selftest1b/MANIFEST.sha256` (sha256 of the manifest: `7edc9367f33c74a369efc80bfed3946c31f40c950e985297b2d301414a36e241`)
- Tests run unmodified: 6
- Backends: model: 6 pass, rtl: 6 pass

Status: pass, FAIL (an assertion in the test failed), ERROR (the test raised something else, or ran out of clocks/time), SKIP (the test needs a feature the backend does not have, e.g. raw SPI on the model).

| Test | Conf. | Spec cited | model | rtl | Message |
|---|---|---|---|---|---|
| `test_aligned_access_needs_lead.py` | high | API.md 4a "t must be at least bench.now + 400 when you call; otherwise the call raises ValueError". | pass | pass |  |
| `test_example_aligned_enable_time.py` | high | isa.md 2.1 "The divider is held at 0 while the engine is disabled, so if `EN` is set by a write at clock edge w, ticks fall at edges w + 1 + N, w + 1 + N + (N+1 ... | pass | pass |  |
| `test_example_uart_tx_bit_time.py` | high | programming.md "Worked example: UART transmitter": "One bit is 8 ticks"; isa.md 2.1 "With CLKDIV = N, a tick happens every N+1 clocks" and "every instruction ta ... | pass | pass |  |
| `test_fifo_read_empty_then_push_keeps_word.py` | high | isa.md 4 "A read of a FIFO port pops the RX FIFO only when the 16th bit of the word has been clocked, and only if the FIFO held data when the word started. ...  ... | pass | pass |  |
| `test_flag_set_beats_engine_clear_same_clock.py` | high | isa.md 3 Event flags "Both engines evaluate their instructions with the flags as they were before the clock ... The changes then apply: engine 0 first, then eng ... | pass | pass |  |
| `test_pin_set_beats_engine_same_clock.py` | medium | isa.md 3 Pin writes "a host write to `PIN_OUT`/`PIN_OE` wins over both"; register map: PIN_SET "`PIN_OUT \|= value`", PIN_CLR "`PIN_OUT &= ~value`". API.md 4a:  ... | pass | pass |  |

Triage of every FAIL/ERROR: `sealed/results/selftest1b-triage.md`.
