# f09a NINEPAIR sender: notes

## Claimed grade: **pass**

The host passes only the message's values: the bit count n (one word),
then the bits packed MSB first into ceil(n/16) words. The last word's
unused low bits are zero, but the firmware never reads them. The firmware
does everything the spec lists:
- the pad count p and the pad bits;
- the 3-bit groups;
- the A/B check, including the final v = p step;
- the MARKER, C1 and C2 pairs;
- the 9-symbol run coding;
- all the run timing;
- the closing run (S/M/L from p);
- the gap before every frame (1,043 samples of idle).

Host writes per message: 1 + ceil(n/16). The limit is ceil(n/8) + 4, for
example 9 of 19 at n = 120 and 2 of 5 at n = 1. The host reads STATUS only
to wait for FIFO space. `finish()` only reads, until the engine is back
waiting at `pull`.

## Programs

- `ninepair_tx.pasm` (engine 0, CLKDIV 0, one tick = one 20 ns sample).
  - The program is 126 words. 115 of them are instructions: 112 source
    instructions, 3 of which are `ljmp` and take two words each.
  - The other 11 words are `nop` padding that never runs. It makes the
    symbol table start at word 64, so `mov pc, isr` with ISR = v (0..8)
    lands on it. Word 0 must hold the start code, because restart sets
    PC = 0.
  - `handin.py` checks that the table is at word 64.

How the program works:
- **Run timing.** Each run is counted in ticks from its `set pins` to the
  next one.
  - The high run of a pair is 3 + 25a + 47 ticks. Each table entry jumps
    into a chain of `nop [24]` delays at the entry point for a.
  - The low run is the b-specific tail of that chain, then exactly 24
    ticks on every path from `DISP` to the next `set pins, 1`. The paths
    are next data group, C1, C2 and closing run. Each is padded to 24
    ticks with delays or with `skip`-cancelled instructions.
- **Registers.**
  - Y counts the payload bits not yet taken. Before each bit,
    `jmp !y` chooses between a real bit (`out x,1; in x,1`) and a pad bit
    (`in null,1`), and both paths take the same time.
  - A and B are the two halves of the CRC register (V and H, with
    `mov crc, crc swap`). The CRC unit is never stepped. They are kept
    mod 2^16 and reduced mod 8 with `in x, 3`.
- **Flags.**
  - 0 and 1 record p.
  - 2, 3 and 4 record the frame phase: data done, C1 sent, C2 sent.

## How I checked the waveform

`check.py` is my own strict receiver, written from TASK.md's "Receiver,
exactly" steps 1 to 6: the windows, odd K ≥ 9, g ≤ 40, the marker rules,
the check, the pad bits and cut-off. It also counts every run length seen
inside frames. It runs `stranger/kit/run_tx.py ... --trace`, decodes
uio[0] from the clock `setup()` returned, and compares the result with the
messages sent. The host-word rule is also reported OK.

What I ran:
- About 40 random seeds of 16 messages, n from 1 to 120, with random,
  all-0 and all-1 messages.
- A fixed list: n = 1, 2, 3, 4, 15, 16, 17, 48, 49, 50, 118, 119, 120.
- A worst-case set: 120 zeros back to back (the fastest word use),
  messages of 1 bit, and 120 ones.

Results:
- All runs passed. Inside frames the only run lengths are exactly 50, 75
  and 100 samples.
- The gaps are 1,043 samples. The capture starts at 0.
- The spec's example "1011" gives exactly the runs
  L L | M L | M M | M M | M M | L (100,100,75,100,75,75,…,100).

Slower host: `slowhost.py` stretches every host access to K clocks, to
stand in for the RTL's SPI accesses of about 220 clocks. All tests pass at
K = 220, 300, 350 and 450, including the worst-case set.

An earlier host version read STATUS before every push. It starved the
FIFO at K = 350 on a 117-zero message. The host now reads STATUS only when
the free slots it last saw are used up. The firmware also waits 1,024
ticks after taking the header before the marker starts, so the FIFO fills
first.

## Manual: hard, missing or unclear

- **isa.md "Program memory and pages".** The assembler has no `.org`. To
  put a table at a fixed address you pad with `nop`s by hand. It is also
  not stated directly that `mov pc` is relative to ORIGIN and the current
  page. I read it from "the low 6 bits of `out pc`/`mov pc` select a word
  in the page".
- **isa.md 2.5 and "JMP conditions".** `skip` cancels only one
  instruction. An `ljmp` (`page` + `jmp`) after a `skip` is therefore
  unsafe: the `page` is cancelled and the `jmp` still runs, inside the
  current page. The manual implies this but does not warn about it. I used
  a one-word `jmp` to a trampoline that holds the `ljmp`.
- **No `y == 0` condition for `skip`.** Only `jmp !y` exists, so padding
  needs balanced two-way branches.
- **Not stated in the manual:** whether `set pins` and side-set change the
  pad at the same point in the tick. I used only `set pins`, so every edge
  has the same offset.
- **Unsure: the RTL's real host-access cost and pattern.** The model bench
  read is 3 clocks. I assumed about 220 clocks per access, as TASK.md says,
  and tested up to 450.
- **Decided: the length word.** n is sent as its own word. I count it as a
  message value, not framing, since the spec's message is the bit string
  and n is its length.
