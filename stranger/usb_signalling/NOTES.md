# usb_signalling on PEMU

**Claimed grade: pass**

Judge's last output line:

    usb_signalling: PASS  (24800 clocks, decoder usb_signalling)

The second judge (real sigrok-cli) could not be run here because `sigrok-cli`
is not installed in this sandbox. `--export` wrote the session file and
manifest without errors, but the `compare` step stopped with "sigrok-cli not found".

## What is sent

There are eight USB **low-speed** packets: DATA0 and DATA1 in turn, each with 0 to 8 random
data bytes from `rng` (8 is the low-speed maximum packet size). Each packet is SYNC,
PID, the data bytes, CRC16, then an EOP of SE0, SE0, J. The pins are D+ = pin 8 and D- = pin 9
(uo_out[0], uo_out[1]). The clock is 50 MHz with CLKDIV 0, and one bit takes 33 clocks
(1.515 Mbit/s, which is 1.0% fast; USB low speed allows ±1.5%).

The decoder runs with `signalling = low-speed`. `ANNOTATION = "bit"`, and
the expected list is every unstuffed bit of every packet: SYNC `00000001`, the PID LSB first,
the data LSB first, then the CRC16. Stuff bits and EOP are not in the list, because the
decoder puts them in other classes.

## Firmware: `usb_ls_tx.pasm` (one program, engine 0)

- 47 real instructions: 2 in page 0 (`ljmp init`) and 45 in page 1.
  Page 0 is padded with 62 `nop`s that never run, so the file assembles to
  109 words.
- The firmware does all the signalling: the SYNC pattern, NRZI (the line state is kept in the ISR and toggled
  with `mov isr, ~isr`), bit stuffing after six 1s (counter X, including
  across the PID/data/CRC boundaries and before EOP), the **CRC16 on chip**
  (the CRC unit with `CRC_OUT`, polynomial 0x8005, preset to 0xFFFF by `mov crc, ~null`
  after the PID; sent as `~CRC`, bit-reversed into the OSR because the data shifts out LSB
  first), the EOP and idle J.
- Bit dispatch uses `out pc, 1`, which lands on page-1 words 0 and 1. The bit loop sits in page 1
  so that page 0 word 0 can stay the reset entry point.
- Phases (PID, then data, then CRC, then EOP) are tracked with event flags 0 and 1. All paths are
  balanced to exactly 33 ticks per bit, and the comments give the tick of every
  instruction. I checked on the model trace that every in-packet edge falls on the
  33-clock grid, over 40 random seeds and the fixed data patterns 0xFF, 0x00, 0x7F and 0xFE
  (0xFF gives 92 stuff bits). All of them decode exactly.

## What the host does besides feeding data

- It sets PIN_OUT so the idle level is J (D- high) before it starts the engine. The firmware also
  drives J at init.
- It writes each packet into the packet RAM as `[PID, 8*nbytes, data words…]` and starts
  TX DMA channel 0, so the FIFO never runs dry in the middle of a packet.
- The host computes nothing the protocol needs: the CRC16 is generated on chip. The
  CRC in the expected list is computed independently in Python, so a PASS also
  confirms the CRC the chip made.

## What was hard, missing or unclear

- **isa.md 2.1 / programming.md "Tips"**: I lost 3 ticks per stuff bit the first time.
  A conditional `jmp x--, tail [3]` that does *not* jump still takes its delay.
  2.1 does say "every instruction takes exactly 1 + delay", but the manual has no
  example of a delayed conditional jump that falls through. One would help.
  The decoder tolerated the error, so I only found it by checking edge spacing on the trace.
- **isa.md §3 "OUT destinations" / v5 pages**: `out pc, 1` as a two-way branch
  must land on words 0 and 1, which is also the reset entry point (restart sets
  PC = 0). The manual does not mention this conflict. My workaround was to put the dispatch in page 1,
  because "the low 6 bits of `out pc` select a word in the page of the jumping instruction". The
  assembler has no `.org`, so I padded page 0 with nops.
- **isa.md §1 differential pairs**: DIFF cannot make SE0, because the mirror write replaces the
  engine's own write to the second pin. I used a 2-bit `mov pins`/`set pins` instead.
- The 50 MHz clock gives 33.33 clocks per low-speed bit. I chose 33 clocks (the manual's
  own `usb_ls_tx` figure) rather than a 33/33/34 pattern, because no register was left
  for a modulo-3 counter. The sigrok decoder tracks the 1% drift on every 0 bit. Full
  speed (12 Mbit/s, 4.17 clocks per bit) was not attempted.
- isa.md names `usb_ls_tx.pasm` and `usb_fs_rx.pasm`, which were removed for this test. Section 2.6
  comes before 2.4 in isa.md (a cosmetic issue).

## Decisions I was unsure about

- SAMPLERATE = 50e6, the example's clock. I did not move the clock to 48 MHz to get an exact
  32 clocks per bit.
- `signalling = low-speed` is set explicitly. In `automatic` mode this decoder maps the idle
  J to `LS_J` and the first K to `FS_J`, so it never detects a SOP from a cold start.
- I used the `bit` class as the "message" annotation. It carries the packet content; the
  other classes are only SOP, EOP, stuff-bit and reset markers.
- Only DATA0/DATA1 packets are sent (no token packets with CRC5 and no handshakes). The
  signalling layer does not distinguish packet types.
