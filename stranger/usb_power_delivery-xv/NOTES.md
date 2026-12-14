# USB Power Delivery receiver

Claimed grade **pass**. Engine 0 runs `pd.pasm`, 128 assembled instructions
including the padding, lookup table and both words of each `ljmp`. Engines 1
and 2 are unused. The only signal input is engine pin 8 (ui_in[0]). There
are no pin writes.

## What the chip sends to the host

The firmware counts 32 groups of three edges for the 64-bit preamble.
It then reads all 20 ordered-set bits. For the seven allowed sets, the
third K-code and the low bit of the fourth uniquely determine the set.
Firmware emits the set's index in TASK.md order, 0 through 6. A reset
produces just this index.

For other packets each five-bit symbol selects an instruction in page 1.
Data entries load a decoded nibble. EOP branches to the end of the packet.
The CRC register is scratch storage with automatic CRC updates disabled.
It saves the partial word while ISR receives another code. Four nibble
shifts replace the entire word, low nibble first. The firmware pushes
the header, each object's low and high halves, then the two CRC halves.

RX DMA writes these words sequentially to packet RAM. At most
15 × (1 + 1 + 14 + 2) = 270 of 1,024 words are needed. The host waits
through playback plus 512 clocks for any final push, reads the DMA pointer
and reads exactly that many words from RAM. It names the set, takes the
header, joins halves according to header bits 14..12 and drops the two
CRC words. Each capture costs one write and one read beyond the words
stored. The host never has to keep pace with the FIFO.

## Timing argument

CLKDIV is zero. All offsets are from the synchronised bit-start edge at
clock 0. Synchronisation adds the same two clocks to both samples and
to all edges (ISA §1). One UI spans 151.515 to 185.186 clocks. Allowing
0.03 UI relative jitter and one clock of relative rounding, any mid-bit
edge is between clocks 71 and 99, and the next bit starts at clock 146
or later. These bounds also cover a rate change at the preamble boundary.

The preamble loop re-arms in at most four clocks, including the handoff
to the ordered set. For each subsequent bit, `jmp pin` samples at clock
32. At clock 106 the low-start path samples CC directly and the high-start
path samples its complement, so a change means one. Both paths reach
`sampled` at 108. Counting through the assembled branches, the next
`wait any edge` first executes at 109 within a symbol, by 127 after a
data symbol, and by 132 after a non-reset ordered set. It must observe
the old level once before a new edge (ISA §3, WAIT sources). DMA has no
competition during playback and drains every push before the next one.

After a reset or EOP, 14 iterations of 32 clocks skip any trailing
edges. These end by about 285 clocks from the last bit start, and the
next preamble wait is armed within 590 clocks of that start. The minimum
idle alone is 1,250 clocks. No nominal-rate estimate persists across bits
or packets.

## Checks

I used `sender.py` to generate the stimulus and expected messages from
TASK.md, with little-endian bytes, zlib CRC-32, LSB-first symbols and
rounded transition times. I ran `stranger/kit/run_receive.py` on the
reference model. All cases below returned the exact list in order and
passed the host rules. The slow runs approximate SPI with `--slow 220`.
I had no RTL run.

| Mode | Seed | Host | Messages | Timing or coverage |
|---|---|---|---:|---|
| mixed | 42 | ordinary and slow | 15 | All seven sets, GoodCRC replies, 0–7 objects, timing varied by packet |
| nominal | 71 | ordinary | 15 | 300 kbit/s, no jitter, 25 µs gaps |
| fast | 42 | slow | 15 | 330 kbit/s, alternating ±0.015 UI, 25 µs gaps |
| slow | 42 | slow | 15 | 270 kbit/s, opposite jitter pattern, 195 µs gaps |
| random | 71 | ordinary | 15 | Random rates, rate steps, independent jitter and gaps |
| max | 42 | slow | 15 | Seven objects each, 330 kbit/s, random jitter, minimum gap |
| resets | 71 | ordinary and slow | 12 | Alternating resets with no trailing edges |
| up, down | 71 | slow | 15 each | 300 kbit/s preamble, then +0.25% or −0.25%, alternating jitter |

The maximum capture used 271 reads and one write against limits of 2,164
and 541. The reset-only capture used 13 reads and one write against
304 and 76. To reproduce a run from the repository root, for example,

```sh
(cd stranger/usb_power_delivery && python3 sender.py fast --seed 42)
python3 stranger/kit/run_receive.py usb_power_delivery \
    stranger/usb_power_delivery/fast.txt stranger/usb_power_delivery/fast.json --slow 220
```

## Decisions and manual feedback

- TASK.md says a reset ends at the ordered set and describes trailing
  edges after EOP. I tried both conventions for resets. The mixed packets
  include trailing edges and the reset-only generator stops at the last
  K-code. Both reset patterns already finish low. The receiver only needs
  the final bit sample and ignores any subsequent transitions during the
  settling interval.
- I assumed the stated valid traffic. The preamble length and legal set
  suffixes suffice for alignment and identification. There is no rejection
  of malformed preambles, invalid codes or bad CRCs. A GoodCRC is received
  independently just like any other packet.
- ISA §2.6, Receive line decoding, gives detailed Manchester examples.
  I found it harder to infer the first BMC result after a long idle with
  repeated missing transitions. A worked BMC trace showing RX_CLK, RX_EVT
  and phase from idle through the first two bits would help. I chose
  explicit edge waits because the timing bounds leave room for them.
- ISA §3, Program memory and pages, explains the computed jump. The
  Assembler section in programming.md did not show a page alignment
  directive or how to check a table position. I padded explicitly and
  checked the assembled label address in setup. The Host side section
  also lacks a complete RX DMA readback example. I used §3a and the
  helpers in sw/pemu/hostapi.py to select the wide channel registers,
  since the short form wraps after 128 words.
