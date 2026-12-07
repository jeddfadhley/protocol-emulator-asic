# seven_segment on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py seven_segment`):

    seven_segment: PASS  (34175 clocks, decoder seven_segment)

I also ran the same judge function with 8 other beacon strings (by pointing
`BEACON_FILE` at a temp file from a separate script, without changing the
judge). All of them passed. The second judge (real sigrok-cli) could not
be run here: `--export` works, but `python3 -m pemu.sigrok_cli compare`
fails with `FileNotFoundError: 'sigrok-cli'` because sigrok-cli is not
installed on this machine. That check is still to be done.

## Firmware

`seven_segment.pasm`: **5 instructions**, engine 0, CLKDIV = 9.

    mov pindirs, ~null      ; once: drive the 8 segment pins
    pull block              ; loop: next character
    mov pins, ~osr  [31]    ; lit segments go low (common anode)
    nop             [31]    ; character shown for 64 ticks (640 clocks)
    mov pins, ~null [31]    ; blank for 32 ticks plus any pull stall

Pins uio[0..7] = A, B, C, D, E, F, G, DP. Decoder option
`polarity = common-anode`.

## What the host does besides feeding data

- Before the engine starts, it sets PIN_OUT[7:0] high (the idle level: all
  segments off). This is the same kind of step as the UART example's idle
  level.
- Font lookup: the host turns each random character into its segment
  pattern (bit k = segment k lit, bit 7 = DP). The firmware has no font
  table. I count the segment pattern as the data being sent, since a
  7-segment display has no other encoding, so I don't count this as
  "host help".
- Messages: 20-40 characters chosen by rng from the decoder's whole table.
  When a character has several patterns (7, V, M, ...), rng picks one. rng
  also picks the DP for each character. A blank (' ') is always sent with
  its DP lit, because a blank with no DP would merge with the blanks around
  it.

## Decisions and why

- **Blank between characters.** The decoder emits one annotation each time
  the pins change, so two equal characters in a row with nothing between
  them would decode as one. The firmware therefore blanks the display after
  every character. This is ordinary display behaviour, and the blanks are
  real states that the decoder reports, so the expected list includes them:
  `[' ', c1, ' ', c2, ..., ' ', cN]`.
  - The leading `' '` is the blank display from reset to the first
    character.
  - There is no trailing `' '`: the decoder only annotates a state when it
    ends, and the last blank never ends.
- **Common anode on uio pins.** I wanted the DP channel, so I needed 8
  pins, which means uio[0..7]. Those pins float, and the bench pulls them
  high, so at reset they read as 1. With common-cathode the first trace
  samples would decode as "8." (every segment lit). With common-anode, the
  pulled-up idle reads as an unlit display, and the host's PIN_SET keeps it
  unlit when the drivers turn on, so there is no glitch.

## Manual notes (hard / unclear / missing)

- isa.md §1 doesn't say what an undriven uio pin reads as outside loopback
  (only loopback is described: "reads as pulled up"). I had to read
  `bench.py`/`resolve` to see that the trace shows 1 there, and that
  decided the polarity.
- isa.md "MOV destinations": `mov pins, ~osr` writes the low OUT_COUNT
  bits. This follows from "Writing n bits at base b" in "Pin writes", but
  it is not stated for MOV from a 16-bit source. The run confirms it.
- programming.md lists `mov` sources only in the instruction table, which
  is enough. `~null` as "all ones" worked as expected.
- Nothing missing for this protocol. It is static levels, with no timing
  constraints from the decoder.
