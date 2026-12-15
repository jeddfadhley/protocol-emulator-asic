# A checked timing verdict for every shipped program: pre-registered rule

Written and pushed (branch `timing-all72`) before the declared run. The harness is
`sw/tests/timing_all72.py`. Results go in `sw/tests/TIMING-ALL72-RESULTS.md` on this
branch, whatever they show. Nothing here changes a public count: the guarantee stays
"17 of the 48 shipped programs that drive pins" (`docs/timing-table.md`). These verdicts
are tested by enumeration on the model, with a bounded set of data values. They are not
proofs, and the results file must say so.

## Question

For each of the 72 shipped programs (73 configurations: `pulse_bits` twice), what can
move its pin edges, and by how much? Each configuration gets one class, predicted here
before the run, and the run checks the prediction on the real program in its real
configuration.

## Units

- 72 `.pasm` files in `sw/programs` (not `proposed/`, not `stranger/`), 73
  configurations as `pemu.timing.shipped_cfgs` lists them (the table as fixed by commit
  `23f0fd3c`, which put `vga_sync`, `vga_scene`, `vga_car` and `usb_ls_hid` in the
  configuration the host loads).
- 25 configurations (24 programs) write no pin. 48 configurations (48 programs) write
  pins: 17 not flagged by the tool, 31 flagged.

## Classes (one per configuration)

