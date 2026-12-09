# Engine-to-engine data through the packet RAM: feasibility test

Result: **it works.** One engine's RX DMA writes frames into a ring in the
packet RAM. Another engine's TX DMA reads them back out. After setup the host
does nothing. No frame came out stale, as garbage, reordered or lost, on the
model or on the RTL. The time from input to output is a fixed number of
ticks plus a window set by the two clock dividers.

Files:
- `sw/pemu/scenarios_bridge.py`: the two programs, the source and sink
  device models, and the latency formula.
- `sw/tests/test_bridge.py`: model tests (`pytest sw/tests/test_bridge.py`,
  22 tests, about 2 minutes).
- `test/test_bridge_rtl.py`: RTL tests (`cd test && make
  COCOTB_TEST_MODULES=test_bridge_rtl`, 3 tests, about 30 s). They are not
  part of the default cocotb run.

## The pipe

The TX DMA reads ahead whenever its FIFO holds fewer than 4 words
(docs/isa.md, section 3a). Nothing tells it whether a word has been written
yet. Four pad words per frame keep the read-ahead behind the writer:

1. Setup: the host writes 4 pads (0xFFFF) at BASE and points B's TX channel
   at BASE and A's RX channel at BASE + 4, both with COUNT 0x7FF (forever).
   B's FIFO fills with the 4 pads. The host then starts both engines and
   does nothing more.
2. Engine A (engine 0) reads a frame from a parallel source on uio[7:0], with
   a strobe on ui_in[0]. The frame is a length word n, then n data words. A
   pushes each word. Its RX DMA (channel 0) writes them to the ring. A then
   pushes 4 pads and sets flag 1.
3. Engine B (engine 1) waits on flag 1, which clears the flag. It pulls 4
   words, the previous frame's pads, which are already in its FIFO. Each pull
   lets its TX DMA (channel 1) read one word further, into the new frame,
   which is now written. B pulls the length, then sends n words. B's output
   is 16-bit serial, MSB first, with data on uo_out[0] and a clock on
   uo_out[1]. B's FIFO is left holding this frame's 4 pads.

Each frame takes n + 5 words of the ring. Both pointers wrap at 1,024 words
on their own.

## What was checked

The packet RAM is filled with junk (0xA000 | address) before the run, so any
stale read appears as a wrong word. The pads are 0xFFFF and the data is
0-255. The sink must receive exactly the concatenated data words, with
nothing extra in the 64 B ticks after the last word.

| Test (model) | What it covers |
|---|---|
| `test_random_frames` | 8 divider pairs (A/B CLKDIV 0/0 to 24/5) × host quiet or host reading the RAM port nonstop (one RAM clock in three, ahead of both channels). 60 frames each (15 at CLKDIV 24). Lengths 0-20, random strobe phase and width, 40% of frames back to back, random ring base. 870 frames in all. |
| `test_frame_arrives_mid_frame` | Frames of 20 and 14 words back to back: A finishes frame k+1 while B is still sending frame k. 3 divider pairs. |
| `test_back_to_back_short_frames` | 300 frames of 0-2 words with no gaps. |
| `test_ring_wraps` | Ring base 1018, 200 frames of 10-30 words (more than 3 × 1,024 words), so the stream crosses the top of the RAM at least 3 times. |
| `test_doorbell_is_one_bit` | The limit below. |

RTL (`test/test_bridge_rtl.py`, Icarus):
- 10 frames at CLKDIV 1/0 with the ring across the top of the RAM;
- 8 frames at 0/2;
- 8 back-to-back frames at 0/0 that arrive while B is mid-frame.

All pass. They also pass with `PEMU_MEMINIT=x BRIDGE_NO_JUNK=1`: the ring
starts as X, so a read of any word A has not written would put X on the
pins and fail. For the same frames, the RTL's per-frame latencies are the
same as the model's in the 1/0 and 0/0 runs:
[42, 41, 42, 41, -, -, -, 41, 41, 42] and
[29, 126, 29, 132, 29, 142, 29, 138]. The 0/2 run starts the engines at a
different phase on the two benches, because the start write goes over SPI on
the RTL. Its latencies differ by a clock or two, but both stay inside the
window.

