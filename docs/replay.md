# Hear it, then repeat it

PEMU listens to a wire it has never been told about, works out that it is
a serial line (UART), measures how fast it runs and how each character is
framed (data bits, parity, stop bits), writes down the characters it
hears, and then sends the same characters again on another pin, at the
rate and framing it measured. An independent decoder (sigrok's UART
decoder, the one in sigrok-cli and PulseView) then reads the repeat and
must get exactly the same characters, with no parity or framing errors.
If the wire is not a UART, or PEMU is not sure, it says so and sends
nothing. All of this is firmware and host software on the v5 chip as
submitted; nothing in the chip was changed for it. Results so far are
from simulation: the reference model and the chip's RTL, clock for clock.

```
cd sw
python3 -m pemu.repeat                     # all five built-in wires, on the model
python3 -m pemu.repeat uart_123456_8o2     # one of them
python3 -m pemu.repeat --list
python3 -m pemu.repeat --sigrok-cli sigrok-cli --out OUT   # also judge with the real sigrok-cli
```

On the RTL (one wire per run; the reference model runs alongside and every
pin must match it every clock):

```
cd test
make SIM=verilator COCOTB_TEST_MODULES=test_repeat_rtl REPEAT_CASE=uart_123456_8o2
```

Wiring: the unknown wire on `ui_in[1]`, the repeat on `uo_out[0]` (the
same pins as record/replay and "What is this wire?").

## How it works, and where each step runs

| Step | Where | What happens |
|---|---|---|
| 1. Recognise | **chip** (engine 0 + MAC) | The recogniser firmware (`sw/pemu/nn/firmware.py`, host mode) captures a window of up to 128 pulse lengths from the pin, turns it into 83 features and runs the 83-16-7 integer network on the shared multiply-accumulate unit. Five windows vote. The answer is a family (NRZ, Manchester, pulse code, ...) or "not sure", plus U, the chip's estimate of one bit time. In host mode the host loads each of the seven firmware segments into engine 0 and waits for it; the arithmetic is all on the chip. If the vote says "not sure", the host lets the chip listen again, at most three times. Anything other than NRZ stops here. |
| 2. Record | **chip** (engine 0 + DMA) | `record.pasm` stores 127 edges of the wire in the packet RAM, every interval exact to the tick. The host sets the tick from the chip's U (about 64 ticks per bit), so a pause of up to about 1,000 bit times fits in a 16-bit interval. |
| 3. Measure and decode | **host** | The host reads the recording and runs the rule-based fitter of `sw/pemu/autodetect.py` (`classify`). It finds the bit time (a grid fit over every pulse, then refined over every edge of every good frame), the data bits (5 to 9), the parity (none, even, odd), the stop bits (1 or 2) and the line polarity, and checks every frame's stop bit and parity. It must name UART with nothing else close. The bytes of the frames that pass are the payload. |
| 4. Repeat | **chip** (engine 0) | `uart_tx_frame` (new, 5 instructions, in `sw/pemu/repeat.py`) is loaded at the CLKDIV closest to the measured rate (8 ticks per bit). The host packs each character's bits after the start bit (data, the parity bit it computes, the stop bits) into one FIFO word; the engine sends the start bit and times every bit. |
| 5. Judge | **host** (sigrok) | sigrok's `uart` decoder, set to the measured rate and framing, decodes the repeat pin. PASS only if it returns exactly the payload with no parity or framing error, and the payload also appears, in order, in sigrok's decode of the original wire over the time it was recorded. With `--sigrok-cli` the real sigrok-cli decodes the same samples too. |

So the chip does the listening, the recognising (which family of signal,
and a rough bit time) and the transmitting. The precise rate, the framing
and the character values are worked out by the host from the chip's
recording. The neural network does not estimate framing; the rule-based
fitter does.

A check against what the wire really was (`check_truth`) runs after the
pipeline: rate within 1%, the right data bits, parity and stop bits, and
the payload a run of the characters the wire actually sent. A wire that is
not a UART must be refused.

## Results

Five built-in wires (`sw/pemu/repeat.py`, `CASES`), seed 1. Each UART
sends 16-character messages back to back, with a 3 ms pause between
messages. The clock is 50 MHz, so these are real rates: 31,250 baud is
1,600 clocks per bit.

