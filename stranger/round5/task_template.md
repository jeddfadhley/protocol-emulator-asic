# Task: <protocol name> transmitter on Chronium (Round 5)

<!-- Examiner: fill every <...>. One page: at most 70 lines. Facts from the
public spec only, each with its section. No code, no waveform drawings of
decoder output, no names or texts from the sigrok decoder. -->

**Protocol.** <full name>. Public spec: <URL> (<document, version, sections used>).
You have no network; the facts below are the ones the judge relies on.

**Your role.** <the sending side: controller / transmitter / ...>.

**Chip clock.** <50 MHz> (one clock = 20 ns). Firmware timing must be right at this clock.

**Pins.** <signal> on <pin number and name, e.g. 8 = uo_out[0]>; ...
<For lines the other side also drives: open-drain on uio pins, pulled up.>

**Settings fixed for this test.** <bit rate, mode, polarity, word size, addressing ...>

**One message.** <what send(bench, msg) receives: its Python type and fields,
value ranges> Example: `<example msg>`.
**Payload bits of one message:** <how counted, e.g. 8 x number of bytes>.

**What one message must put on the wire.** <framing, field order, bit order,
check fields, idle between messages, from the spec, with sections>

**Timing limits the judge checks.** <each limit with its spec section>

**The other side.** <none / what the peer device replies and when>

**Host.** Your handin.py defines `async def setup(bench)` (load and start
firmware, set idle pin levels; it does not see the messages), `async def
send(bench, msg)` (called once per message, in order) and optionally `async
def finish(bench)` (return when the last message is on the wire). In send()
the host may write at most ceil(payload bits / 8) + 4 words to the chip per
message, and finish() at most 4; reads are free. Host words carry the
message's fields as given (split into bytes or words as you like): no line
coding, bit timing, checksums or other protocol work on the host, and no
writes to pin registers or pin configuration after setup(). Pins move only
by firmware.

**Judging.** The hidden test draws the messages, runs your hand-in on the
reference model at this clock, records every pin on every clock, and checks
the recording with an independent decoder of this protocol and the limits
above. It then reruns the same hand-in on the chip's RTL. You get one
hand-in; there is no second.