## Latency

The latency runs from the source's strobe rise for a frame's last data word
to B's first clock rise for that frame. With B idle when A's flag arrives:

```
latency = 5 + 12 (CLKDIV_A + 1) + 12 (CLKDIV_B + 1) + qa + qb   clocks
          qa in [0, CLKDIV_A], qb in [0, CLKDIV_B]
```

- 12 A ticks: from A's `wait 1 pin` tick to its `set flag` tick (`in`,
  `push`, `jmp`, 4 × `mov isr, ~null` + `push`).
- 12 B ticks: from B's `wait 1 flag` tick to its first clock-high tick
  (5 `pull`s, `out y`, 2 `jmp`s, `pull`, `set x`, `out pins`).
- 5 fixed clocks:
  - 1 for the source level to reach ui_in;
  - 2 for the input synchronizer;
  - 1 for B to see the flag A set (both read the flags from before the clock);
  - 1 for B's side-set to reach the pin.
- qa and qb: where the strobe and the flag fall between the engines' ticks.

Observed on the model (`test_random_frames` seeds; every frame that found B
idle; none found it busy in this test):

| CLKDIV A | CLKDIV B | predicted window | observed, host quiet | observed, host reading RAM |
|---|---|---|---|---|
| 0 | 0 | 29 | 29 | 29 |
| 1 | 0 | 41-42 | 41-42 | 41-42 |
| 0 | 1 | 41-42 | 41-42 | 41-42 |
| 1 | 2 | 65-68 | 65-68 | 65-68 |
| 3 | 0 | 65-68 | 65-68 | 65-68 |
| 0 | 5 | 89-94 | 89-94 | 89-94 |
| 2 | 3 | 89-94 | 89-94 | 89-94 |
| 24 | 5 | 377-406 | 379-401 (13 frames) | 382-405 (15 frames) |

Host RAM traffic added no clocks. B's discard pulls come from its FIFO, and
the read-ahead into the new frame has clocks to spare. The host here reads
the RAM every 3 clocks. Real SPI reads it at most once per 16-bit word, so
once per 128 clocks at the maximum SCK of clk/8.

**B busy.** If B is still sending frame k when A's flag for frame k+1
arrives, B starts k+1 exactly 44 B ticks after the first clock rise of
frame k's last word. B does not wait. All the mid-frame tests check this to
the clock.

## Limit: the doorbell is one bit

Flag 1 counts nothing. Suppose A finishes two frames (k+1 and k+2) while B is
still sending frame k. Then the two flag sets merge, and B handles only k+1.
No data is lost, reordered or stale. Frame k+2 waits in the RAM, and the
next frame's flag releases it (`test_doorbell_is_one_bit`). So the rule is:
**B must finish frame k before A finishes frame k+2.**

The rule holds when B sends a frame faster than A receives one:
- B's word time (35 B ticks) is shorter than A's word time;
- frame lengths are equal, or vary little from one frame to the next.

DMX512 to WS2812 with fixed M channels meets it: a DMX slot takes 44 µs and
a WS2812 byte takes about 10 µs. The random tests pick their gaps so that the
rule holds (`make_gaps`). If a bridge cannot meet it, the fix is to give it
more flags. A could set flags 1 and 2 on alternate frames, and B would wait
on them in turn. That allows two frames of slack. It is now built: `flags=2` in
`scenarios_bridge.py` (`test_two_flags_*`), and the DMX512 to WS2812 bridge
uses it (docs/bridge.md).

## Not covered here

- Gate level, FPGA and real protocols are not tested here. The source is a
  parallel strobe bus and the sink is a clocked serial line. They are
  stand-ins for `dmx_rx` and `ws2812`.
- A ring overrun is not tested. It happens when A gets more than about
  1,020 words ahead of B, which the doorbell rule already prevents for
  frames up to 500 words.
