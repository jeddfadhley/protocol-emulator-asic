# Chronium

Chronium is one chip that speaks many hardware protocols, designed for fabrication on Tiny Tapeout. Each protocol is one or more short programs, so a new protocol costs new programs, not a new chip.

Its three engines grew out of PIO, the programmable pin engine in the Raspberry Pi Pico, and keep its instruction format. A PIO block shares 32 instructions among four state machines, and each Chronium engine has 512. Each also has wait timeouts, a CRC unit for checksums and a line decoder that recovers bits from an encoded signal. DMA moves whole messages between a packet memory and the engines without the host. <!-- src: docs/isa.md, Overview; docs/programming.md, appendix; stranger/ABLATION-RESULTS.md ("a stock PIO block shares 32"); RP2040 datasheet, PIO chapter (four state machines) -->

[The extras buy room and a host that can be late](docs/writeup.md#extras). Small, slow protocols don’t need them. With the timeouts, CRC unit, line decoder, half-clock edges and DMA switched off, agents wrote 20 programs for 8 small invented protocols and SQUISH. The 512-word memory stayed. All 20 passed the tests, in nearly twice the code, and one was voided for breaking a file-access rule. In a second round with PIO-like instructions and 32 words per engine, 18 of 20 passed unaided. <!-- src: stranger/ABLATION-RESULTS.md, opening, Step 2, The void, the size table and Exploratory: a slower host; stranger/ABLATION-PIO-RESULTS.md, the arms table -->

## Judges: start here

- Start with [Why Chronium?](https://jeddfadhley.github.io/protocol-emulator-asic/judges.html) It lets you try the problem, then shows how the chip answers it.
- Read the [write-up](https://jeddfadhley.github.io/protocol-emulator-asic/writeup.html) for how the chip works and how each claim was checked.
- Run a program in the [playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html).

[PetriChip](https://github.com/jeddfadhley/petrichip) is my second entry. The two are separate designs.

## What it does

Most protocols are defined by their timing. Ordinary firmware can take longer to send a 1 than a 0, so edges drift and the other end reads a wrong bit. Take a Chronium program that never branches or waits on message data. Given the same host commands and outside signals, a solver proved the data cannot move a pin write. Agents weakened the proof’s rules 53 ways, and the solver found a counterexample each time. On an FPGA, a Mac accepted Chronium as a USB keyboard and took all 1,060 key reports. Host software picked the keys and described the keyboard. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md, criterion 5; test/board/2026-12-10-usb-keyboard-mac-session/README.md, run 212332 -->

<!-- scorecard:start -->
<!-- scorecard: generated from docs/site/sitenums.py SCORECARD by tools/check_numbers.py --write; do not edit -->
| Result | What it counts |
|---|---|
| **65 of 68** | **Blind test (Round 5).** Claude agents wrote transmitters for 68 sigrok decoders from the manual. Claude also wrote the tasks and tests. [Evidence](stranger/ROUND5-RESULTS.md) |
| **27 of 30** | **Invented protocols.** In simulation, Claude passed 27 of 30 tasks on protocols invented after the design froze. GPT passed 23. [Evidence](stranger/INVENTED-RESULTS.md) |
| **9 protocols** | **Real devices.** On an FPGA, nine protocols the brief asks for exchanged data with real devices. PS/2’s counted run failed. [Evidence](docs/lab-2026-12-14.md) |
| **17 of 48** | **Timing guarantee.** Proved for 17 programs, UART transmit and SPI controller included. The tool lists pin writes for all 48. [Evidence](docs/verification.md#pin-timing-is-fixed-by-the-program) |
| **247 of 247** | **Board against model.** Test runs of shipped programs and hand-ins from earlier rounds matched the model on every FPGA clock. [Evidence](test/board/2026-12-15-board-all/README.md) |
| **72 programs** | **Programs shipped.** They cover 27 protocols. Each protocol is code, not a circuit. [Evidence](docs/new-protocols.md#every-program-with-its-size) |
| **67 of 68** | **Earlier rounds, open book.** Decoders that accepted a transmitter, across five earlier rounds. Those agents could read the decoder source. [Evidence](docs/verification.md#blind-tests-rounds-and-counts) |
<!-- scorecard slots, filled only when merged:  -->
<!-- scorecard:end -->

[The basis of each number](docs/verification.md#headline-results)

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](docs/figures/v5-block-diagram.svg)

Chronium targets IHP's 130 nm process and fills 8 × 4 tiles of a Tiny Tapeout chip. It has no protocol peripherals, such as a UART or an Ethernet block. Its one fixed interface is the SPI port the host uses ([`src/pe_spi.v`](src/pe_spi.v)). The hardware design was frozen on 9 December 2026, at commit `05ab685`.

## Try it in two minutes

1. In the browser, with nothing to install, open the [playground's UART example](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html#uart).
2. On a laptop with Python 3.10 or later and nothing else, `(cd sw && python3 hello_uart.py)` runs the UART transmitter on the cycle-exact model and decodes `Hi`.

The write-up lists six one-command checks. On clean Ubuntu 24.04 machines the first five took [15 to 23 minutes](docs/repro-check.md), setup included. [Check it yourself](docs/writeup.md#check-it-yourself)

In a [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1), one command reruns the main checks. On Ubuntu 24.04, install the [native tools](test/README.md#running-the-checks-locally) first. On macOS, run the simulations in the Codespace.

```bash
python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt && ./reproduce.sh -j4
```

I estimate the quick run at 30–45 minutes on four cores. [Tools, longer runs and single checks](test/README.md#reproduce)

## Limits

There is no silicon yet. Every result comes from simulation, proofs, layout checks or the design on an FPGA. Of my 48 pin programs, 17 never branch or wait on message data, so that data cannot move a pin write to another clock tick. Solvers proved each, including UART transmit and SPI controller. The other seven competition protocols let the bus, a length or the data set their timing, and the tool shows where. Proofs cover the chip's hardware description up to its pad signals, within stated limits. In Round 5, Claude agents wrote the task sheets, hidden tests, programs and [review of the submissions](stranger/results-round5/review.md). [sigrok decoded the signals](stranger/ROUND5-RESULTS.md).

[Limits in brief](https://jeddfadhley.github.io/protocol-emulator-asic/writeup.html#limits) · [All limits](docs/verification.md#4-known-limits)

## Everything else

On the site: [Verification](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html) · [Results](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [Demos](https://jeddfadhley.github.io/protocol-emulator-asic/demos.html) · [Reference](https://jeddfadhley.github.io/protocol-emulator-asic/reference.html) · [Bench](https://jeddfadhley.github.io/protocol-emulator-asic/bench.html) · [Check it yourself](https://jeddfadhley.github.io/protocol-emulator-asic/writeup.html#check-it-yourself)

In this repository:

- [What the competition asks for, and where to find it](docs/asked-where.md)
- [Claims, evidence and rerun commands](docs/verification.md#claims-evidence-rerun)
- [Pin timing and what the proofs cover](docs/verification.md#pin-timing-is-fixed-by-the-program)
- [The nine required protocols](docs/new-protocols.md#required-protocols) and [every program](docs/new-protocols.md#every-program-with-its-size)
- [Clock, sign-off timing, power and reset](docs/signoff-extra.md#clock)
- [Manual](docs/isa.md), [programming guide](docs/programming.md) and [datasheet](docs/info.md)
- [FPGA board](docs/fpga.md) and [Tiny Tapeout demo board](docs/tt-demoboard.md)
- [Blind-test rules and records](stranger/README.md)
- [Every check, in full](docs/verification.md) and [how AI was used](docs/ai-usage.md)

License: [Apache 2.0](LICENSE).
