# NOTES: hidden test for sigrok "parallel" (examiner, Round 5)

## Protocol choice
sigrok's `parallel` decoder is a generic clocked parallel bus: no spec of its own. I chose the
best-known real device of that kind: the PC printer port, **IEEE Std 1284-1994 (2000 revision),
Compatibility mode** ("Centronics"), forward direction: 8 data lines latched by the host's nStrobe
pulse, flow control by the printer's Busy and nAck. Sections relied on (cited by clause *name*;
I have no copy offline and do not trust my memory of clause numbers): the signal definitions
(Data 1-8, nStrobe, Busy, nAck, polarities) and the Compatibility mode clause (forward data transfer
cycle and its host timing).

## Pins and settings
- D0..D7 on uio 0..7 (trace bits 0-7). Eight host-only lines plus nStrobe do not fit the seven
  uo_out pins; 1284 data lines are bidirectional (byte/EPP/ECP modes), so uio is the natural place.
  The chip drives them push-pull (OE on) throughout.
- nStrobe on uo_out[0] (pin 8, trace bit 8). Busy on ui_in[0] (trace bit 16), nAck on ui_in[1]
  (trace bit 17), driven by the printer model via `bench.ui(dev, k)` (k = ui_in index; `Trace.ui(k)`
  in sw/pemu/sigrok.py maps it to trace bit 16+k, and device `step(wires)` gets the same int).
- Decoder: clk = nStrobe, `clock_edge` = falling (the asserting edge; data is valid from setup
  before it to hold after the rising edge, so either edge samples the same byte; falling is also
  immune to a reset-strap-low nStrobe being raised in setup()). `wordsize` 0 (a byte stream has no
  words), endianness irrelevant then. Annotation class `item`: one text per byte, the byte in hex,
  i.e. the whole message content.
- **rst = nAck, low-active.** Without it, the decoder only closes an item at the next clock edge,
  and the stand-in does not deliver EOFError, so the last byte of the trace would never appear
  (first selftest run showed exactly that; real sigrok-cli with send_eof would show it, so the two
  would disagree). With nAck on the reset input each acknowledge closes the byte it acknowledges,
  so the result is the same with or without EOF handling. Side effect: strobes while nAck is low are
  not decoded. To keep the host rule exactly the spec's ("strobe only while Busy is low", no stricter),
  the printer model drops Busy only 0.5 us *after* nAck has returned high. Classic printers vary in
  whether Busy falls before or after nAck ends; this one is a legal choice.

## Clock and lengths
50 MHz (frames are microseconds). Largest possible draw (14 x 40 bytes) synthesises to ~377k clocks
with the slowest printer cycle; MAX_CLOCKS = 2,000,000 (>5x). TAIL_CLOCKS = 10,000 (200 us) covers the
hold time and a full printer cycle (max 20 us + 5.5 us) after finish().

## Messages
A message = list of 1..40 bytes. 10-14 messages per draw: one of 1 byte, one of 40, one with 00/FF/55/AA
plus walking ones and zeros (every line both ways), one run of a repeated byte (each needs its own strobe
though the data lines don't move), one ESC @ + printable text + CR LF FF, the rest random length/content.
Payload bits = 8 x bytes; message boundaries are invisible on the wire.

## Limits (all host timing, 1284 Compatibility mode; 750 ns = 37.5 clocks -> 38 clocks)
- data setup >= 750 ns before nStrobe falls;
- nStrobe low 750 ns .. 500 us; data unchanged while low;
- data hold >= 750 ns after nStrobe rises;
- nStrobe falls only while Busy is low (clock before and clock of the edge).
Uncertain: the figures. My recollection of the 1284 host timing table is 0.75 us min for setup,
strobe width and hold, and 500 us max strobe width (original Centronics used 0.5 us minima). I used
the 1284 values since 1284 is the cited spec. Verified edges: 37 clocks fails, 38 passes; 25,001 fails.

## Printer model (peers)
Idle Busy=0, nAck=1. On a falling nStrobe while ready: Busy=1 after 100 ns. After nStrobe rises,
processes for 0.5/2/20/1/6 us (cycling per accepted byte), nAck low 5 us, Busy low 0.5 us after nAck
rises. Strobes while busy are ignored. synth() runs the same model clock by clock (reply one clock
after it sees the pins). If the judge's bench calls the nAck view before the Busy view, nAck lags by
one clock: harmless, no limit uses nAck timing.

## Broken waveforms
- `ignores_busy`: legal setup/width/hold at a fixed pace, never checks Busy (limits + lost bytes).
- `short_setup`: data only 300 ns before nStrobe.
- `short_strobe`: 500 ns strobe (old Centronics minimum, below 1284's).
- `no_hold`: next byte put on the lines as nStrobe rises.
- `msb_on_d0`: bit order reversed across D0..D7 (decoder texts wrong).
