# SEESAW send

**Claimed grade — pass.** The firmware handles 1–16 bytes, including all
framing, check arithmetic, wire selection and timing.

| Engine | Program | Instruction words |
| --- | --- | ---: |
| 0 | check.pasm | 29 |
| 1 | tx.pasm | 28 |
| 2 | unused | 0 |
| Total | | 57 |

Both programs start at word 0. They fit the separate memories in this run.
They would exceed one stock shared 32-word memory.

## How it works

The host writes the list length and packs consecutive byte values into
16-bit FIFO words, first byte in the low half. This costs
`1 + ceil(n/2)` writes. The length tells both engines when to stop.
For odd lengths the next unconditional pull discards the unused high half.
The host waits for one RX token after the end gap.

Engine 0 sends the length, data and computed check to engine 1 on loopback
pins 8–15. Flag 0 announces each byte and flag 1 acknowledges the copy.
Only pins 0 and 1 carry SEESAW. Auxiliary outputs 8–14 also toggle, which
TASK.md allows. Pin 15 has no output pad but participates in loopback
(isa.md §1).

Engine 0 starts the check at n. For each byte it duplicates the old check
in both halves of ISR. As ISR shifts right, bit 7 visits old bits
7, 0, 1, 2, 3, 4, 5, 6. That is the rotated byte from low bit to high.
After the handoff, the engine can reuse the bus to test bit 7 with
`jmp pin`. It shifts in either the current data bit or its complement,
implementing XOR. Eight iterations leave the new check in the high byte.
With the full ISA I would have used `skip` to select a conditional
inversion. Here both paths use ordinary jumps, moves and shifts.

Engine 1 shifts each byte left in two-bit groups, MSB first. At five
clocks per tick, a pulse is 8 ticks. Each gap takes 12 ticks plus 15 per
unit of the symbol, giving exactly 60, 135, 210 or 285 clocks. The B-to-A
gap reserves five of the twelve ticks for branching and copying the next
byte, with equal delays at mid-byte and before the closing A. The idle
loop alone takes 2560 clocks.

The shortest byte takes 400 clocks. The checksum loop takes 48 clocks
plus setup and handoff, so it can present the next byte well in advance.
Each FIFO payload word covers at least 800 clocks of transmission for
two bytes. A status read and a write take about 440 clocks together over
SPI. The first word is available before the opening pulse, and the FIFO
buffers later words.

## Verification

From the repository root run

```sh
PYTHONPATH=sw python3 -B stranger/f14b/verify.py
```

The script runs `pio_check.py` with `run_tx.py --trace`. It takes the
reported setup and end clocks, masks to A/B and merges changes on other
pins. It checks initial idle, every alternating pulse, every gap at exact
nominal width, and at least 2500 low clocks after each frame including
the last. It groups gaps into bytes, recomputes the check directly from
TASK.md and compares the ordered payloads to the inputs. I also compared
the worked example by hand. Its first rise was at clock 153, its last
rise at 2403 and its last fall at 2443, exactly 2290 clocks overall.

All 56 frames across four kit runs decoded correctly. The host rule and
plain-PIO rule passed in each run.

| Inputs | Frames | Clocks including tail |
| --- | ---: | ---: |
| Every length, including the worked example | 16 | 269768 |
| All 256 byte values in sequence | 16 | 379945 |
| Odd and even lengths of zeros and ones, alternating patterns | 8 | 202925 |
| Maximum-length all-ones messages | 16 | 483145 |

The eight stress cases also passed with model accesses stretched to
204, 220 and 300 clocks. These are bandwidth tests. I have not run the RTL.

## Manual feedback and decisions

- **isa.md §2.4, FIFOs and shift registers** and **§3, MOV destinations
  and ops**. The hardest part was arranging the byte rotation without
  XOR or an extra register. I used the low source bits for IN even when
  shifting right, and relied on MOV to OSR resetting its count so
  `jmp !osre` can detect the midpoint with threshold 8 and autopull off.
  The trace confirmed both readings.
- **programming.md, Test bench**. The call table gives `start(mask)`
  without showing how to request loopback. I used the optional
  `loopback=True` argument from `sw/pemu/hostapi.py`. That section also
  describes a STATUS read before every push, while `send` actually tracks
  known free slots between polls. I sized the transfers for a read and a
  write per word and checked both the manual's 204 clocks per access and
  the task's approximate 220.
- **TASK.md, Signalling** gives a 1500-clock decoding threshold and a
  2500-clock sender minimum. I used the sender minimum for the firmware
  and for checking the traces.
