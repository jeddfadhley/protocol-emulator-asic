# AUD branch trace receiver

**Claimed grade — pass.** Engine 0 runs `trace.pasm`, 63 assembled instructions
in one page (PC 0 through 62). Engines 1 and 2 are unused. The host reads
the literal bit count and joins two 16-bit words into the destination. It
keeps no address history and does no signal or command decoding.

## Receiver

All signals stay inputs. IN_BASE 8 puts AUDATA in bits 0–3 and AUDCK at
relative pin 7. JMP_PIN 0 selects AUDSYNC#. Every nibble has its own
rising-edge wait. At a command boundary the engine saves the bus, checks
that AUDSYNC# is high and dispatches on four bits with `out pc, 4`.
Word 3 loops for idle and words 8–11 select the four widths. The host
checks those label locations when it assembles the program.

I assumed a valid stream as specified in TASK.md. The command determines
exactly how many data cycles follow, so I count them and return to the
command wait immediately after the last one. This handles a command on
the very next edge. I don't check for malformed or truncated branches.

Right-shifting IN puts the earliest nibble in the low bits after 16 bits
have entered. For B = 4 or 8, OSR shifts off the obsolete low B bits of
the previous low word X. Feeding the remaining 16 − B bits into ISR
completes the new low word. B = 16 replaces X outright. CRC, with CRC
processing disabled, holds the upper word and changes only on B = 32.
The first branch supplies both halves. Y is 4 at each command boundary,
so the shortest path can emit the width without a SET.

Each branch pushes B, low word, high word. RX DMA 0 has room for 48 words
(16 branches). No other RAM user runs during capture. A word can drain
the clock after its push, so the four-word FIFO never fills. The host
waits for playback plus 16 clocks of margin, sets RAM_ADDR once and reads
three words per message. This costs at most 48 reads and one write during
receive, independent of the gaps or host speed.

## Timing argument

CLKDIV is zero. Measure offsets from the tick when `wait 1 edge 7` completes.
The two-clock input synchronizer applies equally to clock, data and sync.
The bus is sampled at +1 and command sync at +2. Including asynchronous
phase these correspond to 20–40 ns and 40–60 ns after the physical rise,
inside the guaranteed 76 ns hold time.

| Cycle just received | First evaluation of next rising-edge wait |
| --- | --- |
| Idle | +5 |
| Any command | +8 |
| Nonfinal payload nibble | +3 to +6 |
| Final payload nibble, any width | +8 |

For example, after the four-bit payload the seven ticks are IN, OUT, IN,
MOV, PUSH, MOV, PUSH. Free wrap gets back to WAIT at +8. Even allowing
opposite jitter on successive edges, rises are at least 196 − 4 = 192 ns
apart, hence at least nine sampled clocks apart. High time is at most
0.60 × 204 + 4 = 126.4 ns, at most seven sampled clocks. The next WAIT
therefore observes low by +8 and is armed before the earliest rise at +9.
The same argument applies afresh on every cycle.

## Checks

Run `python3 -B stranger/aud/check.py` from the repository root. It
generates the signal in picoseconds, rounds each transition up to the
first chip sample that can see it, and calls `stranger/kit/run_receive.py`.
The runner checks exact list equality, order, host limits and listen-only
operation. All 134 model cases passed, 96 normal and 38 with `--slow 220`.

- 54 cases used periods 196, 200 and 204 ns, alternating ±2 ns rising-edge
  jitter, 40%, 60% or alternating duty, and early, late or skewed data.
  These included 16-branch bursts with zero gaps, repeated addresses, odd
  addresses, zero, all ones, 15 consecutive four-bit updates, and full
  32-bit updates with maximum idle counts. Each ran at both host speeds.
- 60 seeded cases varied the period across 196–204 ns, phase, edge jitter,
  duty per cycle, separate sync and data delays, addresses and trace lengths
  of 10–16 branches. Half used zero gaps. The rest randomized idle counts.
- 20 cases swept the initial phase in 1 ns steps at 196 ns, 60% duty,
  zero jitter and 40 ns data delay, with no gaps. Each interval between
  rising edges took nine chip clocks in four phases and ten in the rest.
  The width sequence covers every ordered width pair except 32 to 32,
  which the fixed tests cover.

I constrained the generated fall times to the stated duty range and
limited each change delay to both 40 ns and the remaining time before the
36 ns setup window. This respects the stability guarantees even when
independent edge jitter would otherwise shorten the window.

The retained last case can be replayed with
`python3 -B stranger/kit/run_receive.py aud stranger/aud/signal.txt stranger/aud/messages.json --slow 220`.
It returned 16 of 16 in order, 48 reads and one write, with rules OK.
I tested the reference model only. The slow option approximates SPI latency.
I did not run RTL or the hidden judge.

## Manual feedback and decisions

- ISA §3, “WAIT sources”, requires seeing low during the same WAIT. The
  hard part was fitting that observation before a nine-clock turnaround.
  I counted the first evaluation of the next WAIT on every path, including
  the last counter decrement, and used free wrap per §2.1.
- ISA §2.4 explicitly describes narrow OUT zero extension for X, Y and ISR.
  §3, “Instruction encoding”, says OUT PC uses six bits. I was unsure
  whether a four-bit OUT PC cleared the other two. I checked the OUT
  implementation in `sw/pemu/model.py` and confirmed it masks to the
  requested width before taking the PC bits. This keeps SPI inputs out
  of the dispatch index.
- “Host side” in the programming guide shows register writes but does
  not define the receive runner's time origin. TASK.md could be read as
  excluding the 2,000 lead clocks from the length. I used the supplied
  `info["clocks"]` directly because `stranger/kit/rxcommon.py` includes
  the lead in that value.