| Wire (truth) | Bench | Chip listens (votes) | Chip U → baud | Host: protocol, rate, framing | Bytes | Repeat CLKDIV, rate error | sigrok (stand-in / sigrok-cli) | Verdict | RTL = model every clock |
|---|---|---|---|---|---|---|---|---|---|
| UART 31,250 8N1 | model | NRZ (4/5) | 1600 clk → 31,250 | UART, 31,250 baud, 8N1 | 19 | 199, +0.00% | same bytes / same bytes | PASS | - |
| UART 31,250 8N1 | RTL | NRZ (4/5) | 1600 clk → 31,250 | UART, 31,250 baud, 8N1 | 17 | 199, +0.00% | same bytes / same bytes | PASS | yes (5,240,627 clocks) |
| UART 57,600 7E1 | model | NRZ (5/5) | 868 clk → 57,604 | UART, 57,596 baud, 7E1 | 23 | 108, -0.45% | same bytes / same bytes | PASS | - |
| UART 57,600 7E1 | RTL | NRZ (5/5) | 868 clk → 57,604 | UART, 57,604 baud, 7E1 | 23 | 107, +0.46% | same bytes / same bytes | PASS | yes (3,783,083 clocks) |
| UART 123,456 8O2 | model | not sure (2/5), NRZ (2/5) | 405 clk → 123,457 | UART, 123,504 baud, 8O2 | 21 | 50, -0.77% | same bytes / same bytes | PASS | - |
| UART 123,456 8O2 | RTL | NRZ (2/5) | 405 clk → 123,457 | UART, 123,506 baud, 8O2 | 21 | 50, -0.77% | same bytes / same bytes | PASS | yes (3,355,123 clocks) |
| Manchester 10 kbit/s bursts | model | MANCH (5/5) | - | - | - | none sent | - | refused: the chip's recogniser says MANCH, not NRZ | - |
| Manchester 10 kbit/s bursts | RTL | MANCH (5/5) | - | - | - | none sent | - | refused: the chip's recogniser says MANCH, not NRZ | yes (4,443,883 clocks) |
| random edges | model | not sure (0/5), not sure (0/5), not sure (0/5) | - | - | - | none sent | - | refused: the chip's recogniser says not sure, not NRZ | - |
| random edges | RTL | not sure (0/5), not sure (0/5), not sure (0/5) | - | - | - | none sent | - | refused: the chip's recogniser says not sure, not NRZ | yes (9,845,239 clocks) |

All five come out as they should on both benches: the three UARTs are
repeated with the right rate and framing, and the stand-in and the real
sigrok-cli (0.7.2) both read back exactly the captured bytes; the
Manchester wire and the random edges are refused and nothing is sent. On
the RTL, every host access goes over the SPI port and the reference model
runs alongside: its pins and every host read matched the RTL's on every
clock. RTL runs took 6 to 17 minutes each on Verilator. The model and RTL
runs differ in the details (bytes captured, which listen answered)
because a register write takes 1 clock on the model bench and about 220
over SPI, so the chip hears a different stretch of the same wire.

The first RTL run of the 31,250 baud wire was refused: its recording
began in the middle of a character, and the host treated the line after
the 127th edge (when the recording had stopped) as known, so 3 of 21
frames failed their checks and the fit fell below its 90% bar. The host
now decodes from the first pause in the first third of the recording and
only up to its last edge (`trim_recording`). The model runs and the
three UART wires on the RTL were rerun after the fix (the two refusals
stop before that step).

"Listens" are the recogniser's answers, five windows each, in order; the
votes are the windows that named the class out of five (round 7's vote
rule: every window that answers must agree, and at least two must answer).
The measured rate is the host's, from the chip's recording; the repeat
rate is what the transmit program's integer CLKDIV gives.

## Limits

- **Simulation only.** The model and the RTL, not silicon or the FPGA.
  The source wires are simulated devices with exact timing (no jitter,
  no glitches, no noise on the edges).
- **UART only, one wire, idle high.** The repeat path exists only for
  UART. Manchester, pulse codes and two-wire buses (SPI, I2C) are not
  repeated: the recogniser handles one wire and has no SPI/I2C class, and
  there is no transmit path here for the other families. An inverted
  (idle-low) UART is recognised but refused (`uart_tx_frame` idles high).
- **The recogniser needs pauses.** The shipped network answers confidently
  on short messages separated by pauses over 1.3 ms (a window then closes
  before 128 runs and the lower threshold applies). On a long unbroken
  stream it says "not sure" and nothing is repeated. On the reference
  firmware (`onchip.py`), over 20 random messages and start times each,
  16-character messages with 3 ms pauses got NRZ 20/20 at 31,250 8N1 and
  57,600 7E1, 19/20 at 123,456 8O2, 15/20 at 19,200 8E1; 24-character
  messages often got "not sure". On the model the 123,456 baud wire
  above needed a second listen.
- **Listening again is a host policy.** Up to three listens raise the
  chance of an answer; they also give a non-UART wire three chances to be
  mistaken for NRZ. In that case the host's fitter is the second gate: it
  must find UART frames whose stop bits and parity all check.
- **Framing that the wire cannot show.** 7E1 and 8N1 put identical bits
  on the wire whenever the eighth bit happens to be the parity; the fitter
  prefers the framing with a parity check that passes on every frame and
  notes the other. When the only alternatives have the same length and
  polarity, the repeat is bit-identical either way, and it goes ahead;
  otherwise it is refused. The stop-bit count is measured from the gap
  between back-to-back characters; a sender that always pauses between
  characters would look like 2 stop bits.
- **The payload is one recording**: 127 edges, about 20 characters. A
  pause longer than about 1,000 bit times inside the recording would wrap
  the 16-bit interval and corrupt it.
- **Rate.** The repeat uses 8 ticks per bit, so its rate is the nearest
  50 MHz / (8 × integer); up to about 0.8% off at 123,456 baud, well inside
  what a UART tolerates.
- **Host mode on the RTL is slow over SPI.** The host loads each recogniser
  segment over the SPI port for every window, which is most of the RTL
  run's clocks; on a board the host would do the same (about 1,500 register
  writes per window).
- **Not new as an idea.** Logic analysers and auto-baud UARTs have
  measured unknown serial lines for decades. What is shown here is that
  this chip, with its shipped firmware tools, can do the whole loop
  itself and be checked bit for bit.
