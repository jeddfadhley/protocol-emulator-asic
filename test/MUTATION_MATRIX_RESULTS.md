# Hand-written mutant matrix: results

> Historical record of the first 59 hand-written mutants. The set has since grown to 81, all caught in CI on the lock commit ([docs/verification.md](../docs/verification.md), "Mutation testing (hand-written)").

59 bugs written by hand (`test/mutate.py`), each run against every check:
co-simulation against the Python model, the chip tests over the SPI pins, and
the formal proofs (where the mutated file has any). GitHub Actions run
47550608043 (`.github/workflows/mutation.yaml`, 20 shards, merged), 2026-12-05.

These mutants were written after the tests, by the same people, so this score
says how well the checks cover the bugs we thought of. For bugs nobody chose,
see `MUTATION_AUTO_RESULTS.md`.

| | count |
|---|---|
| mutants (all build) | 59 |
| caught by any check | **59/59** |
| caught by the chip (protocol) tests | 42 |
| caught by co-simulation | 56 |
| caught by formal proofs | 20 of the 43 in files the proofs read |
| caught only by the chip tests | 3 |
| caught only by co-simulation | 11 |
| caught only by formal | 0 |
| missed by every check | 0 |
| hangs (counted as caught; CI would time out) | 10 |

The three that only the chip tests catch are all in the SPI interface
(co-simulation starts at the register bus, below SPI): [23] bursts walk off a
FIFO port, [24] pops on the trailing edge, [40] bursts walk off RAM_DATA.

Key: `X` caught, `H` hang (counted as caught), `.` not caught, `-` no formal
proof reads that file.

```
[ 0] build=ok    cosim=X  protocol=X  formal=.  JMP x!=y inverted
[ 1] build=ok    cosim=X  protocol=H  formal=.  JMP x-- forgets to decrement
[ 2] build=ok    cosim=X  protocol=X  formal=.  !OSRE off by one
[ 3] build=ok    cosim=X  protocol=H  formal=.  autopush threshold off by one
[ 4] build=ok    cosim=X  protocol=H  formal=.  edge wait never arms
[ 5] build=ok    cosim=X  protocol=X  formal=X  trap does not jump
[ 6] build=ok    cosim=X  protocol=X  formal=X  every wait can trap
[ 7] build=ok    cosim=X  protocol=X  formal=.  CRC feedback tap wrong
[ 8] build=ok    cosim=X  protocol=X  formal=X  delay one tick short
[ 9] build=ok    cosim=X  protocol=X  formal=X  clock divider off by one
[10] build=ok    cosim=X  protocol=X  formal=.  wrap lands one late
[11] build=ok    cosim=X  protocol=X  formal=.  non-blocking PULL copies Y
[12] build=ok    cosim=X  protocol=.  formal=.  side-set pindirs do not override
[13] build=ok    cosim=X  protocol=X  formal=.  WAIT flag does not auto-clear
[14] build=ok    cosim=X  protocol=.  formal=.  TIME read after increment
[15] build=ok    cosim=X  protocol=.  formal=.  FIFO read pops a word it never showed
[16] build=ok    cosim=X  protocol=X  formal=.  PUSH iffull off by one
[17] build=ok    cosim=X  protocol=.  formal=.  OUT ISR count wrong
[18] build=ok    cosim=X  protocol=X  formal=-  engine priority broken
[19] build=ok    cosim=X  protocol=.  formal=-  loopback ignores pull-ups
[20] build=ok    cosim=X  protocol=X  formal=-  one synchronizer stage missing
[21] build=ok    cosim=X  protocol=.  formal=-  PIN_CLR drops engine writes
[22] build=ok    cosim=X  protocol=H  formal=X  FIFO count ignores pops
[23] build=ok    cosim=.  protocol=X  formal=-  SPI bursts walk off the FIFO port
[24] build=ok    cosim=.  protocol=X  formal=-  SPI pops on the trailing edge
[25] build=ok    cosim=X  protocol=H  formal=.  any-edge wait compares with the polarity bit
[26] build=ok    cosim=X  protocol=X  formal=.  any-edge wait records the wrong level
[27] build=ok    cosim=X  protocol=X  formal=.  differential pin not inverted
[28] build=ok    cosim=X  protocol=X  formal=.  differential pin direction not mirrored
[29] build=ok    cosim=X  protocol=X  formal=X  both DMA channels move in one clock
[30] build=ok    cosim=X  protocol=.  formal=X  TX DMA stops one word early
[31] build=ok    cosim=X  protocol=.  formal=X  TX DMA takes the read port during a host RAM read
[32] build=ok    cosim=X  protocol=.  formal=X  RX DMA ignores host RAM writes
[33] build=ok    cosim=X  protocol=X  formal=X  DMA address does not advance
[34] build=ok    cosim=X  protocol=X  formal=X  ring-buffer DMA runs out
[35] build=ok    cosim=X  protocol=X  formal=-  RAM read does not advance
[36] build=ok    cosim=X  protocol=.  formal=-  FLAG_SET overwrites the flags
[37] build=ok    cosim=X  protocol=X  formal=-  RX DMA stores the wrong engine's word
[38] build=ok    cosim=X  protocol=.  formal=-  latch memory opens half a clock early, before the data arrives
[39] build=ok    cosim=X  protocol=.  formal=-  packet RAM read misses a write still waiting to be stored
[40] build=ok    cosim=.  protocol=X  formal=-  SPI bursts walk off RAM_DATA
[41] build=ok    cosim=X  protocol=X  formal=-  late pin writes are not late
[42] build=ok    cosim=X  protocol=.  formal=-  PIN_SET keeps the late flag
[43] build=ok    cosim=X  protocol=X  formal=.  differential mirror drops the late flag
[44] build=ok    cosim=X  protocol=X  formal=-  STEP pulse wired to the RESTART bits
[45] build=ok    cosim=X  protocol=X  formal=X  fetch address misses RESTART
[46] build=ok    cosim=X  protocol=.  formal=X  fetch address misses a PROG write
[47] build=ok    cosim=X  protocol=.  formal=.  condition x<y is x<=y
[48] build=ok    cosim=X  protocol=H  formal=.  negated conditions not negated
[49] build=ok    cosim=X  protocol=H  formal=.  txdata condition inverted
[50] build=ok    cosim=X  protocol=X  formal=.  flag condition tests the wrong flag
[51] build=ok    cosim=X  protocol=H  formal=X  skip never skips
[52] build=ok    cosim=X  protocol=H  formal=X  a skipped instruction still runs
[53] build=ok    cosim=X  protocol=.  formal=X  a skipped wake still arms
[54] build=ok    cosim=X  protocol=H  formal=X  wake never wakes a wait
[55] build=ok    cosim=X  protocol=X  formal=X  wake stays armed after its wait
[56] build=ok    cosim=X  protocol=X  formal=X  add to X overwrites X
[57] build=ok    cosim=X  protocol=.  formal=X  add to Y adds to X
[58] build=ok    cosim=X  protocol=X  formal=-  reset strap ignored
```
