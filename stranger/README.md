# The stranger test

**Question:** can someone who has never seen PEMU make it speak a protocol
nobody chose, using only the manual? Earlier generality tests (in
[docs/new-protocols.md](../docs/new-protocols.md)) were done by the people
who designed the chip, and judged by device models they also wrote. This one
removes both.

These rules were committed **before** the protocols were drawn. They will not
change after the draw; anything we learn goes in the results, not here.

## The draw

- **Pool** ([pool.txt](pool.txt)): every protocol decoder in sigrok, the
  open-source logic-analyser project, that reads logic signals directly,
  minus the ones PEMU already speaks, measurement tools, CPU buses and
  buses with more than 16 signals. 38 protocols.
- **Randomness:** round 34613812 of the drand "quicknet" public beacon
  (League of Entropy), published at 2026-12-07 12:00:00 UTC. Nobody can
  know or influence it in advance.
- **Method** ([draw.py](draw.py)): 10 protocols drawn without replacement
  with SHA-256 of the beacon value. Anyone can rerun it.

## The rules

1. **The strangers.** Each protocol goes to a fresh AI agent (Claude) with
   no memory of this project and no human help during the attempt.
2. **What it may read:** [docs/isa.md](../docs/isa.md),
   [docs/programming.md](../docs/programming.md), the example programs in
   `sw/programs/`, the assembler and reference model (`sw/pemu/`), the
   judge and the example attempt in this directory, and the sigrok decoder
   for its protocol. It may not change any of them, or the chip.
3. **The task:** write PEMU firmware that drives the protocol's sending side
   (the controller or transmitter), and an `attempt.py` in the format of
   [example_uart/attempt.py](example_uart/attempt.py), which sends messages
   made from the random generator the judge passes in. If the protocol
   needs replies from the other side, the agent writes that stimulus too,
   and it is published with the result.
4. **The judge** ([judge.py](judge.py)): the program runs on the reference
   model, which matches the chip's RTL on every clock. The pin trace goes,
   unmodified, to the **sigrok decoder** for the protocol. It **passes** if
   the decoder shows the test messages exactly, with no warning or error
   annotations. The designers' own code takes no part in the verdict.
5. **Budget:** one agent session per protocol. The agent's whole transcript
   is kept.
6. **Grades:** *pass*; *pass with host help* (the host computes something the
   protocol needs, such as a checksum, and says what); *partial* (some test
   messages decode); or *does not fit* (with the reason: speed, pins,
   memory, or an instruction the chip lacks).
7. **Everything is published:** every grade, failures included, with the
   instruction count and what the agent found hard in the manual.
8. **Afterwards:** passing programs are rerun on the RTL in simulation and
   on the FPGA board. Those results are reported separately.

## Amendment, 2026-12-04 (before the draw)

Rule 4 first named sigrok-cli 0.7.2 as packaged by Homebrew. Homebrew could
not build it on our Mac (a dependency fails to compile). The judge therefore
runs sigrok's decoders, unmodified and from the pinned commit above, through
[`sw/pemu/sigrok.py`](../sw/pemu/sigrok.py). That module implements the
decoder API, following libsigrokdecode's C source. It is checked against
protocols with known content in `sw/pemu/independent.py`. Rules 2 and 3
now name the judge's file format. Nothing else changed, and the draw had
not happened yet.

## Results

Not drawn yet.
