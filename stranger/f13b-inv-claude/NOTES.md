# f13b: WEAVE-8 receiver: notes

## Claimed grade: **pass**

The firmware does all of the receiving. It finds the CLK edges, samples DAT at each edge, decodes and checks the header, and counts the frame to 8 + 16N edges. It de-interleaves the data and corrects or rejects every [8,4,4] codeword. It assembles each byte as 16*hi + lo, and checks for a missing edge inside a frame and for an edge that comes too soon after a frame. The host waits for the signal to end, then reads the words the RX DMA left in packet RAM. It splits them into messages: header word, byte words, trailer. It decodes nothing. Its only check is that the number of byte words matches the header word, which the firmware already guarantees.

The Hamming decode table is built by the firmware itself, at start, in packet RAM. It computes the syndrome of each of the 256 codewords and uses a `mov pc` jump table to pick the action. The host writes no table, only the configuration: the program, PINMAP/CLKDIV/TIMEOUT/TRAP, MAC ownership and the RX DMA channel.

## Files
- `weave8_rx.pasm`: the firmware, engine 0, CLKDIV 0.
- `handin.py`: `setup`/`receive`.
- `gen_signal.py`: my WEAVE-8 sender, written from TASK.md, with an independent reference decoder of the "Receiver procedure". It checks every signal it writes.
- `sweep.py`: random signals through the hand-in, using `rxcommon.run` and the limits of `run_receive.py`.
- `errtest.py`: invalid captures.

## Instruction count
`weave8_rx.pasm` is one program of **280 words**:
- **127 words: the receiver** (pages 0–1). Page 0 is exactly full: 64 words of header, data loop and high nibble. Page 1 holds the low nibble, frame end, gap check, trap handler, error/resync and the slot re-init.
- **134 words: start-up and table builder** (pages 2–4, run once in `setup`).
- **19 `nop`s of padding.** The jump table must start at word 0 of a page (`mov pc` jumps within the page), and the table write must start a page so that its jumps stay local.

## How it works
- **Pins.** IN_BASE = 9, so `in pins, 1` reads DAT. CLK is `pin 15`, which is (9 + 15) mod 16 = pin 8. Edge waits only reach IN_BASE + 0..7, so the loop alternates `wait 1 pin 15` / `wait 0 pin 15`. That works because every frame starts on a rising edge and has an even number of edges, and every de-interleave round (2N bits) is even too.
- **Data.** Each codeword m has a packet-RAM slot (address 1023 − m), reached through the MAC (`mac.rd`, `mget isr`, `in pins, 1`, `mac.pw`, `mac.wr`). A slot starts at 0x80. After the 8th bit, bit 15 is set (`xneg`), so the firmware knows the codeword is complete and needs no round counter. It then does one table lookup, writes the slot back to 0x80, and pushes a byte after each odd codeword.
- **Output.** Per frame: N−1, then N byte words, then 0x8000 (good) or 0xC000 (error). A header word of 0xC000 means the header was uncorrectable.
- **Host traffic** while `receive` runs: 1 write (RAM_ADDR) and 1 + Σ(N + 2) reads. For 16 × 16-byte messages that is 289 reads against a limit of 1344.
- **Timing (measured on the model).** From a CLK edge's sample index, the engine is waiting for the next edge again within at most **33 clocks**. That is under the receiver's minimum spacing of 38 and the sender's minimum of 43. DAT is read about 1 clock (header) to 6 clocks (data) after the edge index; DMA contention can add a clock. That is inside the ±10 window where DAT is guaranteed stable.
- **Error detection.** TIMEOUT = 66 stalled evaluations on every CLK wait inside a frame. A missing edge traps somewhere between about 70 and 100 clocks after the previous edge. That is never for a valid spacing (tested at 62) and always before a 150-clock gap ends. After a frame, a delayed `wait … timeout` checks the gap: an edge up to about 135 clocks after the frame's last edge is flagged, and a gap of exactly 150 passes (tested).