| Class | Meaning | How it is checked | Predicted |
|---|---|---|---:|
| N/A | Writes no pin. | Static (the tool's `writes_pins`) and a model run: 16 data values, 2,000 ticks, no OUT or OE write ever. | 25 configurations |
| A, fixed | Data cannot move an edge (the tool's guarantee). | Tool not flagged, then enumeration: the record is the same for every data value. | 17 |
| B, payload-blind | Only the declared control fields (a length, count, mode bit, START/STOP) move edges; payload bits cannot. | Control fields held at the values of the program's own stream, payload enumerated: the record is the same. | 10 |
| C, follows the line | Edges move only with the input line, which the program answers; TX payload cannot move them. | Input line fixed per environment, TX payload enumerated: the record is the same. "Vacuous" where the program takes no TX payload. | 10 (2 of them, USB, marked C?) |
| D, timing is the data | The word is a duration or a drawing; edges follow it. | Descriptive (the envelope is reported). Where the header gives a formula (`edges`, `tone`, `synth`, `replay`), every edge must sit at the formula's tick. | 8 |
| E, bounded | The payload moves edges by at most a declared number of ticks. | The envelope must stay within the declared bound. | 3 |
| Not exercised | The runs did not reach every flagged line and every write site. No verdict. | Coverage gate (below). | 0 predicted; USB possible |

Per-configuration predictions: the tables under "Declarations". The harness holds the
same data (`S` in `timing_all72.py`). If the two disagree, this file wins and the run is
redone.

**No promotion into class A by enumeration.** A flagged program whose record never moves
is reported as such ("flagged, no movement seen"), never as class A. Class A needs the
tool's verdict.

## What is recorded (copied from the timing tool cross-check, not imported)

Per tick of one run: the set of write opportunities (pin value or OE, and whether a
value write is late), decoded from the ISA by the harness itself and checked on every
tick against the model's actual writes (a mismatch is a harness bug and stops the run);
the output changes; with side-set, the PC of the evaluated instruction. Two runs of the
same environment differ in kind 1 (an edge moved), kind 2 (opportunities differ) or kind
3 (side-set instruction differs), exactly as in `TIMING-TOOL-CROSSCHECK.md`.

**Envelope (bounded-jitter measure).** For an event sequence of one run (default: the
ticks on which the engine evaluates an instruction; for `ws2812_bridge` and `hdlc_tx`:
the changes of the side-set pin, see their bounds), take the k-th event's tick in every
data run of one environment. Δ(k) = latest - earliest. This is linear in the number of
runs. A run with a different event count is compared on the common prefix, and the
minimum and maximum counts are reported. Δ(k) = 0 for every k is the A/B/C condition at
event level; the record comparison above is the pass/fail test for A, B and C. For class
E the declared bound B(t, env) must hold for every k, where t is the earliest tick of
the k-th event (from the start of the window). The envelope is also reported for B, C
and D (no pass/fail).

## Programs, configurations and environments

**Engine state at the start.** For each program with a declared source (a model scenario
or test, listed per program below), the harness runs the source on the full model
(`Core`) with hooks and records, from the first tick after the program is set up on its
engine: the engine's registers (pin map, SHIFT, thresholds, CRC polynomial, TIMEOUT, X,
Y, CRC as the host set them), the packet RAM and the MAC (if the engine owns it), the pin
levels and directions, and per engine tick the pin view the engine saw (after the line
decoder), the flag changes made by others, the TX words that arrived and the RX words the
host or DMA took. Four class A programs have no source; their configuration comes from
the header or loader module (cited in the harness): `reflex`, `irda_tx_min`,
`uart_tx_min`, and `dac` (its test). The program run is always the **shipped** program
(`pemu.timing.load_shipped`), placed at the recorded origin; a source that loaded a
different build is reported as "variant".

**Environments, per configuration (fixed across the data runs of that environment):**

- E0 (no feedback), E1 (push-pull: a pin the engine can write reads its own output 2
  ticks late at CLKDIV 0, 1 tick otherwise), E2 (open drain: a pin is low while the
  engine drives OE with OUT 0; a released pin reads the outside level, a rise after 3
  ticks). 2 seeds each: 6 random environments. Outside levels toggle at random (2% per
  pin per tick in seed 0, 0.2% in seed 1, so that long lows reach the wait timeouts), up to 40 random flag set/clear events, TX words arrive at a fixed period
  (1, 3, 7, 20 or 60 ticks), the host takes RX words at a fixed period.
- Classes B, C, D, E also get up to 2 **trace environments** (T0, T1): the recorded run
  of the program's own sources, replayed open loop: the same pin view, flag changes and
  TX arrival ticks; pins the engine can write read back its own output as in E1. Open
  loop is the claim's own assumption (the outside world does not react to the data).
- A TX word that arrives while the FIFO is full waits and enters at the first tick with
  room (the same rule in every run).
- **Environment pins.** Class A: as the tool's claim: pins a wait reads, and JMP_PIN only
  under `wake pin`; every other input pin is data (4 level patterns, one for the first
  half of the window and another for the second). Classes B to E: every input pin is
  environment. The data is the TX payload only. This is weaker than the tool's claim and
  the results say so.

**Window.** 8,000 engine ticks (one per evaluated or delayed tick, CLKDIV not modelled).
50,000 for the slow-framed programs `onewire`, `dali`, `dht22`, `lin`, `ps2_host`,
`usb_ls_dev`, `usb_ls_hid`. A trace environment runs for the length of the recorded
segment if shorter (reported).

## Data

- Class A: every TX bit is data. Data value d: 216 structured streams (the first three
  words each from {0x0000, 0xFFFF, 0x5555, 0xAAAA, 0x0001, 0x8000}, later words from the
  same set by a fixed rule) × 4 data-pin level patterns, plus 128 seeded random streams
  (each with a pin pattern): 992 runs per environment.
- Classes B to E: the program's own TX stream (from its first trace, cyclic), with the
  payload bits (H) replaced: H word j of data value d takes the same structured value as
  above for d < 216, and a seeded random value for 64 more: 280 runs per environment.
  Control fields (L) keep the stream's values. `usb_ls_tx` replaces states, not bits
  (see its row).
- Seeds: declared run 20261213. Development seed 7 (below).

## Declarations: control-field / payload splits (all 31 flagged programs)

Rule for writing these: the split comes from the program's header (the TX word format it
states) and nowhere else. A field is L (control) only if the header says it is a length,
count, mode, framing or end marker. Everything else in a word, including unused bits, is
H. Each L field is one the tool's flag list reads (cited: the flagged line). The split was
written before any run of the program in the harness, and is not to be changed after the
declared run starts.

