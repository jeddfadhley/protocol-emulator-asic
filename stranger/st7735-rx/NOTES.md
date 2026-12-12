# ST7735 4-line serial receiver: notes

## Claimed grade

**pass.** One exception is in the limits section below: when nearly all of the 3,084 possible bytes come at 12.5 MHz, the RAM runs out (a bandwidth limit, not a decoding one).

The host only copies words and arranges them. It reads each 16-bit data word as two bytes (high byte first). It splits the byte stream at the positions engine 1 reports, using `position >> 3` (a shift). The first byte of each piece is `cmd` and the rest are `params`. It reads engine 1's Y register at the end to get the end of the last frame, and engine 0's ISR for an odd last byte. All edge finding, bit sampling, byte packing and frame detection happen in the firmware.

## Firmware

| file | engine | words | what it does |
|---|---|---|---|
| `st7735_data.pasm` | 0 | 64 (one page; 3 distinct instructions) | samples SDA at each rising SCL edge, packs 2 bytes per word (autopush 16); DMA ch 0 puts the words into a packet-RAM ring |
| `st7735_frame.pasm` | 1 | 192 (three pages) | counts SCL rises in Y; at the first rise of each CSX-low frame it pushes Y, the frame's start position in bits. DMA ch 1 puts these into a 16-word report area |

`gen_pasm.py` writes both files. The other `.py` files are development tools: `gen_signal.py` (signal generator), `batch.py` (generator check plus runner), `dbg.py`.

**Main idea: a jump table that reads all four pins from one sample.** `mov pc, ::pins` with IN_BASE = 14 jumps to the address
`32·CSX + 16·SCL + 8·SDA + 4·DCX + 2·pin12 + pin13`. Every idle slot holds the same `mov pc, ::pins`, so the engine checks all pins on every clock. On a rising SCL edge it lands in a slot that already knows SDA from that same sample. A plain `wait` followed by `in pins` would sample SDA one clock late. TASK.md allows a 1-clock SCL high, and SDA may change right at the falling edge, so that late sample could be wrong.

Pins 12 and 13 are the host SPI pins and toggle on the RTL. To make them constant, both line decoders are switched on with BITINC = 0. They then never deliver a bit, so the engines see pins 12–14 as 0.

Each bit costs: dispatch, one instruction, `wait 0 gpio 9` (SCL low), dispatch. A timing argument using TASK.md's minimums (rise-to-rise and fall-to-fall ≥ 4 clocks, phases ≥ 1 clock) shows:
- every rise is caught if (instructions before the wait) + (instructions between the wait and the dispatch) ≤ 2;
- a CSX high of only 2 clocks right after the last bit is caught if that sum is ≤ 1.

Engine 1 can't push and reset a counter in the time a short CSX gap leaves. So it uses pages as states:
- page 0 (between frames): on the first rise, `in y,16` pushes the position;
- page 1: on the second rise, Y += 2 (the CRC register holds the constant 2);
- page 2 (in frame): Y += 1 per rise; CSX high goes back to page 0 via `page 0` + `mov pc`.

D/CX is not needed: one CSX-low frame is one message, and its first byte is the command.

**Host.** setup() loads the programs, configures the engines, decoders and both DMA channels, then starts both engines with one CTRL write. receive() polls about every 800 clocks: DMA0_ADDR (data written so far), then up to 48 data words, then DMA1_COUNT (reports so far). If the data ring gets within 420 words of the report area, the host moves the area to the 16 words just behind its own read pointer. It writes DMA1_ADDR, takes a consistent (COUNT, ADDR) reading to see which reports went where, and reads the old ones first.

## How I checked it

`gen_signal.py` builds signals from TASK.md's rules, in whole clocks:
- 1–12.5 MHz, duty 25–75 %, ±1 clock jitter;
- phases ≥ 1 clock, rise-to-rise and fall-to-fall ≥ 4, highs up to 40 clocks;
- 0–100 extra clocks between bytes;
- SDA changes anywhere from the previous fall to 1 clock before the rise;
- D/CX changes between bytes;
- CSX lead and tail 1–50 clocks, CSX high 2–250 clocks.

Corners:
- `fast`: 4-clock periods with 1-clock highs or lows, SDA changing exactly at the fall, CSX high 2 clocks, 1 clock from CSX to SCL each way;
- `slow`: 1 MHz with long gaps;
- `rand`;
- `mixed`: each message picks one of the above.

Message lengths mix 0–6 params, random 0–256, and 256.

`batch.py` decodes every generated signal with an independent reference decoder, asserts the timing minimums were actually reached, and runs it through `stranger/kit/run_receive.py`.

Results:
- 4 seeds each of rand, fast, slow and mixed, with and without `--slow 220`: all 12/12, rules OK.
- 12 × 0 params at fast and slow, with `--slow 220`: pass.
- 12 × 256 params at rand and mixed rates, with `--slow 220`: pass. This case also exercises the report-area move.
- 12 × 256 at the fast corner without `--slow`: pass.
- Host reads and writes stayed well under the limits (for example 1,650 of 12,592 reads).

## Limits and decisions I was unsure of

- **RAM bandwidth.** With `--slow 220`, 12 × 200 params at the 12.5 MHz minimum timing passes, but 12 × 230 and 12 × 256 fail. The packet RAM holds 1,024 words (2,048 bytes) and a host at ~220 clocks per access drains only about 1 word per 250 clocks, while the data arrives at 1 word per 64 clocks. Roughly, the total must stay under ~2,400–2,700 bytes when everything is at 12.5 MHz. Random lengths (mean ~1,550 bytes) or slower rates are fine. Words are already packed as densely as possible (2 bytes per word).
- If the RTL bench reads RAM in bursts, `bench.ram_read` uses them and the limit improves.
- I assumed unused decoder outputs (pins 12–14) are 0 after reset with BITINC = 0. The model shows this, and the line-decoder section implies it.
- D/CX is ignored. Framing comes from CSX only, as TASK.md defines a message.

## Manual: hard, missing or unclear

- **isa.md §3, "Sources" / MOV:** it isn't stated explicitly that `mov pc, ::pins` takes the low 6 bits *after* the bit reversal. I confirmed it in `model.py`. This combination makes a single-clock multi-pin dispatcher; the manual never suggests it, and it was the key to this task.
- **§1 Pins, §2.6:** an engine's view of pins 12–14 (the host SPI pins) changes during host accesses. Only with the line decoder enabled are they "replaced"; the manual doesn't say what values they then hold when BITINC = 0. I took it from the model.
- **§3a DMA:** forever mode (COUNT 0x7FF) always rings over the whole 1,024 words. There is no way to make a smaller ring outside the 128-word short form, so two streams have to share the RAM by hand. Also, whether the ADDR increment from a same-clock transfer survives a host DMAn_ADDR write is only implied ("the other field still advances"). I avoided depending on it by checking COUNT and ADDR together.
- **§3 "page":** the rule that a `wait` disarms an armed page is easy to miss and forces `page` to sit right before the jump.
- The 220-clock host access on the RTL (TASK.md) is the real limit; the manual gives no host-throughput figure.
