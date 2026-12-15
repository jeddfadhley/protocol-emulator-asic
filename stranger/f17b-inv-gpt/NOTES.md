# NOTCH transmitter

**Claimed grade — pass** for all addresses 0–15 and lengths 0–15.
`notch.pasm` assembles to **59 instructions** on engine 0, words 0–58.
No other engine runs.

## Host and firmware

I treated N as a message value because TASK.md defines it as the list
length and sends it as a field. The host writes N, the address, and each
unmodified byte as separate words in packet RAM. Including RAM_ADDR and
the DMA command, this costs N + 4 writes against a limit of N + 5.
The host waits for one RX acknowledgement per message. There is no
finish hook. The firmware controls even the minimum gap.

The engine packs address and N into the first byte, left aligns each
byte and takes four MSB-first pairs using `out x, 2`. Y counts bytes
remaining. When `jmp y--` falls through at zero, Y becomes 0xffff and
the next byte is CHECK. That negative value identifies the last byte.

I used the CRC register as ordinary storage with automatic updates off.
The additions form 2x, 3x, 6x, 7x, then add the symbol and one. Keeping
16 bits preserves the required low eight bits at every step. Shifting
the result left by eight discards the high bits. Once the check byte is
in OSR, further updates to the accumulator have no effect on transmission.

## Timing

I chose nominal 10 µs slots. With CLKDIV 4, each tick is five clocks.
SET writes both outputs. A loopback read of MARK selects 00 or 11 at
each data slot boundary, changing only FRAME since the lines were
opposite. MOV addresses MARK alone. Four conditional inversions at
ticks 20, 40, 60 and 80 give one edge per symbol. Cancelled MOVs keep
their delays. Both FRAME polarities reach OUT at tick 2, and all paths
to another slot reach the FRAME decision at tick 99.

The last slot ends at tick 100 with both outputs low. The engine waits
another 500 ticks (50 µs) before acknowledging. Waiting on the host can
extend idle time. The entire message is in RAM before DMA starts, with
no competing RAM accesses during transmission. DMA has thousands of
clocks per subsequent byte to refill the four-word FIFO.

## Waveform checks

Run `python3 -B stranger/f17b/check.py` from the repository root. It runs
`stranger/kit/run_tx.py` with the default tail and host limits. It reads
the levels at setup return, separates FRAME and MARK edges, splits on
long low runs, and consumes exactly one MARK edge in each data slot.
It checks the integer windows in TASK.md and additionally requires every
slot to last 500 clocks with the MARK offset exactly 100, 200, 300 or
400 clocks. It checks gaps, final idle, field counts and CHECK, then
compares the decoded messages with the input in order.

| Batch | Messages | Data slots including CHECK | Shortest gap (clocks) | Total clocks |
| --- | ---: | ---: | ---: | ---: |
| Maximum length | 16 | 1088 | 2570 | 693196 |
| Lengths 0–15 | 16 | 608 | 2555 | 453082 |
| Empty data | 16 | 128 | 2555 | 212956 |

All passed, including the host rule. Together they cover every address,
length and byte value. I also compared all 14 FRAME and 12 MARK edge
times in the worked example relative to the first rise. They matched
exactly. In a separate ModelBench run with reads and writes padded to
220 clocks each, eight messages including repeated, empty and full
messages decoded correctly. This tested slower host access on the model.
I did not run RTL.

## Manual observations and decisions

- The hardest part was keeping byte changes and the CHECK transition
  on the same schedule. ISA §2.4 and §3 (JMP conditions and MOV
  destinations) together explain that the OSR threshold works with
  autopull disabled and `mov osr, isr` resets the count. I chose an
  eight-bit threshold with explicit pulls to avoid pulling past CHECK.
- ISA §1 (Loopback mode), §2.5 (skip) and §3 (Pin writes) supplied
  the timing and pin semantics I needed. I chose loopback to read the
  driven MARK level directly and keep the two output paths balanced.
- The programming guide's “Host side” shows register sequences but
  lacks an async example of DMA followed by a completion read. I used
  `sw/pemu/hostapi.py` for the helper signatures and ISA §3a for the
  short DMA command. I waited for a firmware PUSH because DMA can
  finish filling the FIFO while symbols are still being sent.
