# morse on PEMU

## Result

Claimed grade: **pass**

Judge's last output line (`python3 stranger/judge.py morse`):

    morse: PASS  (163433 clocks, decoder morse)

I also ran the judge with 40 other rng seeds, by replacing `random.Random`
in a throwaway script outside the repo. All 40 passed. I measured every high
and low run in a trace: marks and gaps are exactly 160, 480 or 1120 clocks
(1, 3 and 7 units). The only other runs are the idle gaps between messages.

The second judge (real sigrok-cli) could **not** be run here because
`sigrok-cli` is not installed. `--export` works, and `pemu.sigrok_cli
compare` fails with `FileNotFoundError: 'sigrok-cli'`. The command it would
run is `sigrok-cli -i morse.sr -P morse:data=uo0:timeunit=3.2e-06 -A morse
...`. The word texts contain only `a-z 0-9 / ( = +`. None of these is a `"`,
so the output-line regex in `sigrok_cli.py` should parse them. That result
is untested.

## Firmware

`morse_tx.pasm`, one program on engine 0. It assembles to **176 words**
across 3 pages:

- page 0: 24 instructions of real code, then 40 padding `nop`s that are
  never reached
- page 1: 48 words (20 table entries and 2 handlers), then 16 padding `nop`s
- page 2: 48 words (20 table entries and 2 handlers)

That is 120 instructions that can run. The main loop is 24 instructions.

How it works:

- **Lookup.** The firmware holds the character-to-morse table. The host
  sends one FIFO word per character:
  - bit 0: a word ends after this character
  - bit 1: which table page
  - bits 2-7: the entry's offset in that page

  The firmware jumps into the table with `page n` + `out pc, 6`. Each entry
  is `set x, A` + `jmp handler`. A handler makes X = 2A or 2A+1. The result
  is v = (1 << length) | pattern, with the first element in bit 0 and a
  leading 1 as the sentinel. Two words per entry are needed because `set`
  has only a 5-bit immediate and v needs 6 bits.
- **Sending.** The handler does `ljmp send`, and `mov osr, x` loads the
  pattern. Each element shifts out one bit (`out y, 1`): 1 unit high for a
  dit, 3 for a dah, then 1 unit low. The letter ends when the remaining OSR
  value equals 1 (the sentinel).
- **Gaps.** After a letter, the low time is padded to 3 units, or to
  7 units if the word-end flag (kept in the ISR) is set.
- **Timing.** One unit is 32 ticks, and every path is counted to the tick
  (see the comments in the .pasm). Both page paths and both handlers take
  the same time.
- **Clock.** CLKDIV = 4, so one unit is 160 clocks (3.2 µs). The decoder's
  `timeunit` option is set to exactly that value.
- **Pins.** The output is pin 8 (`uo_out[0]`), which idles low (PIN_OUT
  resets to 0).

## What the host does

- Loads and configures the engine:
  - `set_base` = pin 8, `set_count` = 1, `out_right`
  - CLKDIV = 4
- Converts each character to the address of its table entry. It reads that
  address from the assembled program's `ch_*` labels, much as a UART host
  turns a character into its ASCII code.
- Sets the word-end bit on the last character of each word.
- Pushes the words with `b.send`, then waits for the line to go idle.

The host sends no dits, dahs or timing. There is no host help (no checksum
or anything similar).

The scenario sends 3-5 messages, each a single burst of 1-4 words of 1-7
characters drawn from rng. The expected texts are the words, in order, from
the decoder's `word` annotation class.

## Character set (a decision)

The table has 40 characters, all of which rng can pick:

- the 26 letters
- the 10 digits
- `/ ( = +`

Left out:

- **The 6-element punctuation** (`. , ? - ) : @` and the quote marks). Their
  v needs 7 bits, which would need another doubling handler. Morse can
  still carry text without them.
- **`é`, and the prosigns the decoder prints as words** (UNDERSTOOD, WAIT,
  START, ERROR, EOW). These are not single characters of text.

So this transmitter covers letters, digits and four punctuation marks, not
the whole ITU table. Adding the 6-element signs would take a third handler
per page (X = 4A + b) and room for about 7 more entries, which fit in the
spare page space. I judged it not needed for the protocol test.

## What was hard or unclear in the manual

- **Paging (isa.md §3 "SET destinations", v5 pages).** It took some
  reading to establish two things:
  - whether `out pc` honours a preceding `page n`. It does: the text says
    "If that instruction jumps (JMP, `out pc`, `mov pc`)", and the model
    agrees.
  - that `ORIGIN` applies inside each page.

  programming.md does not say how to lay a program out across pages. The
  assembler has no `.org` or page-align directive, so I padded with `nop`s
  by hand. A `.page`/`.org` directive, or one sentence in programming.md,
  would help.
- **`mov x, x + x`.** The add form (isa.md §2.5) only says "add a source".
  I assumed X itself is a valid source, which makes doubling possible. It
  works in the model.
- **The 5-bit `set` immediate** is the real limit on table design. The
  manual is clear about it, but no example shows a lookup table built with
  computed `out pc` jumps.
- **Unsure decision.** Between messages the line idles for a time that is
  not a whole number of units. The decoder labels that one long low
  "!! … !!" in its `unit` row. That is not a warning/error annotation name,
  and it nudges the adaptive time unit by well under 1%. All seeds passed.