## How I checked it (all on the reference model, judged by the same `rxcommon.run` as `run_receive.py`)
- **Example.** `gen_signal.py` reproduces TASK.md's example for `[92]`: the bit string, and the DAT edges 425/575/675/… within ±2.
- **`sweep.py`: 320 random tests, 8–16 messages each, every one exact with the host rule OK:**
  - `spec` (60): rate 0.97–1.03, ±2 edge jitter, gaps 300–1200 × rate.
  - `corners` (60): rate exactly 0.97 or 1.03.
  - `flips` (60): one flipped bit in about 60 % of all codewords, header included, so every correction path is exercised.
  - `dat` (60): DAT changes anywhere at least 11 samples from a CLK edge, DAT pulses inside gaps, half of them with flips.
  - `stress` (60): **every CLK spacing drawn uniformly from 38–62** (the receiver's limits, wider than the sender's 43–57), gaps from about 150.
  - Plus 20 more with `--slow 220`.
- **Fixed extremes.** Every spacing 38, 50 or 62, with every gap 150, 151 or 155: all pass.
- **Through `run_receive.py --slow 220`.** 16 messages × 16 bytes with flips, and 8 one-byte messages (0x00/0xFF/0x0F/0xF0) at rate 1.03: both exact, rules OK.
- **Decode table.** All 256 entries read back and compared with the reference decoder: 0 mismatches, 112 uncorrectable entries (256 − 16 × 9).
- **`errtest.py`** (invalid captures): two flips in a header, two flips in a data codeword, a frame cut off mid-way, an extra edge after a frame, a spacing of 90, and a last frame cut off. Each is reported for the right frame, and the frames after it are still received.
- **`setup()`** takes about 18k clocks on the model and about 85k with `--slow 220` (limit 2M).

## Decisions I was unsure of
- **Decode table.** It lives in packet RAM, but the firmware computes it; the host only configures. I took this to be firmware decoding. I chose not to have the host write the table, because that could have been read as host help.
- **How to "report a problem".** TASK.md does not say how `receive()` should report an invalid capture. Mine raises `WeaveError` naming the bad frame(s). The firmware marks every bad frame and resynchronises on the next gap.
- **Error checks not implemented.** Only valid captures are judged, so these are left out:
  - DAT setup/hold (a DAT edge within 10 of a CLK edge)
  - a first sample at 1
  - a last sample at 1, or fewer than 150 samples after the last edge (the firmware cannot see the end of the capture)
  - spacings of 37 or less
  - spacings of 63 up to about 70–100 inside a frame, and about 136–149 after a frame; these fall between the timeout and the limit.
  Every valid capture is unaffected.
- **Host consistency check.** The host checks that the number of byte words equals header + 1. This is redundant (the firmware counts the edges), so I don't count it as host decoding.

## What was hard, missing or unclear in the manual
- **isa.md, "WAIT sources".** `edge` / `any edge` take only a 3-bit index (IN_BASE + 0..7), but `in pins` always starts at IN_BASE. With DAT on pin 9 and CLK on pin 8, I can't have DAT at bit 0 and also use an edge wait on CLK. I fell back on alternating level waits (`pin` takes a 4-bit index). The manual does not point out this coupling.
- **isa.md "Program memory and pages" / programming.md "Syntax".** The assembler has no `.org`/`.align`, so a `mov pc` jump table at a page start needs hand-counted `nop` padding. The manual also does not warn that `skip` + `ljmp` does not work: `skip` cancels only the `page` word, and the `jmp` then lands in the current page. I avoided that pattern.
- **No AND/XOR.** Syndrome bits are computed as sums, with `in x, 1` taking the low bit (parity). It works, but a note in programming.md "Tips" would help.
- **The MAC's `mac.rd` / `mac.wr` as random-access engine RAM** is what made per-codeword de-interleaving possible. It is documented only in section 8, as part of the MAC, not as general engine RAM access. The exact `mget`-after-`mput` stall (8.2, "Exact timing") was clear.
- **programming.md** names example programs (`sw/programs/…`, `eth_rx.pasm`, …) that are not in this copy, as the brief warned.
