# Data microscope: where data goes on the signed-off netlist

**At a glance.** Two copies of Chronium's routed gate-level netlist run the
same program, with the same host accesses on the same clocks, but with
different data. For every flip-flop we record whether the two copies ever
held different values, and for every output pin whether an edge landed on a
clock where the other copy could not have written that pin. Over
@PAIRS@ pairs and @CLOCKS@ clocks, no pin edge of the four fixed-timing
programs moved in time. The control `replay`, whose data are durations,
moved @REPLAY_MOVED@ edges.

![Die maps of the 2,430 flip-flops: which ones data reached, for fixed-timing programs and for the controls](figures/data-microscope.svg)

Source: [data-microscope.yaml](../.github/workflows/data-microscope.yaml) run
[@RUN@](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/@RUN@),
on the netlist and DEF of the lock commit's gds run
[48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016)
(commit `05ab685`).

## Results

@TABLE@

Columns. *Flip-flops reached*: flip-flops whose two copies differed on at
least one sampled half clock, in any pair. *Timing state reached*: of those,
the 240 flip-flops of the engines' timing state (below). *Pin edges*: edges
on the engine pins in both copies (SPI MISO, `uo_out[7]`, is left out: it
carries host read data by design). *Same clock in both*: edges that both
copies made on the same half clock. *One copy only*: edges that one copy
made and the other did not; data decided *whether*. *Moved in time*: one-copy
edges where the other copy had no write opportunity for that pin (it could
not have made that edge then, whatever its data). *Unexplained*: edges
where the copy itself had no write opportunity; a self-check of the
method, which must be 0.

What the table shows:

- **uart_tx, spi_master, vga: the timing state is never reached.** Data
  reaches the SPI shift register, FIFOs, OSR/ISR, X and the pin registers,
  but no PC, delay, divider, TIME, timeout or stall flip-flop ever differs.
- **ws2812: the PC differs, the edges do not move.** `jmp !x, zero`
  branches on each data bit, and its two arms both take 5 ticks
  ([ws2812.pasm](../sw/programs/ws2812.pasm)). So engine 0's PC differs
  between the copies (@WS_TIMING@ PC flip-flop), but the divider, delay
  and TIME never do, and every one-copy edge lands on a write opportunity
  of both copies. This is the case the assembler's timing pass accepts and
  the two-copy proof's Theorem 1 premise does not cover (a data decision),
  shown here to keep its pin timing.
