# DRAFT, exploratory: the header class and what its verdict rests on

Not published and not a counted result. This is the text
[timing-soundness.md](timing-soundness.md) would need if the timing tool's
`--same` option were ever used for a claim. The published page does not
cover the option: it says OSR contents are always data, and defines data as
every TX word.

## The claim

Run one engine twice with the same program, configuration and environment,
as on the published page. Some **header** bits of the host's words are also
the same in both runs. If the tool does not flag the program, the rest of
the data cannot move a pin write, a flag, a FIFO access or a MAC command to
another tick.

The header is declared by hand, per program. `--same 0:7` means: in every TX
word that the instruction at program word 0 takes, the first 7 bits to leave
the OSR are equal. `--same 0=31` means the word is always 31.

Which words are these in the host's stream? Take the first run. H is the set
of stream positions whose word a declared instruction takes. The two streams
must agree on the declared bits at every position in H. No bit at any other
position is constrained. H depends on the headers, not on the payload: that
is part of what the argument shows.

This is weaker than the main claim. **Two runs with different headers can
differ on every edge.** The tool says nothing about them. The two classes
must never be added into one count.

## What changes in the argument

The published argument is an induction on ticks. While no flag is raised,
both copies have taken the same number of TX words, on the same ticks. Four
points need new text.

1. **Positions line up.** A blocking read is a wait. The tool flags the
   program unless both copies reach it at the same instruction on the same
   tick. So both take word k of their streams at the same instruction, and a
   header word in one copy is the same header word in the other. `pull
   noblock` is refused as a declared instruction, because on an empty FIFO
   it reads X and takes no word.
2. **OSR is no longer always data.** The state has one more number, eq: how
   many of the next bits to leave the OSR are header bits. A declared read
   sets it. `out` of n bits lowers it by n. Any other load of the OSR sets it
   to 0. A register loaded by `out` is equal in both copies only if all n
   bits were header bits. `mov x, osr` reads the whole OSR, so it counts as
   equal only if every bit left in it is a header bit (zeros shift in behind
   them). This needs the OSR bit count, which the option always tracks.
3. **Copies that differ.** After a data decision, one copy may shift the OSR
   and the other not. Equal header words then give different bits. So eq is 0
   from the tick the copies first differ until they merge, and for the rest
   of that word after a merge. Values loaded before the split keep the entries
   of the published argument. A value loaded from a header during the split
   has no known relation, so it blocks a merge.
4. **The empty claim.** If every word the program can take is held equal in
   full, the tool flags it. This is only the extreme case. A header that
   covers most of a message passes, so each declaration needs a person to
   judge it.

`~`, `::`, adds and copies of an equal value are equal, as for a host-set X.
The CRC, the ISR after `out isr` or `in`, and `out pc` stay data, which is
stricter than needed.

## Theorem P

[Theorem P](verification.md#2-the-timing-guarantee-step-by-step) asks that
every branch and wait read equal values in both chips. It does not ask why
they are equal. So it covers a program of this class if no decision in it
reads data, given the header. The tool reports that for all seven accepted
programs. But here the premise rests on the tool alone:

- The independent check (`oblivious.py`) ignores order and treats the OSR as
  tainted everywhere. It rejects all seven. A second, order-aware check would
  have to be written.
- The proof for all programs at once uses the same per-instruction rule, in
  which `out x` always taints X. It covers none of the seven, and the result
  that binds the tool to that rule says nothing about `--same`.

## Per-program proof

`pemu.certify --same` adds one assumption to the unchanged two-chip harness:
on the clock where chip A takes a TX word at a declared instruction, the two
FIFO heads agree on the declared bits. It restricts the host's data. It says
nothing about the program's decisions. The added helpers (the OSR's header
bits agree, the OSR count is one the tool can reach) are asserted, so the
solver proves them. A proof does not rest on points 1 to 4, only on the
assumption being the right statement of "same header".

## What is assumed, not shown

- **The host does not react.** Both runs push every word on the same clocks.
  A debugger that reads an SWD ACK and then picks the next command breaks
  this, as does a 1-Wire host that acts on a byte it read.
- **The declaration is right.** Nothing checks that the bits held equal are
  what a reader would call the header.
- **Other limits** are those of the published page.
