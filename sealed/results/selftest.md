# Sealed outside tests: selftest

- Run: 2026-12-05T16:53:44
- Chip revision: `v3-frozen-84-g0fa4ebc-dirty` (VERSION register 0x0004 = v4)
- Received from: `selftest`
- Assembler behind bench.assemble() identical to the kit's tools/pemu_asm.py: yes
- Manifest: `sealed/received/selftest/MANIFEST.sha256` (sha256 of the manifest: `a26b8d4f6bfb0963fb7e34cfdb88d8d05e25e87d1e4d7027268479a36b5562cf`)
- Tests run unmodified: 6
- Backends: model: 1 fail, 4 pass, 1 skip, rtl: 1 fail, 5 pass

Status: pass, FAIL (an assertion in the test failed), ERROR (the test raised something else, or ran out of clocks/time), SKIP (the test needs a feature the backend does not have, e.g. raw SPI on the model).

| Test | Conf. | Spec cited | model | rtl | Message |
|---|---|---|---|---|---|
| `test_example_uart_tx_bit_time.py` | high | programming.md "Worked example: UART transmitter": "One bit is 8 ticks"; isa.md 2.1 "With CLKDIV = N, a tick happens every N+1 clocks" and "every instruction ta ... | pass | pass |  |
| `test_input_seen_after_synchronizer.py` | medium | isa.md 1 "Inputs pass through a 2-flop synchronizer, so engines see a pin change two clocks after it happens."; API.md timeline (the drive returned at clock T i ... | FAIL | FAIL | **model**: AssertionError: pin 8 rose 4 clocks after the input changed  [line 43: assert seen[0] - T == 3, f"pin 8 rose {seen[0] - T} clocks after the input changed"] / **rtl**: AssertionError: pin 8 rose 4 clocks after the input changed  [line 43: assert seen[0] - T == 3, f"pin 8 rose {seen[0] - T} clocks after the input changed"] |
| `test_late_write_is_half_a_clock.py` | high | isa.md 1 "Half-clock timing. `mov pins, src late` ... writes the pins like `mov pins, src`, but the pads change half a clock later, on the falling clock edge."  ... | pass | pass |  |
| `test_spi_cut_short_fifo_read_keeps_word.py` | high | isa.md 4 "A read of a FIFO port pops the RX FIFO only when the 16th bit of the word has been clocked, and only if the FIFO held data when the word started. A re ... | SKIP | pass | **model**: Unsupported: raw SPI transactions are not available on this backend |
| `test_trap_fires_on_evaluation_timeout_plus_1.py` | high | isa.md 2.2 "On a stall tick where the counter equals TIMEOUT, the engine jumps to TRAP (relative address) with no delay, and sets the sticky TIMED_OUT status bi ... | pass | pass |  |
| `test_tx_fifo_overflow_status.py` | high | isa.md register map, engine offset 0xF: "write: push to the TX FIFO (dropped and TX_OVERFLOW set when full)"; STATUS "[7:5] TX level ... [14] TX_OVERFLOW. Write ... | pass | pass |  |

Triage of every FAIL/ERROR: `sealed/results/selftest-triage.md`.
