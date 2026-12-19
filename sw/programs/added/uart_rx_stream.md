# uart_rx_stream: uart_rx for back-to-back frames

Not shipped. An experiment beside `sw/programs/uart_rx.pasm`, which is unchanged.

## Why uart_rx loses fast senders on back-to-back frames

`uart_rx` timing, in ticks after `wait 0 pin 0` completes (8 ticks a bit):
`set x,7 [10]` takes ticks 1-11. The data samples are at 12, 20 ... 68. The stop
sample (`jmp pin`) is at 76, `in null,8` at 77, `push` at 78, and the wait is
armed again at **79** (docs/timing-table.md: "from tick 79").

The wait is a level wait. If the next start bit is already low at tick 79, the
wait completes at once, and the next frame is timed from tick 79, not from
its edge. With no idle gap, the sender's frame is 80/(1+e) ticks. While that is
at least 79 ticks (e <= 80/79 - 1 = 1.27 %), each frame starts from its own
edge again. Above that, each frame starts (79 - 80/(1+e)) ticks later than the
one before, relative to its edge, until a sample lands in the wrong bit
(at +2 %, 0.57 ticks a frame, so wrong within a few frames). The formal proof
covers one frame with ±12-clock edges, so this case is outside it. An idle gap
of 0.4 bits or more removes the problem.

## The variant

- The loop samples bits 0-6. Bit 7 is sampled on its own, and `in null, 8 [6]`
  moves the byte down during the 7 idle ticks that follow.
- After a good stop bit (tick 76), it arms `wait 0 pin 0 timeout` at **tick 77**.
- If a start edge comes, the byte is pushed during the new frame's 11-tick
  start delay (`push`, `set x,6 [8]`, `jmp`), so data bit 0 is still sampled
  12 ticks after the wait.
- If no edge comes, the wait traps (TIMEOUT 15, so at tick 92) to `flush`,
  which pushes the byte. A lone byte reaches the FIFO about 1.5 bits after
  its stop bit.
- 16 words instead of 11. Needs `.trap` and TIMEOUT = 15.
- Framing errors behave the same as in `uart_rx` (flag 0, no byte).

Cost: an edge that becomes visible on the one tick `flush` runs (tick 93) is
seen one tick late. That is an idle gap of about 2 bits from a sender
about 3 % fast. Earlier tries placed this blind spot on common gaps:

- TIMEOUT 7 with a two-word flush hit gaps of 0.7-1.0 bit (+1.4 %).
- TIMEOUT 7 with a one-word flush hit 1-bit gaps, as in 8N2 (+2.9 %).

## Bands (Python model)

These are the sender-rate ranges that pass, relative to the receiver's own
rate. In each, every rate from the lower limit to the upper limit passes, and
no rate outside that range passes.

| CLKDIV | Program | Single frames (4 idle bits) | Back to back (no idle) |
|---|---|---|---|
| 3 (32 clocks a bit, 1.5625 Mbaud at 50 MHz) | uart_rx | -5.2 .. +4.4 % | -5.2 .. **+1.3 %** |
| 3 | uart_rx_stream | -5.3 .. +4.3 % | -5.2 .. **+3.9 %** |
| 53 (432 clocks a bit, 115741 baud at 50 MHz) | uart_rx | -5.3 .. +4.4 % | -5.2 .. **+1.4 %** |
| 53 | uart_rx_stream | -5.3 .. +4.3 % | -5.2 .. **+3.9 %** |

The sweep tries only a few random start phases a rate. At exactly +3.9 %, an
RTL simulation lost a byte at one rare start phase
([results](../../../test/uart-rx-stream-formal/RESULTS.md)), so take about
+3.8 % as the back-to-back limit.

Idle-gap sweep, uart_rx_stream at CLKDIV 3 (4 phases a rate):

- Gaps of 0.5, 0.9, 1.0, 1.1, 1.4-1.8 and 3.0 bits pass from -5.2 to +4.3 %.
- A 2.0-bit gap passes from -5.2 to +2.8 % (the blind spot above).
- uart_rx at 0.4 bits or more passes from -5.2 to +4.3 %, and at 0.2 bits up to +3.3 %.

A sender at exactly 115200 baud is 0.47 % slow against CLKDIV 53. Add 0.47 %
to the CLKDIV 53 rows to get rates relative to 115200.

The single-frame bands are wider than the proof's ±3.7 % because these edges
have no jitter. The proof allows any edge to move ±12 clocks.

## Method

`uart_rx_stream_sweep.py` (this folder):

