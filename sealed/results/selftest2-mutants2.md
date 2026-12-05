# Sealed tests (selftest2) against the v5 hand-written mutants (MUTANTS2)

- Run: 2026-12-05T22:28:04, chip `pemu-v5-astra` revision `v3-frozen-115-gca1e6fc`, stages ['S1', 'S1b']
- Tests: 14 of selftest2, unmodified (manifest `sealed/build/received/selftest2/MANIFEST.sha256` verified before and after)
- Mutants: MUTANTS2 in `sealed/mutants2.py`, declared before any round-2 outside test existed
- Control (unmutated chip): survived (14 tests run)

## Mutation score: 3 / 15 applicable mutants killed (20%)

| Stage | Valid | Killed | Score |
|---|---|---|---|
| S1 | 4 | 3 | 75% |
| S1b | 11 | 0 | 0% |

| # | Stage | File | Mutant | Verdict | Killed by | Message |
|---|---|---|---|---|---|---|
| 0 | S1 | pe_core.v | an IMEM write does not stop engine 0 for a clock | killed  | `test_example_imem_write_costs_a_clock.py` | AssertionError: TIME = 999, expected 998 (one tick lost to the IMEM write)  [line 28: assert t1 == 998, f"TIME = {t1}, expected 998 (one tic |
| 1 | S1 | pe_core.v | IMEM_SEL bit 1 ignored: every IMEM write also reaches engine 1 | survived  |  |  |
| 2 | S1 | pe_core.v | IMEM_PAGE ignored: the window always writes page 0 | killed  | `test_example_far_jump.py` | TimeoutError: condition not met within 5000 clocks \| TimeoutError: condition not met within 5000 clocks |
| 3 | S1 | pe_core.v | a RAM_ADDR write drops bit 9 | killed  | `test_v5_wide_dma_wraps_at_1024.py` | AssertionError:  [line 31: assert await bench.read(0x68) == 0x001] |
| 4 | S1b | pe_engine.v | OUT PC ignores an armed page | survived  |  |  |
| 5 | S1b | pe_engine.v | a page cancelled by skip still arms | survived  |  |  |
| 6 | S1b | pe_engine.v | restart keeps an armed page | survived  |  |  |
| 7 | S1b | pe_engine.v | PC does not step into the next page (63 wraps to 0 of the same page) | survived  |  |  |
| 8 | S1b | pe_engine.v | WRAP_TOP's page bits (TRAP[11:9]) ignored | survived  |  |  |
| 9 | S1b | pe_engine.v | ORIGIN offset carries into the page instead of wrapping inside it | survived  |  |  |
| 10 | S1b | pe_engine.v | trap address limited to page 0 | survived  |  |  |
| 11 | S1b | pe_dma.v | legacy DMAn read shows COUNT's low 8 bits instead of saturating at 254 | survived  |  |  |
| 12 | S1b | pe_dma.v | a DMAn_COUNT write moves a legacy channel to the wide window | survived  |  |  |
| 13 | S1b | pe_dma.v | a DMAn_ADDR/COUNT write in the clock of a transfer loses the other field's advance | survived  |  |  |
| 14 | S1b | pe_core.v | with BANK.EXT the FIFO ports 0x4F/0x5F still push and pop | survived  |  |  |
| 15 | S2 | pe_engine.v | 32-bit CRC: the bit carried from H into V is H[14], not H[15] | not-applicable  |  |  |
| 16 | S2 | pe_engine.v | H shifts in 16-bit mode too (CRC32 = 0) | not-applicable  |  |  |
| 17 | S2 | pe_engine.v | CRC_FCS view not complemented | not-applicable  |  |  |
| 18 | S2 | pe_engine.v | mov crc, crc swap copies H into V but loses V | not-applicable  |  |  |
| 19 | S2 | pe_engine.v | RX_OVERFLOW: a same-clock clear still wins (the v4 race, not fixed) | not-applicable  |  |  |
| 20 | S2 | pe_engine.v | a host write to CRC (offset 8, BANK.EXT = 0) also overwrites CRC_X | not-applicable  |  |  |
| 21 | S3 | pe_core.v | engine 1 uses the MAC whatever OWNER says | not-applicable  |  |  |
| 22 | S3 | pe_engine.v | mput/mget do not wait while the MAC is busy | not-applicable  |  |  |
| 23 | S3 | pe_mac.v | RES shifts in zeros (logical, not arithmetic, shift) | not-applicable  |  |  |
| 24 | S3 | pe_mac.v | CLAMP8 turns a negative result into 255 | not-applicable  |  |  |
| 25 | S3 | pe_mac.v | INC wraps 0xFFFF to 0 instead of saturating | not-applicable  |  |  |
| 26 | S3 | pe_mac.v | MULA ignores CFG.UA (always sign-extends) | not-applicable  |  |  |
| 27 | S3 | pe_mac.v | RUN with A8 and odd n does not skip the half-used word | not-applicable  |  |  |
| 28 | S3 | pe_mac.v | a MAC_CTRL write does not abandon the running command | not-applicable  |  |  |
| 29 | S4 | pe_core.v | engine 1 wins over engine 2 on a pin both write | not-applicable  |  |  |
| 30 | S4 | pe_core.v | CTRL[10] RESTART2 ignored | not-applicable  |  |  |
| 31 | S4 | pe_core.v | CTRL2 FLUSH2 ignored | not-applicable  |  |  |
| 32 | S4 | pe_dma.v | DMA channel 2 can move in the same clock as channel 1 | not-applicable  |  |  |
| 33 | S4 | pe_core.v | with BANK.ENG, DMA0_ADDR/COUNT writes also reach channel 0 | not-applicable  |  |  |
| 34 | S5 | pe_line.v | SYNC_FALL ignored: NRZ/NRZI re-sync on rising edges too | not-applicable  |  |  |
| 35 | S5 | pe_line.v | Manchester accepts boundary edges instead of mid-bit edges | not-applicable  |  |  |
| 36 | S5 | pe_line.v | NRZI/biphase-mark decode inverted (a transition is a 1) | not-applicable  |  |  |
| 37 | S5 | pe_line.v | destuffing with ONES also counts runs of 0s | not-applicable  |  |  |
| 38 | S5 | pe_line.v | LINECFG.INV ignored | not-applicable  |  |  |
| 39 | S5 | pe_line.v | sample taken one clock late when the phase lands exactly on SAMPLE | not-applicable  |  |  |
