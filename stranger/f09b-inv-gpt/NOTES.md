# TRIWALK transmitter

**Claimed grade — pass.** `triwalk.pasm` assembles to **55 instructions**
on engine 0, in one page. The other engines are unused.

## Host and firmware

The host writes one unmodified 16-bit word per value to packet RAM, node
first, then each byte. It requests two DMA transfers of that same buffer.
For k bytes this costs one RAM address write, k + 1 value writes and two
DMA commands, or **k + 4 writes** against a limit of k + 5. The host reads
one RX acknowledgement after each transfer. Its contents are ignored.
The second acknowledgement comes after the idle gap, so no finish hook
or host timing is needed.

I took "message's values only" to mean the host may specify the DMA buffer
size but should leave even the four-bit count field to firmware. The first
pass counts words after the node. On the second pass the engine appends
that count to the node in ISR, loads OSR and discards five padding bits.
Each byte gets a fresh OSR load with eight padding bits discarded. Only
single-bit OUTs clock the CRC unit, configured with polynomial 0x3100.
The engine builds the 0x5A00 seed during START and takes a snapshot of
the CRC before shifting its high byte out. Further CRC updates cannot
change that snapshot. Flag 0 distinguishes the end of CRC from the end
of the message body.

## Timing and manual observations

- **ISA §3a, Packet RAM and DMA, and §2.5, Conditions.** The difficult
  part was deciding when an empty FIFO means the transfer has ended.
  `txdata` reports FIFO occupancy, with no DMA completion indication.
  I relied on the documented transfer timing only with engine 0 as the
  sole DMA client. The host finishes all RAM writes before DMA starts
  and polls STATUS during the pass. If a pull frees space at clock t,
  any remaining word can be requested at t+1, lands by the end of t+2
  and is visible at t+3. The counting loop tests five clocks after a
  pull. The sending loop has hundreds of clocks between pulls. The
  acknowledgements keep the two streams and successive messages apart.
- **ISA §1, Loopback mode.** I enabled loopback so `mov pins, ~pins`
  toggles the driven LINE. The host sets LINE high before enabling
  output. Firmware drives it low for START, toggles for each bit, drives
  low for END MARK and returns high for the gap.
- **ISA §§2.1 and 2.5, tick timing and skip.** My first version took
  an extra clock on class wrap. A cancelled jump still costs a tick.
  The final code conditionally cancels just an inversion. With
  s = previous class + bit, it adds 1 for s <= 1 and -2 otherwise.
  Both paths cost six ticks. At CLKDIV 0, START takes 6 × 32 + 2 + 6
  clocks. Each bit run takes 2 + 20 × (class + 1) + 12 + 6 clocks,
  including refill or CRC setup. END MARK reuses the class and the gap
  loop alone holds high for 1024 clocks.

## Waveform checks

From the repository root, run `python3 -B stranger/f09b/check.py`.
It invokes `stranger/kit/run_tx.py` with the default tail, checks the
host rule and reads bit 0 of the change trace from the setup return clock.
It checks idle at both ends, splits at high gaps, requires gaps of at
least 1000 clocks and requires **exact** 200 and 40/60/80 clock runs.
It decodes cyclic steps, checks the unique final repeat, count and bit
length, verifies CRC independently by polynomial long division, and
compares every decoded message in order. Both TASK.md CRC examples
passed. I also compared the node 5 example's run sequence to the table.

| Model batch | Frames | LINE edges | Minimum gap (clocks) | Total clocks with tail |
| --- | ---: | ---: | ---: | ---: |
| Example plus lengths 0 through 14 | 16 | 1200 | 1058 | 190675 |
| Repeated full-length patterns at nodes 0 and 127 | 16 | 2144 | 1171 | 248774 |
| Sweep covering every node and byte value | 128 | 10656 | 1075 | 893667 |

All three batches passed. I also ran
`PYTHONPATH=sw python3 -B stranger/f09b/check_slow.py` on the first batch.
It spaces model register accesses to take 220 clocks each and checks
that LINE stays enabled throughout capture. The same waveform checks
passed in 257080 clocks with a minimum gap of 2740 clocks. This tests
host latency on the model. I did not run SPI or RTL.