### Class B (10)

| Program | Sources | L (control) | H (payload) | Header text that justifies it; flagged line that reads L |
|---|---|---|---|---|
| `eth_tx` | `eth_tx`, `eth_loopback` | word 0 of a frame (bits - 1) | the bit words | "word 0 = number of bits - 1, then the bits"; line 27 `jmp y--, bit` counts it |
| `eth_tx_fcs` | `eth_tx_fcs`, `eth_loopback_fcs` | word 2 (bits - 1) | CRC presets V, H (words 0, 1) and the bit words | "Image: CRC preset V, CRC preset H, number of bits - 1, then the bits"; the presets only set the FCS bits' values; line 41 `jmp y--, more` counts the bits |
| `jtag` | `jtag`, `jtag_edge` | command word (n - 1) | the TMS/TDI pair words | "A command word is n - 1 ..., followed by ceil(n / 8) data words"; line 40 `jmp x--, cycle` |
| `mdio` | `mdio`, `mdio_absent` | header bits [15:13] (start, opcode high bit: read if header >= 0x6000) | header [12:0], the write data word | "Header words of 0x6000 or more (opcode 1x) are reads"; line 41 `skip x<y` (Y = 0x6000) depends on [15:13] only |
| `swd` | `swd`, `swd_errors` | command [5:0] n - 1, [6] read | command [15:7] (unused), the write data words | "A command word is [5:0] n - 1, [6] 1 = read"; lines 33 `jmp !y, write`, 37/44 `jmp x--` |
| `qspi_read` | `qspi`, `qspi_too_slow` | n1 - 1, nd - 1, nq - 1 | the command/address words | "Host words: n1 - 1, n1 / 16 words of command and address, nd - 1, nq - 1"; lines 27, 33, 36 count them |
| `onewire` | `onewire`, `onewire_absent` | [0] RESET | [8:1] ~data, [15:9] | "[0] RESET first ... [8:1] ~data"; line 27 `jmp !x, byte` |
| `usb_ls_tx` | `usb_ls_tx`, `usb_loopback` | the end-of-packet state (3) and its position | every J/K/SE0 state, replaced by a state from {0, 1, 2} | "8 states, 2 bits each ... 3 = end of packet (release the bus)"; line 17 `jmp x!=y, drive` (Y = 3) |
| `i2c_master` | `i2c`, `i2c_timeout` | [15] START, [5] STOP | [14:7] ~data, [6] ~ack, [4:0] | "[15] START ..., [14:7] ~data, [6] ~ack, [5] STOP afterwards"; lines 21 `jmp x--, start_cond`, 37 `jmp !x, next` |
| `smbus_pec` | `smbus_pec`, `smbus_pec_errors` | as `i2c_master` | as `i2c_master` (the PEC byte is payload) | "TX words as i2c_master"; lines 26, 48, 56 |

### Class C (10, two marked C?)

