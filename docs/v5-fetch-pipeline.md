# v5 fetch pipeline (branch `v5-pipe`, option 5 of the speed plan)

Design note, 6 Dec 2026. Written before the RTL. Status: insurance branch,
merged into `v5` only if the 9 Dec checkpoint says so (routed slow-corner
slack on `v5-speed` still worse than -2 ns). Never merged into `main`.

## Why

In v5 one clock must fit: instruction SRAM clock-to-data (6.6 ns at the slow
corner) -> decode and execute -> choose the next fetch address -> SRAM
address setup (0.65 ns), or -> the three-engine pin merge -> pin registers.
That leaves about 12.7 ns for logic; the routed A+B+C design needs 16 to 18.
213 of the 605 failing slow-corner paths start at an instruction SRAM.

A register between the SRAM output and the executor takes the 6.6 ns out of
every one of those paths (a flip-flop's clock-to-output is about 0.5 ns):
**+6.1 ns on all SRAM-start paths, by construction.**

## The design

- `instr_q` (16 bits) and `iv` ("instr_q holds the word at ORIGIN + PC")
  are new engine registers. The executor decodes `instr_q`, never the SRAM
  output.
- **Prefetch.** While `instr_q` holds the instruction at PC, the SRAM reads
  the word at the next sequential PC (`.wrap` included: the wrap compare
  uses only registers). When the instruction completes without redirecting,
  that word moves into `instr_q` and the SRAM reads the one after
  (PC + 2 in sequence). Straight-line code, stalls, delays, SKIP and
  `.wrap` therefore run exactly as before: one instruction per clock at
  CLKDIV 0.
- **Redirect.** A taken JMP (any condition), OUT PC, MOV PC, or a WAIT
  timeout trap (even one whose target is the next address) presents its target address to the SRAM in the clock it is
  evaluated (as v5 does now) and clears `iv`. The target word is in the
  SRAM output in the next clock, which loads it into `instr_q` (the
  **refill** clock), and it can be evaluated the clock after.
- **Refill clocks** also follow: a RESTART pulse; a host write to the
  engine's instruction memory (the write takes the port, then the frozen
  clock re-reads the word at PC, then the refill clock); a host write to
  `PROG` or `TRAP` (ORIGIN and the wrap points move, so the prefetched word
  may be the wrong one; the write clock already fetches with the new
  ORIGIN, as v5 does now).
- **No evaluation without an instruction.** If a tick would evaluate an
  instruction (delay counter 0) while `iv` = 0, the engine stands still for
  that clock exactly as for the existing freeze: no tick, divider held,
  TIME does not count it.
- **The delay rule** keeps TIME equal to clocks at CLKDIV 0: an enabled
  engine at CLKDIV 0 that redirects with delay field 0 loads delay 1
  instead (a trap loads delay 1 instead of 0). The refill happens during
  that delay tick, so no tick is ever lost in normal running.

## The exact timing rule (normative text is docs/isa.md 2.1a)

Compared with v4 and v5 before this change:

| Case | Change |
|---|---|
| Straight-line code, stalls, SKIP (also a skipped jump), `.wrap`, not-taken conditional jumps, delays, any CLKDIV >= 1 | none |
| Taken JMP, OUT PC or MOV PC with delay field 0, engine enabled, CLKDIV 0 | takes 2 ticks instead of 1 (as if `[1]`); TIME counts both |
| Taken redirect with delay field >= 1, or CLKDIV >= 1 | none |
| WAIT timeout trap, engine enabled, CLKDIV 0 | the trap tick is followed by one delay tick (the trap target runs a tick later) |
| RESTART, engine enabled, CLKDIV 0 | first instruction evaluated 2 clocks after the restart pulse instead of 1 (TIME still 0 there) |
| Host IMEM write to an enabled engine's memory | it stands still for 2 clocks instead of 1 (at CLKDIV >= 1 it can be less: the second clock only matters if a tick would evaluate in it) |
| Host write to PROG or TRAP of an enabled engine | if an evaluation would fall in the next clock, it waits one clock |
| Host writes CLKDIV to 0, or enables the engine, in the clock of a redirect | the following evaluation waits one clock (no extra delay tick) |
| STEP in a refill clock (a disabled engine) | ignored. Cannot happen over SPI: SCK <= clk/8, so two host writes are far more than 2 clocks apart |

All of these are decided by the program text, by decisions the program
explicitly asks for (whether a conditional jump is taken, whether a WAIT
times out), or by when the host writes. None depends on data any other
way, so "no data can move an edge" still holds: Theorem 1 (same decisions,
same timing) and Theorem 2 (constant-time programs; an unconditional jump is
always taken, so always the same cost) keep their wording and are re-proved
with `instr_q` and `iv` in the state.