- **hdlc_tx: flagged, yet no edge moved.** The timing table flags
  `hdlc_tx` because a stuffed bit moves the end of the frame and the next
  `pull` ([timing-table.md](timing-table.md#hdlc_tx)). Its PC and delay
  counter do differ between the copies. But a stuffed bit takes exactly one
  bit period, so every pin write stays on the 20-tick bit grid that both
  copies share: data changes which bits are sent and how many, not where an
  edge can fall.
- **replay: the control moves edges.** Its data words are the intervals
  between edges, so every one-copy edge is a moved edge. This shows that
  the check sees a timing difference when there is one.

## Method

**The pair.** [test/microscope/tb_pair.v](../test/microscope/tb_pair.v)
instantiates the routed netlist twice on one clock and one reset, with the
PDK's standard-cell models (functional, zero delay) and the SRAM macros'
behavioural models, as the zero-delay gate-level test does.
[test/microscope/pair.py](../test/microscope/pair.py) is the host. It sends
the same SPI frames to both copies on the same clocks: program load,
configuration (CLKDIV, PINMAP, PINCFG, SHIFT, X, Y and the rest), pin and
DMA setup, start. The copies differ only in data, from three sources:

| Source | How it differs | Programs |
|---|---|---|
| TX FIFO words written by the host | MOSI differs during the data bytes of a FIFO write; one write every 400 clocks | uart_tx |
| Packet-RAM words read by DMA | different random words in each copy's packet RAM, placed before reset (the RAM keeps its contents through reset) | spi_master, ws2812, vga (picture and line colours), hdlc_tx, replay |
| Input pins | a new random MISO level per copy every 16 clocks | spi_master |

The host never reads anything it acts on: its pops and flag writes come
on a fixed schedule. So the host access pattern is the same in both copies
whatever the data, which is the proof's assumption too.

**Programs and configurations.** The shipped firmware in
[sw/programs](../sw/programs), configured as the scenarios or the program
headers say: `uart_tx` (CLKDIV 3, X = 7), `spi_master` (CLKDIV 3, autopull
and autopush at 8, the host popping the RX FIFO every 300 clocks),
`ws2812` (CLKDIV 0, autopull at 8), `vga` (`vga_sync` on engine 0 and
`vga_pixels` on engine 1, configured by `pemu.vga.configs()`), `hdlc_tx`
(CLKDIV 0, CRC_OUT, a 6-byte frame by DMA every 2,600 clocks) and `replay`
(CLKDIV 0, intervals of 8 to 200 ticks). Each pair runs @RUNCLK@ clocks
after the start, plus the setup.

**Flip-flops.** [tools/microscope.py](../tools/microscope.py) `gen` reads
every `dfrbpq` cell of the netlist (2,430), takes its name from its Q net
(for all but 14 of them, the RTL register's name), and its position from
the DEF. tb_pair.v compares the two copies' Q of every flip-flop 1 ns after
every clock edge and keeps a sticky "ever differed" bit.

**Timing state.** The registers whose equality the two-copy proof
([formal/ni_timing.v](../formal/ni_timing.v)) asserts: each engine's PC,
delay counter, clock divider and its hit flag, TIME, timeout counter, stall
flag and side-set mask. 240 flip-flops; they are the circles on the map.

**Write opportunities.** A pin can change only on a clock where an engine
evaluates an instruction that writes it (step 3 of
[verification.md, section 2](verification.md#2-the-timing-guarantee-step-by-step),
the set *Opp*). On the netlist the testbench rebuilds *Opp* for each copy:
the evaluation strobe from the engine's flip-flops (enabled, divider hit,
not frozen or restarting, delay counter 0), the instruction word on the
instruction SRAM's output net, and a table of the pins each instruction
word of the loaded program writes (side-set pins on every evaluation,
OUT/SET/MOV pins from `own_groups` in [sw/pemu/timing.py](../sw/pemu/timing.py),
mapped through the engine's configuration). An edge is checked against the
opportunities of the clock before it. The *Unexplained* column checks this
reconstruction: every edge of every run falls on an opportunity of its own
copy.

## Limits

- **Simulation, not proof.** These are @PAIRS@ runs with random data and
  six programs. The proof for every program and all data is on the RTL
  ([verification.md, section 2](verification.md#2-the-timing-guarantee-step-by-step));
  the routed netlist's functional equivalence to the RTL is the gates-eq
  check ([verification.md](verification.md), "Formal: gates equal RTL").
  This experiment shows the same property directly on the netlist and maps
  where data goes.
- **Zero delay.** The cells have no delays here. Edges are compared at
  half-clock resolution; glitches and clock-to-pad delays are not
  modelled.
- **Behavioural SRAMs.** The four SRAM macros are their vendor simulation
  models, not part of the netlist, and are not on the flip-flop map. The
  packet RAM is loaded directly, not over SPI.
- **Opp is a slight superset.** An instruction cancelled by a SKIP still
  counts as an opportunity. A superset can only lower the *Moved* count;
  the `replay` control shows that the check still sees moved edges.
- **Reached means differed once.** A flip-flop that held different values
  on one half clock is counted the same as one that differed throughout.

## Reproduce

```
gh workflow run data-microscope.yaml --ref <branch> [-f seeds=6] [-f clocks=200000]
```

One pair locally (the netlist, DEF and the PDK's cell models from the gds
run's artifacts):

```
python3 tools/microscope.py gen <final/nl/*.nl.v> <final/def/*.def> mon/
cd test/microscope && make NETLIST=<final/nl/*.nl.v> CELLS=<sg13cmos5l_stdcell.v> \
    UDP=<sg13cmos5l_udp.v> MON=../../mon PAIR_PROGRAM=uart_tx PAIR_SEED=1 PAIR_CLOCKS=20000
```