```
cd sw && python3 programs/added/uart_rx_stream_sweep.py PROG CLKDIV single|stream LO HI [N]
```

- The run is one process on the Python model (`pemu.bench.ModelBench`).
- The sender's bit time is 8(CLKDIV+1)/(1+e) clocks, which need not be a whole
  number. e steps by 0.1 %.
- Each rate runs PHASES times, each with a random sub-bit start phase and
  random data that always includes 00 FF 55 AA. That is 8 runs at CLKDIV 3
  and 2 at CLKDIV 53.
- Single runs send 8 bytes. Stream runs send 32 bytes at CLKDIV 3 and 16 at
  CLKDIV 53.
- A rate passes only if every run gets exactly the bytes sent and leaves flag 0 clear.

Not done in this sweep: RTL or cosim (see the RTL check below), a formal proof
(since done for two frames:
[results](../../../test/uart-rx-stream-formal/RESULTS.md)), or a hardware run.

## RTL check, 15 Dec

The full chip RTL (`test/tb.v`, Icarus 12.0, cocotb 2.0.1), in lockstep with
the Python model, on branch `uart-stream` after merging origin/main
(522cf63e) at 7c14ff4c. The test is
[`test/test_uart_stream_rtl.py`](../../../test/test_uart_stream_rtl.py):

```
cd test && make COCOTB_TEST_MODULES=test_uart_stream_rtl [UART_STREAM_OUT=../build/uart_stream_rtl.jsonl]
```

- The program is loaded and configured over the SPI host port, bit by bit
  (CLKDIV 3, 32 clocks a bit, TIMEOUT 15 for the variant). An RX DMA puts
  each received word in the packet RAM, and the host reads it back.
- The sender is `FracUart` from `uart_rx_stream_sweep.py`, held idle until
  the engine runs. The data always includes 00 FF 55 AA, and the first edge
  has a seeded random sub-bit phase.
- The lockstep is `StrangerBench` (`test/test_stranger_rtl.py`). Every clock,
  the model gets the same pins and the same host bus operation as the RTL.
  The RTL's pins must equal the model's, and on every host read the RTL's
  read data must equal the model's.
- A case passes only if there is no lockstep mismatch, every byte is
  received in order, and flag 0 is clear. The `uart_rx` case must instead
  lose bytes.

| Case | Program | Sender | Bytes | Clocks compared | Lockstep | Result |
|---|---|---|---|---|---|---|
| `stream_fast` | uart_rx_stream | +3.0 %, back to back | 32 of 32 | 22,097 | match | PASS |
| `stream_slow` | uart_rx_stream | -4.0 %, back to back | 32 of 32 | 22,832 | match | PASS |
| `lone` | uart_rx_stream | 0 %, 12 idle bits between bytes (each byte leaves through the trap to `flush`) | 4 of 4 | 11,380 | match | PASS |
| `stop2_fast` | uart_rx_stream | +2.5 %, 8N2 (1 idle bit) | 32 of 32 | 23,146 | match | PASS |
| `shipped_fast` | uart_rx (shipped) | +3.0 %, back to back | 14 received, wrong from byte 3, flag 0 set | 18,756 | match | FAILS, as expected |

All 5 tests pass in 15 s of wall time. The shipped `uart_rx` loses the
stream on the RTL exactly as the model does: the lockstep matches on every
clock. With `STRANGER_SELFTEST=8000` (one model pin flipped at clock 8000),
`stream_fast` fails at clock 8000, so the lockstep check is live.

The bench note: with the RX DMA writing the packet RAM, the RAM data port
(`bus_rdata`, address 0x69) shows X on clocks with no host read.
`StrangerBench` converts `bus_rdata` every clock, so the test counts X as
-1. It is still compared only on host reads, and on those it never
matches the model.

Not done on 15 Dec: a formal proof (18 Dec: done for two back-to-back frames,
[results](../../../test/uart-rx-stream-formal/RESULTS.md)). `formal/prog/uart_rx_spec.v` (one frame, every
edge within +-12 clocks) would carry over with small changes:
`formal/prog/gen.py` already takes a `.pasm` path and `timeout=15`, and the
byte's deadline must move from clock 330 to after the trap at tick 92 (about
clock 380), so the BMC depth grows from 365 to about 420. The proof that
matters here is back to back frames with a constant rate error. That needs
a new sender with two or more frames and a drift, and a depth of about 700
clocks or an induction like `formal/deep/uart_induct.sh`. That is a larger
job.