The compatibility claim becomes: **every v4 program runs; at CLKDIV >= 1
clock for clock as in v4; at CLKDIV 0 a taken redirect with delay 0 takes
one extra tick, and programs whose timing depends on that are retimed.**

## Assembler

`python -m pemu.asm` warns on every JMP, OUT PC and MOV PC with delay 0
("taken at CLKDIV 0 it takes 2 ticks"). A program that is written for the
rule declares `.pipelined` to silence the warning. `Program.warnings` lists
them for tools.

## Hardware cost and paths

- +17 flip-flops per engine (`instr_q`, `iv`), one more PC incrementer with
  its wrap compare (PC + 2 in sequence, from registers only), and two more
  fetch-address candidates.
- New paths: SRAM DOUT -> `instr_q` (a 2:1 hold mux; about 7 ns of slack
  at slow, room for pre-decode later); `instr_q` -> execute -> fetch address
  -> SRAM address (the old loop, now starting 6.1 ns earlier).

## Where it touches the code (merge points with `v5-speed`)

- `src/pe_engine.v`: tick generation (one more stall term), the delay load
  on redirect, the fetch-address mux, `instr_q`/`iv`, formal properties.
  `v5-speed`'s leaner executor (option 4) edits the same always block; its
  "narrow the next-address select" item overlaps the fetch-address mux.
- `src/pe_core.v`: only the formal block (end-to-end fetch property). The
  host-bus pre-decode (`v5-speed` option 2) changes `origin_d`/`clkdiv_d`
  and `PROG`/`TRAP` write decodes: the new `cfg_w` term
  (`PROG`/`TRAP` write) should take its pre-decoded strobe.
- `sw/pemu/model.py`, `docs/playground/pemu.js`: the engine loop in
  `Core.clock` and the end of `Engine.execute`.
- Not touched: `pe_spi`, `pe_line`, `pe_mac`, `pe_dma`, `pe_sram`, physical
  configuration.

## Programs retimed (6 Dec 2026)

Found by running every scenario and test on the model with the rule; each fix keeps the
documented protocol timing exact unless a limit is listed. All declare `.pipelined`.

| Program | Why it changed | Fix | Limit change |
|---|---|---|---|
| eth_tx | 5-clock bit loop closed by a zero-delay jump | free `.wrap` bit loop counting with Y + ISR; host TIMEOUT - 2 | none |
| eth_tx_fcs | same, plus the FCS loop | jump fills the bit's last 2 ticks; FCS `.wrap` loop, 2 bits a pass | host image packs 15 bits a word |
| eth_rx, eth_rx_fcs, eth_trigger | 2-bit sampling loop and hunt | free `.wrap` loop, hunt unrolled; TIMEOUT 4 -> 6 | eth_rx_fcs buffer 17,708 bits (was 14,588); eth_trigger reply still 485 clocks |
| eth_rx_line | trap path one tick longer missed the next bit | hunt tests the bit before the event | none |
| usb_ls_rx | sample loop jump | jump removed; host TIMEOUT 29 -> 28 | none |
| usb_fs_rx | first PID bit a tick late | PID bits 0 and 7 read outside the loop | none |
| can_rx | bit loop jumps | rewritten with explicit delays, AUTOPUSH | TIMEOUT 19 at CLKDIV 0, 20 at CLKDIV >= 1 |
| hdlc_tx, hdlc_rx | loop jumps | delays on every jump, `.wrap`, inline WAIT copies | none (RX still 10 clocks a bit) |
| qspi_read | quad loop | uncounted `.wrap` loop (data phase still 25 MHz) | command/dummy clocks 16.7 MHz; host restarts the engine per read |
| dshot | delay moved onto the jump | | none |
| replay | interval loop | one loop per level, 2-tick steps; needs autopull | minimum gap 6 -> 8 ticks |
| tone, synth, conductor | wave/step loops | split loops, delays on jumps | synth half = (M+1)(X+5)+3; conductor step 2(CRC+3), CONDUCTOR_DIV 499 -> 249 |
| pulse_bits (autodetect) | sample loop | 2-tick steps | samples at 2X + 4 ticks |
| recogniser (phase a) | capture loop already `jmp ... [1]`: unchanged | reference counts edges from the arm clock; later timeouts every 65,538 ticks (was 65,536), `onchip.timeouts_in` | the 80 bit-exact vectors unchanged |
| replay_ir, can_rx_line | not timing-critical at CLKDIV 0 | header notes | none |

25 other programs still contain zero-delay jumps and still warn: they run at CLKDIV >= 1 in
every scenario (unchanged there); at CLKDIV 0 their taken jumps would cost a tick.
