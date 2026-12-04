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
   `sw/programs/`, the assembler and reference model (`sw/pemu/`), the test
   harness in this directory, and the sigrok decoder for its protocol. It
   may not change any of them, or the chip.
3. **The task:** write PEMU firmware that drives the protocol's sending side
   (the controller or transmitter) with test messages chosen by the
   harness. If the protocol needs replies from the other side, the agent
   writes that stimulus too, and it is published with the result.
4. **The judge:** the program runs on the reference model, which matches the
   chip's RTL on every clock. The pin trace goes, unmodified, to the
   **sigrok decoder** (sigrok-cli 0.7.2 / libsigrokdecode 0.5.3, as
   packaged by Homebrew). It **passes** if the decoder reports the test
   messages exactly, with no errors. The designers' own code takes no part
   in the verdict.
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

## Results

Not drawn yet.
