# Declaration: uart-debugprobe-paced (written before the run, 11 Dec 2026)

A separate test, not a retry of `2026-12-11-uart-debugprobe` (verdict FAIL, kept as is; analysis in ANALYSIS.md beside it).

- **Sender:** Raspberry Pi debugprobe v2.3.1, unmodified (`debugprobe_on_pico.uf2`, SHA-256 6649ebba…92d4), on the same XIAO RP2040, UART TX GP4 = D9 → JC1 (Chronium pin 9), GND.
- **Receiver:** Chronium `uart_rx` on the lock bitstream (SHA-256 350824c4…), unchanged tool `python3 -m pemu.uart_debugprobe`.
- **Rates, in this order, one rate per run:** 57,870 Bd, 115,741 Bd, 231,481 Bd; 1 MiB each, seeds 201, 202, 203.
- **Between rates:** the XIAO is unplugged and plugged back in (probe power-cycled); the port-close time and per-run wall clock are recorded.
- **GO per rate:** every byte equal, no framing flag, no RX overflow, no short block, no stray byte (the tool's existing rule).
- **Sender fault:** not decidable at home — no instrument watches JC1 (the XIAO is the sender, so sigrok-pico can't). A short block is therefore reported as NO-GO, "cause not separated (no wire watcher)". The deciding run with a scope on JC1 is planned for the lab.
- Every result is published, whatever it is; no rate is rerun.