| Program | Sources | L | H | Justification |
|---|---|---|---|---|
| `can_rx` | `can_rx`, `can_rx_bad_crc` | - | all TX bits | The header lists no TX words: the program "never shifts real data through the OSR". Vacuous if no TX word is taken. Edges (the ACK) follow the received frame. |
| `can_rx_line` | `can_rx_line`, `can_rx_line_bad_crc` | - | all TX bits | As `can_rx` (no TX words in the header). Vacuous. |
| `can_tx` | `can_tx`, `can_arbitration` | word 0 (bits - 1); the monitor bit of each pair | the level bit of each pair | "Words: the number of bits - 1, then 2 bits per CAN bit: [level, monitor]. Monitor = 1 on recessive bits where reading dominant means another node won": the monitor bit decides whether the engine stops driving (a mode), the level is the frame's content. Also B: L moves edges by design. Lines 40, 44, 49, 56. |
| `dali` | `dali`, `dali_broken_answer` | - | all (one forward frame per word: address, command) | "Each TX word sends one forward frame: [15:8] address, [7:0] command"; the backward frame is the line. |
| `dht22` | `dht22`, `dht22_absent` | - | all ("any word to start a reading") | Edges follow the sensor's pulses (TIME). |
| `lin` | `lin`, `lin_bad_headers` | [8] last byte | [7:0] ~byte, [15:9] | "[7:0] = ~byte, [8] = 1 on the last byte"; line 79 `jmp !x, send`. The header (break, sync, PID) is the line. |
| `ps2_host` | `ps2`, `ps2_busy` | [15:9] (stop bit, marker) | [8:0] ~(byte, parity) | "write ~(byte \| parity << 8 \| 1 << 9) & 0x3FF \| 0x8000"; the device's clock is the line. |
| `spi_device` | `spi_device`, `spi_device_abort` | - | all (MISO byte in [15:8]) | "Each byte sent on MISO comes from the TX FIFO"; CS_N and SCK are the line. |
| `usb_ls_dev` (C?) | `usb_device_enum`, `usb_device_robust` | a staged packet's SYNC \| PID word and its bit-length word | the payload byte words | `pemu/usbdev.py` `staged_words`: [0x80 \| pid << 8, 8 * len, payload]; host tokens are the line (via the line decoder). |
| `usb_ls_hid` (C?) | `usb_hid_keyboard` | as `usb_ls_dev` | as `usb_ls_dev` | As `usb_ls_dev` ("receive, turnaround and transmit are the same code"). |

### Class D (8)

All TX bits are data (the word is the timing). `vga_car` also reads car records from the
packet RAM through the MAC; they are kept as recorded (the TX stream is enumerated).
Sources: `drums`, `edges`: `band.play` (Gut Genug, 400 ms); `replay`: `replay`,
`replay_min_gap`; `replay_ir`: `replay_ir`; `synth`: `midi_synth`; `tone`: `music_box`,
`music_three_voices`; `vga_car`, `vga_scene`: the synthwave design (`designs/synthwave.json`).

**Formula checks (C5)**, 48 words each, on a quiet line with words always available:
`tone` (flag 0 set once): consecutive speaker edges (Δ between edges 2..6) = X + 4,
X = [11:0] ("Each half of the wave lasts exactly (value + 4) ticks"). `synth`: = (M + 1)
(X + 3) + 3 (header). `edges`: the ticks between consecutive `out pins` writes = X + 3 of
the earlier word. `replay`: the output pin's changes are exactly I apart for words 2 on,
I drawn from 6.. ("Each edge costs 6 ticks of loop plus a countdown of I - 6").

### Class E (3): declared bounds

| Program | Sources | Event | Bound B(t) (t = earliest tick of the event, from the window's start) | Justification |
|---|---|---|---|---|
| `ws2812_bridge` | `dmx_bridge.case_on` (seed 7, 4 frames) | changes of the data (side-set) pin | t / 10 + 3 | "a 0 = 3 ticks high + 7 low, a 1 = 6 high + 5 low": a cell is at least 10 ticks, so at most t / 10 cells precede, each 1 adds 1 tick; within a cell the fall moves by 3. |
| `hdlc_tx` | `hdlc_tx`, `hdlc_loopback` | changes of the clock (side-set) pin | 20 × (t / 100) + 20, and every displacement a multiple of 20 (reported) | "One bit is 20 ticks ... Stuff bits ... keep the same period"; at most one stuffed 0 per five payload bits; +20 for the frame boundary. |
| `i2c_stream` | `test_i2c_stream.scenario`, `spec_audit.i2c_stream_run` (Fm, stretch 3) | evaluated instruction ticks | (r + 2) × (t / 11 + 1), r = 3 in E2, 0 otherwise | Header: "the wait ends later for a clock symbol when the rise plus 2 clocks is longer than a tick"; one SCL wait per 11-tick symbol. |

(Divisions round down.)

## Coverage gate

Every flagged line and every write site in the tool's table (the tool's own
`analyse(prog, shipped cfg)`: `flags` and `sites`) must execute in at least one run of
that configuration. Otherwise the verdict is "not exercised", with the uncovered lines
listed, and with the class result on the code reached shown in brackets (not counted).

