# Microwire receiver on Chronium: notes

## Claimed grade: pass

The firmware does all of the receiving. It finds CS frames, hunts for the start bit, samples DI at every
rising SK edge, notices the frame's end when CS falls, and packs the message bits into words. The host
does only this:
- It follows the DMA write pointer and reads the words.
- It joins their bit fields. Bit 15 set means "15 message bits in bits 14..0, the message continues".
  Bit 15 clear means "last word: the bits below the highest 1, which is the sentinel".
- That is a mask and shift on each word plus concatenation. The host never looks at samples, times or
  pin levels.

## Programs

| File | Engine | Instructions |
|---|---|---|
| `mw_rx.pasm` | 0, CLKDIV 0 | 24 |

That is the only program. Engines 1 and 2, the MAC, the CRC and the line decoder are not used.

**Design**
- Pins: CS = pin 8 (`JMP_PIN`), SK = pin 9 (absolute `wait gpio`), DI = pin 10 (`IN_BASE`). DO is
  ignored. The chip writes no pins.
- Waiting for an SK rise: `wait 0 gpio 9` / `wake !pin` / `wait 1 gpio 9`, then `jmp pin`. The wait
  ends on an SK rise, or when CS falls, which ends the frame.
- Start bit: the first SK rise in the frame with DI high (`mov x, pins` / `skip xodd`). A frame with
  no SK rise, such as the ready/busy poll, produces nothing.
- Each output word starts with a sentinel 1 (`in x, 1` with X = 1), then 15 message bits counted in Y,
  then a `push`. When CS falls the partial word is pushed. Its bit 15 is clear because it holds at
  most 15 bits.
  - Words per message: ceil((n+1)/15). That is 1 to 3 words, inside the TASK's budget of ceil(n/8)+4.
- Packet RAM: RX DMA channel 0 runs as a 1,024-word ring (`DMA0_COUNT` = 0x7FF), so the 4-word FIFO
  never waits for the slow SPI host.
- Host polling: the host reads `DMA0_ADDR` every `min(150k, max(2k, clocks/(8k+32)))` clocks. Each
  `RAM_DATA` read moves `RAM_ADDR` on by one, so the host writes nothing during `receive()`.
  - Speed check: filling the ring takes more than 200k clocks even at the fastest SK.
  - Read-budget check: polls ≤ 8k+32 + clocks/150k, well inside 4W+64.
  - It returns once it has `info["messages"]` messages.

## How I checked it

There was no generator here, so I wrote `gen.py` from TASK.md. It produces:
- Every instruction type (READ with 1 or 2 words of trailing zeros, WRITE, ERASE, EWEN, EWDS, ERAL,
  WRAL).
- x8 and x16 organizations, with address fields of 6-10 (x16) or 7-11 (x8) bits.
- Ready/busy poll frames (CS high, no SK, DO low then high) after WRITE, ERASE, ERAL and WRAL.
- DO activity, DI changing randomly after the last bit, and 20-40 µs of idle first.
- Timing modes:
  - **fast**: every half at 260 ns −10 % (234 ns), tCSS 100 ns, DI changing exactly 100 ns before the
    rise, tCSH 20 ns, tCSL 250 ns, CS falling 100 ns after ready.
  - **slow**: 2 µs +10 % halves, tCSS 4.1 µs.
  - **rand**: random per frame and per edge inside every TASK limit.
  - **mixed**: chooses fast, slow or rand for each frame.

I ran everything through `stranger/kit/run_receive.py`:
- 4 modes × 5 seeds × 25 messages, each at `--slow 0` and `--slow 220`. All 40 runs gave every message
  right with rules OK. Reads were at most about 200 against limits of about 740. There were 0 writes.
- 700 fast messages, enough to wrap the 1,024-word ring, at `--slow 220`: 700/700.
- 6 messages with the real busy times (1-6 ms, WRAL up to 15 ms), at `--slow 220`: 6/6.
- Speed margin, beyond the spec: SK halves of 200, 160, 140, 120 and 100 ns (100 ns is 5 clocks),
  40 messages each: all right. The fastest in-spec half is 234 ns, so the margin is about 2.5×.

Most of the busy waits were scaled down (`--busy-scale`) to save model time. That does not touch the
receiver, which only waits for CS.

Timing range covered: the whole range in TASK.md (SK halves 234 ns to 2.2 µs, all of the CS/DI
limits), on the model only. I could not run the RTL here.

## Hard, missing or unclear in the manual

- **programming.md "Assembler"** describes `python3 -m pemu.asm --timing`, but `pemu.timing` is not in
  `sw/pemu`, so the command fails with ModuleNotFoundError. I did the tick count by hand.
- **isa.md 2.5 (`wake`)**: it took me a while to see that `wake !pin` must come *immediately* before
  the WAIT, and that only the WAIT right after it is guarded. That is why every SK-rise wait in my
  program is the triple `wait 0` / `wake` / `wait 1`.
- **isa.md 3a / register map**: it does not say outright that `DMA0_ADDR` (0x72) reads back the live
  ADDR with no side effect. I took it from the register map ("holds [9:0] ADDR") and from the model,
  and relied on it. I also relied on a `RAM_DATA` read advancing `RAM_ADDR`, which section 3a does
  state.
- The `edge` wait's index is only 3 bits relative to `IN_BASE`. With DI as `IN_BASE`, SK is out of
  reach of that wait, so I used absolute `wait gpio` levels instead.

## Decisions I was unsure of

- **Leading zeros**: a rising SK with DI low before the start bit is skipped, as a 93Cx6 does. TASK.md
  says the first rise has DI high, so this should never happen.
- **Empty frames**: a frame with a start bit and no further bits would give an empty message. The host
  drops it, because messages are 8-44 bits.
- **What ends a message**: only CS falling. The message is every SK rise after the start bit, exactly as
  TASK.md defines it. The firmware does not parse opcodes or lengths.
- **Sentinel and continuation bit**: I count reading the sentinel position on the host (the highest set
  bit) as unpacking a field, not decoding. The bit counting and framing happen on the chip.
- **`gen.py`** is my own reading of the protocol and timing. The hidden generator may differ in details
  I did not model, such as exactly when DI changes after the last bit.
