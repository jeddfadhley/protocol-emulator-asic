# TURNSTILE transmitter

**Claimed grade — pass** for all addresses 0–15 and lengths 0–15.

| Engine | Program | Assembled instructions | Job |
| --- | --- | ---: | --- |
| 0 | `frame.pasm` | 60 | Gap, header, check, bit order, opening, closing and parking requests |
| 1 | `step.pasm` | 35 | Stuffing, phase, pin states and edge spacing |

Both run at CLKDIV 0. Engine 2 is unused. Setup writes idle data before enabling the two output drivers.

## Host boundary and buffering

The host sends the address and list length in separate FIFO words, then packs the unmodified data bytes in pairs, first byte low. I treated list length as a message value because it is the size of the supplied array. Engine 0 constructs the actual header from the two nibbles. It ignores the unused half of an odd final word. A send costs 2 + ceil(length / 2) writes against a limit of 5 + length. All timing, framing, stuffing and check arithmetic run on the chip.

I would have used the unavailable packet RAM and TX DMA to stage a frame before starting transmission. Instead, `bench.send` polls for space in the four-word FIFO. After consuming the length, engine 0 waits 1,600 clocks and sends the opening and header before it needs any data. Thereafter a pair lasts at least 800 clocks. At 220 clocks per access, even the remainder of a stale full-status read, a fresh read and a write take at most 660 clocks. This is why I packed pairs. The check is rotate-and-add, so it needs no CRC hardware or CRC register.

I omitted `finish` because the runner records another 100,000 clocks. At the last write there can be one frame in progress and at most two more in the FIFO, since every frame needs at least two words. Even allowing 136 body bits, 45 inserts, eight turn steps and three parking steps, each queued frame takes under 12,000 clocks including the gap.

## Firmware details

Engine 0 keeps the running check in the low byte of ISR, initially H. To rotate it, it shifts two copies of that byte into ISR, then shifts right by seven with zero fill. The low byte now contains the rotated value. Adding OSR includes the current data byte. The high byte of the sum can be discarded because the next update and final transmission use only the low eight bits. OSR shifts right for transmission. The eight-bit pull threshold marks each byte boundary even with autopull disabled.

Engine 1 starts with X = 0 and Y = 3. The low two bits of X index four jumps that select pin values 3, 2, 0, 1 in forward order. It updates HOME after each write. Y counts how many more zeros will trigger stuffing. On the third it withholds ACK and issues an F before acknowledging, even at the end of C. RAW disables counting for the closing turn. Engine 0 then requests F steps until HOME is set.

Counting from a pin write at clock 0, engine 1 sets ACK at 4 and checks GO at 39. Engine 0 can see ACK at 5 and sets GO by 27 on the longest in-frame path with data ready. Both directions reach the phase dispatch at 47, followed by OUT PC at 48, a jump at 49 and the next pin write at 50. Stuffing rejoins the forward path at 42. A wait for the next frame can extend idle indefinitely.

## Waveform checks

From the repository root I ran

```sh
PYTHONPATH=sw python3 -B stranger/f04b/check.py
```

The test runs `ablation_check.py` around `run_tx.py --trace` and uses the reported capture start and end. It checks idle at each boundary, single-wire edges, exact 50-clock spacing within frames and at least 1,500 clocks of idle. It determines F/R from the changed wire and the old A/B equality. It finds the first run of at least four R steps, assigns the last four to closing, checks parking, removes stuffing, reconstructs bytes LSB first and verifies length, check and message order. It also compares all 36 states of the worked example directly to TASK.md.

- The 16-message set included empty messages, the example, and repeated maximum-length constant and alternating patterns. All 2,006 edges checked out. The shortest idle was 1,635 clocks.
- A seeded sweep of every address/length pair decoded 256 messages and 23,256 edges in 1,664,055 clocks. It covered all four parking counts, closing runs of four through six R steps and stuffing after the final check bit.
- The empty input produced no edges. The runner reported host and ablation rules OK in all three runs.
- I also repeated the 16-message set on ModelBench with each host read and write stretched to 220 clocks. The same checks passed in 249,380 clocks. This approximates SPI latency. I did not run RTL.

## Manual feedback and decisions

- **ISA 2.4, FIFOs and shift registers, and 3, JMP conditions and MOV destinations.** The hardest point was using OSR as both a two-byte buffer and a byte counter. I combined the threshold definition with MOV's count reset and used `mov osr, osr` after the low byte. A short example showing how to restart the count while keeping the shifted value would help.
- **ISA 3, Event flags, and 2.1, Ticks and timing.** I allowed a clock for flag visibility and used separate request and acknowledgement flags. The flag wait consumes its flag, so the direction and HOME status use separate, persistent flags. I counted cancelled instructions in both timing paths.
- **Programming, Test bench, Time.** The table gives 204 clocks per RTL access and TASK.md says about 220. I sized the FIFO margin and ran the slow test using 220. The example's first edge at 30 microseconds was read as an example of the minimum idle interval, since the sender rule says at least 30 microseconds.