## Verdicts and counterexample rule

A counterexample is published as found (program, environment, two data values, first
tick), then:

- **C1** (class A): any kind 1-3 difference. A tool hole on a shipped program: the program
  leaves the 17 and the public count drops (a separate owner-approved change). Any tool
  fix needs its own rule.
- **C2** (class B or C): the payload moves the record with the control fields and input
  line fixed. The program is re-labelled E with its measured envelope: its declared split
  was wrong.
- **C3** (class E): Δ(k) above the declared bound. The program keeps class E with the
  measured bound, and the miss is reported.
- **C4** (N/A): the model sees a no-pin program write OUT or OE. A tool bug.
- **C5** (class D with a formula): an edge off the formula's tick. A firmware or header
  mismatch, reported against the header.
- A harness decoder assertion is a harness bug: fix, then rerun that program only.
- So is a harness crash, or a declared source that records no segment for its program
  (the run log shows it). The fix and the rerun are listed in the results file; the
  declarations above (classes, splits, bounds, data, environments) do not change.
- Reported, not pass/fail: flagged programs whose records never move.

## Positive controls (must see movement; run before the count is read)

1. `i2c_stream` in E2: Δ > 0 (the known effect, `test_tx_data_moves_symbols_through_scl`).
2. `ws2812_bridge` (trace environment): edge Δ > 0.
3. `eth_tx` with its bit count treated as payload: a kind 1-3 difference.
4. The `sw/tests/timing_ce` counterexamples (29 or more; `r10_lc` and `r8_t1b` skipped
   as in the cross-check): the runner sees the data move something in each.

If a control is not seen, the harness is wrong: fix it and rerun everything.

## Table soundness (separate)

Not run by this harness (it would use tool code). Already covered by
`timing.cross_check` in `docs/timing-table.md` (0 mismatches).

## Development

The harness was developed only on seed 7 and the programs `uart_tx` (A), `eth_tx` (B),
`spi_device` (C), `tone` (D), `ws2812_bridge` and `i2c_stream` (E), `uart_rx` (N/A), on
the Mac. Their declared-run verdicts are marked "dev program". No other shipped program
was run in the harness (nor recorded) before this file was pushed.

Dev results (seed 7; not counted, reported again in the results file): `uart_tx` A (5,952
runs, 374 s), `eth_tx` B (2,240 runs, 215 s), `spi_device` C (140 s), `tone` D with the
formula check 48/48 (320 s), `ws2812_bridge` E, largest edge shift 44 ticks, within the bound
(245 s), `i2c_stream` E, largest shift 205 ticks in E2, within the bound (192 s), `uart_rx`
N/A. Positive controls 1-3 seen.

Changes made during development, before this file was pushed: (1) `i2c_stream` first came
out "not exercised" (its bus-error trap was never reached: the random line never stayed low
for TIMEOUT), so seed 1 of each random environment now toggles at 0.2% per tick instead of
2%; (2) the `timing_ce` control missed some files with one random configuration per trial,
so it now draws host X, Y, CRC per environment (including small values), runs 200 ticks
and up to 48 trials, and sees all 29; (3) traces are kept in the declared source order.

## Where it runs

Measured on the dev programs: about 9 µs per tick. Estimate: about 6 CPU-hours, so the
declared run goes to the private home-PC runner (`jeddfadhley/pemu-builds`, workflow
`timing-all72.yaml`) at the commit that adds this file, one job, `--jobs` = cores. The
results file states the commit, the runner and the wall time.

## Outcome wording

Not applied to any public page by this run. Verdicts other than the 17 come from an
enumeration on the model with a bounded set of data values. They are tested, not proved.
