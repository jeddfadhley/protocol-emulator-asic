# Two limits of `uart_rx`

Both findings come from the Python model, not the RTL or a logic analyser.
The script `sw/tests/uart_rx_limits.py` prints both tables, and
`sw/tests/test_uart_rx_limits.py` checks them.

## Frames sent back to back

The [formal proof](verification-details.md#a-shipped-program-against-its-protocols-spec-formalprogrunsh)
covers one frame, with any baud error up to 3.7% either way. Streams have a
narrower band.

`uart_rx` re-arms its start wait 79 ticks after a start edge
([timing table](timing-table.md#uart_rx)). A frame is 80 ticks. With no idle
time between frames, a fast sender's next start bit can already be low at
tick 79. The program then times that frame from tick 79, not from its edge.
Above 80/79 − 1, about 1.27% fast, this error grows with each frame until a
sample lands in the wrong bit.

| Sender, at 1,562,500 Bd (CLKDIV 3) | Band that passes |
|---|---|
| Back to back, no idle time | −5.2% to +1.3% |
| 0.4 idle bits between frames | −5.2% to +4.3% |
| One frame at a time | −5.2% to +4.3% |

The single-frame band is wider than the proof's because the model's edges
have no jitter. An earlier run put the fast limit near +2%. Its sender model
adds an idle clock to each frame, so its frames ran slower than its bits.

## Stray bytes at 1,562,500 Bd

The [board record](../test/board/2026-12-09-xiao-uart-hw-reverse/README.md)
is a FAIL. In one 1 MiB run, every byte arrived correctly. But 4 stray bytes and
1 receive overflow came before one block. The record leaves the cause open.

| | What it shows |
|---|---|
| Measured | The published run: 4 stray bytes and 1 overflow at 1,562,500 Bd. Before a harness fix that evening, a 115,741 Bd run went wrong partway through, and the next rate inherited its stray byte. Cold starts: 9 of 9 runs clean. |
| Modelled | Six lows of 40 to 80 ns on the receive pin, before the first block, give the same 4 stray bytes and 1 overflow. |
| Inferred | A floating pin may not be the whole cause. In that earlier 115,741 Bd run, the stray byte came mid-run, while the sender was driving the line. |

The likely cause is glitches on that pin. This is likely, not proven. Nobody
captured the pin during the run.

In simulation, a low of one clock (20 ns) or more on an idle receive line can
become a 0xFF byte in the shipped UART receiver at 1.56 Mbaud. A 12-word
variant that re-checks the start bit ignores lows shorter than half a bit, with
the same baud tolerance. It is not shipped and has no formal proof, and the
board's stray bytes are not proven to be glitches.

| | Source |
|---|---|
| Variant | [`uart_rx_glitch.pasm`](../sw/programs/added/uart_rx_glitch.pasm), an added program, not one of the 72 |
| Checks | [pre-registration](../test/uart-glitch/PREREG.md) and [results](../test/uart-glitch/RESULTS.md), on the Python model and the RTL |

## A firmware fix, not shipped

[`uart_rx_stream`](../sw/programs/added/uart_rx_stream.md), 16 words, re-arms
the start-bit wait at tick 77 and pushes the byte during the next frame's start
delay. On the model it takes back-to-back frames up to about 3.8% fast. On the RTL
([`test/test_uart_stream_rtl.py`](../test/test_uart_stream_rtl.py)) it passed
back to back at 3.0% fast and 4.0% slow, two stop bits at 2.5% fast, and lone
bytes, with every clock equal to the model; the shipped `uart_rx` failed at
3.0% fast there, as the model predicts. A
[bounded formal proof](../test/uart-rx-stream-formal/RESULTS.md) covers two
back-to-back frames, from 3.0% fast to 4.0% slow; longer streams are tested,
not proved. It is an added program, not one of the 72.

