# SWD on PEMU — notes

**Claimed grade: pass.**
Judge's last output line: `swd: PASS  (24399 clocks, decoder swd)`
(dry-run seed). I also ran 40 other seeds through the same check (stand-in decoder): 40/40 passed.
I could not run the second judge: `sigrok-cli` is not installed in this sandbox
(`python3 -m pemu.sigrok_cli compare` fails with FileNotFoundError), so that
verdict is untested here.

## What is there

- `swd_host.pasm`: the SWD controller, **64 instructions** (exactly one page),
  engine 0, CLKDIV 3, 8 clocks per half SWCLK period (3.125 MHz SWCLK at 50 MHz; some
  half periods are longer where the firmware branches).
  SWDIO = pin 0 (GPIO, pull-up, shared open-drain with the target), SWCLK = pin 8.
- `attempt.py`: setup, the host loop, and `SwdTarget`, a pin-level SWD target
  (the "other side") attached as a GPIO device. It decodes requests, answers
  WAIT a random 0-2 times and then OK, returns random read data with parity,
  and checks the written data and its parity.
- Annotation class: `data` (`0x%08x`), one per transaction (written or read word).

## Division of work (firmware vs host)

Firmware does all the signalling: start/stop/park bits, **request parity and
write-data parity (CRC unit as a 1-bit CRC, CRCPOLY 0x8000, CRC_OUT)**,
turnarounds (releasing and re-driving SWDIO), ACK sampling and checking,
**WAIT retry (re-sends the request by itself)**, read sampling (autopush) and
write data (autopull). FAULT / no reply / bad ACK ends the transaction and drops a
write's data words (this path was never exercised: the target never sends FAULT).

The host only feeds data: a header word with the 4 request bits (APnDP, RnW,
A2, A3), plus two 16-bit halves of write data; it reads ACK words and read data
and checks them against what the target sent. It computes nothing the
protocol needs. So no host help is needed for the pass grade.

## Decisions (made alone, unsure where noted)

- **Framing follows the decoder, not the ARM spec, where they differ.** The
  decoder skips two rising edges between ACK and write data (`turnaround = 2`)
  and one rising edge after read parity. The firmware clocks exactly those
  edges, so it gives the decoder no extra bits.
- **Message choice:** random APnDP/RnW/address and 32-bit data from rng, except
  (a) no DP write to address 0xC ("W RESERVED"), and (b) a DP write to
  CTRL/STAT has bit 0 (ORUNDETECT) forced to 0. With ORUNDETECT set, the decoder (and
  the ADI spec) expects a data phase after WAIT/FAULT. This controller does not
  support overrun-detection mode, and the target sends WAITs.
- No line reset / JTAG-to-SWD sequence is sent; the decoder's default
  `strict_start = no` does not need one. A real probe would send one first. A raw-bits mode
  would cost ~8 instructions, and the 64-word page is full (it would have run into page 1).
- SWDIO is modelled as open drain with the pull-up of pins 0-7 (periph.resolve).
  The controller drives it with PIN_OE (`set pindirs`), the target by pulling low.

## What was hard / unclear in the manual

- isa.md §2.4 / §3 "Sources": IN with `SHIFT.IN_RIGHT` — where the bits end up
  after fewer than 16 (they sit at the top: n bits in bits 15..16-n) is
  only implied by "new bits enter at bit 15"; I confirmed it in model.py.
- §2.3 CRC: using a 1-bit CRC as a parity generator works, but the manual
  doesn't say it. The width-1 case (`poly << 15` = 0x8000) follows from the formula.
- §2.5 / JMP conditions: there is `jmp x!=y` but no `jmp x==y`; equality needs
  `skip x!=y` + `jmp`. Only X/Y compare, so keeping the request header for
  retries while comparing the ACK took register juggling: the header is parked
  in the CRC register (`mov crc, y` / `mov y, crc`). This isn't documented as a use,
  but MOV to/from CRC is.
- Pin timing for a device model: what a GPIO device sees and when its pull-down reaches
  the engine (2-flop synchronizer, §1 and clarification 1) is clear. The bench
  ordering (device output applies next clock) I read from bench.py.
- The program list in programming.md names `swd.pasm`/`swdhost.py`, which were
  removed for this test (as the task said).
- My own bug, not the manual's: the target model first computed parity of
  `sum(bits)` by counting its binary 1s. That is wrong; I fixed it.
