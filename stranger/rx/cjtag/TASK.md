# Task: cJTAG (IEEE 1149.7, OScan1) scan receiver on Chronium (receive round)

**Protocol.** Compact JTAG, IEEE Std 1149.7-2009 (Reduced-Pin and Enhanced-Functionality TAP), two-wire TCKC/TMSC link in the OScan1 scan format, carrying IEEE Std 1149.1 scans. Spec: https://standards.ieee.org/standard/1149_7-2009.html (1149.7: escape sequences; online activation (OAC/EC/CP); OScan1 scan format) and IEEE 1149.1, clause 6 (TAP controller state diagram). No network; the facts below are the ones the judge relies on.

**Your role.** Bus monitor on the TCKC/TMSC link between a debug probe (the sender) and
a target. Listen only: never drive a signal pin; nothing waits for you.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** TCKC on ui_in[0] (idles low). TMSC on ui_in[1] (idles high).

**Settings fixed for this test.** OScan1 format, TCKC nominal 1 MHz, 50 % duty.

**One message** = one IR or DR scan, a dict `{"reg": "IR" or "DR", "bits": n, "tdi": v}`:
n = number of TDI bits shifted (IR: 2..32, DR: 1..128); v = int, bit i of v is the
i-th bit shifted in (first shifted = LSB), 0 <= v < 2^n. Example:
`{"reg": "DR", "bits": 5, "tdi": 19}` (shifted 1,1,0,0,1). Messages in wire order.
**Payload bits of one message:** n + 1 (the TDI bits plus IR/DR).

**What the sender puts on the wire** (1149.7 escapes, activation, OScan1):
- TMSC is sampled at TCKC rising edges. Outside escapes it changes only while TCKC is low.
- Escape: TMSC edges while TCKC is high, counted per high period. Start-up: idle,
  then a reset escape (8 to 10 TMSC edges), then a selection escape (exactly 6 edges).
- The next 12 TCKC rising edges carry OAC = 1100b, EC = 1000b, CP = OAC xor EC = 0100b,
  each LSB first (wire order 0,0,1,1, 0,0,0,1, 0,0,1,0). Rising edges inside or
  before the escapes carry no data.
- Then OScan1 packets of 3 TCKC cycles each, no gaps in the framing:
  slot 1 = nTDI (inverted TDI), slot 2 = TMS, slot 3 = TDO (driven by the target;
  not part of any message: any level). One packet = one TCK of the 1149.1 TAP
  controller, which moves on its TMS bit (1149.1 clause 6 state diagram).
- After activation: 5 to 8 packets with TMS=1 (Test-Logic-Reset), then 1 to 4 with
  TMS=0 (Run-Test/Idle). Each scan then: TMS 1 (Select-DR-Scan), [IR only: 1
  (Select-IR-Scan)], 0 (Capture), 0 (to Shift), then n packets in Shift carrying the
  TDI bits LSB first, TMS 0 except 1 on the last (to Exit1), then TMS 1 (Update).
  Then 0 to 4 packets with TMS=0 (Run-Test/Idle) before the next scan's Select (0
  means Update goes straight to Select-DR-Scan); at least 1 after the last scan. The
  sender never enters Pause-DR/IR. The TDI bit counts only in packets whose TAP state
  is Shift-IR/DR; nTDI in all other packets is don't-care (any value).
- After the last scan TCKC stops low and TMSC returns high.

**Timing the sender may use** (1149.7 leaves the TCKC rate to the devices; these
are the limits of a typical probe set to 1 MHz):
- Every TCKC high time and every low time: 400 to 600 ns, varying cycle by cycle
  (TCKC 0.83 to 1.25 MHz).
- TMSC changes 20 to 200 ns after a TCKC falling edge (so >= 200 ns setup before rise).
- Escapes: TMSC edges 400 to 600 ns apart, the first 400 to 600 ns after TCKC rises,
  TCKC falls 400 to 600 ns after the last edge.
- Between scans TCKC may also stay low for an extra 0 to 20 us (clock stopped).
- Idle before the first edge: 20 to 40 us.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the signal is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`. The signal starts 2,000 clocks after setup() returns and plays while receive() runs; `info["clocks"]` is its length and `info["messages"]` how many messages it carries. receive() returns the list of messages, in order, each exactly as "One message" defines, at most 2,000,000 clocks after the signal ends. While receive() runs, with W = the sum over the messages of (ceil(payload bits / 8) + 4): the host may read at most 4 W + 64 words from the chip (every read counts, status polls too) and write at most W + 16; it may not read PIN_IN, and may not write pin registers or pin configuration. The firmware does the receiving: finding edges, recovering bits and timing, and assembling fields happen on the chip. The host only collects words and splits or joins them into the message's fields (shifts, masks, byte order); it may drop check fields. Decoding samples, durations or line codes on the host is "pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside the limits above, plays it into the pins on the reference model at this clock and compares your returned list with the messages sent: all right, in order, none missing, none extra. It then reruns the same hand-in on the chip's RTL, where every host access goes over SPI and takes about 220 clocks (1 to 3 on the model): firmware that needs the host to empty a FIFO quickly can pass on the model and lose data on the chip. You get one hand-in; there is no second. 