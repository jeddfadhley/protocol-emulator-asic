# Asked for, and where

The competition pages ask for a list of things. Each row quotes one request and links the place in this repository that answers it.

Sources: **JS** is [Jane Street's announcement and FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/). **TT** is [Tiny Tapeout's competition page](https://tinytapeout.com/competitions/jane-street-tt-protocol-emulator/). Quotes are short extracts, read on 15 December 2026. The last column names branches whose results are not on `main` yet. They answer nothing until merged.

## How entries are judged

| # | Asked for | Source | Where | What is there | Pending merge |
|---|---|---|---|---|---|
| J1 | "can the chip be reprogrammed to support protocols it wasn't designed for?" | JS FAQ | [Write-up: can it learn a new protocol?](writeup.md#can-it-run-protocols-nobody-wrote-for-it) · [Protocol coverage](protocol-coverage.md) · [Later rounds](verification.md#later-rounds) | Fresh AI agents wrote transmitters for sigrok's decoders and for protocols invented after the design froze, and receivers for 8 drawn protocols |  |
| J2 | "which protocols you demonstrate" | JS FAQ | [Write-up: the nine protocols](writeup.md#the-nine-protocols-in-the-brief) · [Required protocols](new-protocols.md#required-protocols) | All nine from the brief, each with its program and a real device on the FPGA board; PS/2’s counted run failed, and its later pass met the rerun rule in part |  |
| J3 | "anything unique your architecture makes possible" | JS FAQ | [The rule and the timing tool](writeup.md#the-rule-and-the-tool-that-checks-it) · [How the proof works](writeup.md#how-the-proof-works) · [At a glance: the four "Beyond PIO" rows](writeup.md#at-a-glance) | A tool that names any line where data could move a pin write, a proof for programs that follow the rule, and four additions beyond PIO |  |
| J4 | "how you designed and verified it" | JS FAQ | [Write-up: what's inside an engine](writeup.md#how-it-works) · [How the proof works](writeup.md#how-the-proof-works) · [What broke, and how it was found](writeup.md#what-the-checks-caught) · [Verification](verification.md#1-verification-matrix) | The engine's design, the proof, the faults the checks found, and each claim with its check: proofs, lockstep simulation, gate level, mutation tests |  |
| J5 | "weigh your write-up heavily, how easy it is to read" | JS FAQ | [Write-up](writeup.md) | The story in one page, under a word budget that `tools/selfcheck.py` checks |  |
| J6 | "how clearly it explains any new techniques or flows" | JS FAQ | [Write-up: first program, tick by tick](writeup.md#counting-out-a-byte) · [Blind-test rules](../stranger/README.md#the-rules) | The tick rule worked through on the UART program, and the rules of the blind tests |  |

## The challenge

| # | Asked for | Source | Where | What is there | Pending merge |
|---|---|---|---|---|---|
| C1 | "Design an open-source, general-purpose protocol emulator ASIC." | JS | [README](../README.md#chronium) · [LICENSE](../LICENSE) | One chip, many protocols, each a program. Apache 2.0 |  |
| C2 | "reprogrammable enough to support new protocols after fabrication" | JS | [ISA: host interface](isa.md#4-host-interface) · [Write-up: can it learn a new protocol?](writeup.md#can-it-run-protocols-nobody-wrote-for-it) · [Protocol coverage](protocol-coverage.md) · [Later rounds](verification.md#later-rounds) | A host loads each engine's program memory over SPI |  |
| C3 | "Start with UART, SPI, and I2C." | JS | [Required protocols](new-protocols.md#required-protocols) | UART transmit and receive, SPI controller and device, I²C controller |  |
| C4 | "Stretch goals include low-speed USB and 10Mbit Ethernet." | JS | [USB device](usb-device.md#at-a-glance) · [Ethernet](ethernet.md#at-a-glance) | USB low-speed device and keyboard. 10BASE-T transmit and receive |  |
| C5 | "Other interesting protocols to consider: JTAG, SWD, PS/2, CAN bus" | JS | [Required protocols](new-protocols.md#required-protocols) | A program for each, each run against a device on the board |  |
| C6 | "consider using it to test your RTL before the ASIC flow" | JS | [Write-up: measured on an FPGA board](writeup.md#measured-on-an-fpga-board) · [FPGA guide](fpga.md#overview) | The same RTL on a Basys 3, with scope and device results |  |
| C7 | "Show us anything else your architecture makes possible" | JS | [Three protocols at once](writeup.md#two-protocols-at-once) · [DMX512 to WS2812 bridge](bridge.md) · [Record and replay](new-protocols.md#record-and-replay-protocols-nobody-wrote) · [Instruments](instruments.md#at-a-glance) · [Demos](https://jeddfadhley.github.io/protocol-emulator-asic/demos.html) | Three engines on three protocols, one reloaded while two kept sending. A DMX512-to-WS2812 bridge, a wire recogniser, VGA video and audio |  |
| C8 | "look at the PIO state machines on the RP2040 or the PRU cores" | JS | [Comparison with PIO and PRU](programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru) | What Chronium keeps from PIO and PRU, and what it changes |  |
| C9 | "formal methods, random constrained tests, AI-assisted verification" | JS | [Verification matrix](verification.md#1-verification-matrix) · [How the AI's work was checked](ai-usage.md#how-the-ais-work-was-checked) | Formal proofs, random lockstep co-simulation, mutation tests and AI-written blind tests |  |
| C10 | "Start by getting a UART transmitter out of a pin." | JS | [Write-up: check it yourself](writeup.md#check-it-yourself) · [README: try it in two minutes](../README.md#try-it-in-two-minutes) | A 6-instruction program sends `Hi`, in the browser or in one command |  |
| C11 | "AI tools are allowed ... describe how they used them" | TT | [Write-up: how I used AI](writeup.md#how-i-used-ai) · [AI usage](ai-usage.md#who-did-what) | Who wrote what, how it was checked and where the AI was wrong |  |

## Rules and area

| # | Asked for | Source | Where | What is there | Pending merge |
|---|---|---|---|---|---|
| R1 | "Set the tile size in info.yaml to 8x4." | JS | [info.yaml](../info.yaml) | `tiles: "8x4"` |  |
| R2 | "Start with the Tiny Tapeout IHP Verilog template" | JS | [GDS workflow](../.github/workflows/gds.yaml) | The template's flow, with Tiny Tapeout's `ttihp27a` GDS action |  |
| R3 | "we'll favor designs that make the most of the area" | JS | [Write-up: from the design to the layout](writeup.md#hardware-and-area) · [Area table](verification.md#records-behind-the-write-up) | Placed cells take 61.4% of the core. A fourth engine did not route |  |
| R4 | "Run synthesis early, check the mapped cell area" | JS | [Layout notes](v5-layout-notes.md#lock-layout-sign-off) | Density trials, repair buffers and the route sweeps |  |
| R5 | "SRAM can be more area-efficient than flip-flops" | JS | [Area table](verification.md#records-behind-the-write-up) · [README](../README.md#chronium) | Four IHP SRAM macros: one program memory per engine and the packet RAM |  |
| R6 | "check that LVS matches and that the IR-drop report" connects | JS FAQ | [Sign-off table](v5-layout-notes.md#lock-layout-sign-off) · [IR drop](signoff-extra.md#3-static-ir-drop) | DRC, LVS and antenna clean. Static IR drop with a workload |  |
| R7 | "make Magic DRC non-fatal as long as the markers" are inside | JS FAQ | [src/config.json](../src/config.json) | Magic DRC off, KLayout DRC on, with the reason in a comment |  |
| R8 | "should be open source so others can use and build on it" | JS | [LICENSE](../LICENSE) | Apache 2.0 |  |
| R9 | "we strongly recommend working in teams" | JS | [AI usage: who did what](ai-usage.md#who-did-what) | One owner directing AI agents |  |
| R10 | "Submit your design by 11:59pm AoE" on 18 January 2027 | JS | Not in the repository | A submission step |  |

## Pins, clock, reset and the board

| # | Asked for | Source | Where | What is there | Pending merge |
|---|---|---|---|---|---|
| P1 | "Pick one that closes timing after place-and-route" | JS FAQ | [Clock](signoff-extra.md#clock) | 50 MHz design clock, with setup slack under our own constraints |  |
| P2 | "a max output frequency of around 66 MHz" | JS FAQ | [Clock](signoff-extra.md#clock) · [Spec audit](spec-audit.md#violations) | Template STA passes at 66 MHz. The audit lists what misses there |  |
| P3 | "Tiny Tapeout has confirmed 60 MHz is OK" | JS FAQ | [Demo board: the clock](tt-demoboard.md#the-clock) | What has passed at 50, 60 and 66 MHz, and how to set the clock |  |
| P4 | "for example ±100 ppm for 10BASE-T" | JS FAQ | [Ethernet on the demo board](tt-demoboard.md#ethernet-on-the-demo-board) | What works on the board clock, and when an oscillator is needed |  |
| P5 | "Can I use my own SDC constraints?" | JS FAQ | [Our own constraints](signoff-extra.md#2-static-timing-under-our-own-constraints) | The flow uses the template's. Extra STA uses our own |  |
| P6 | "Please document anything your design needs." | JS FAQ | [Datasheet: external hardware](info.md#external-hardware) · [Pins and Pmods](tt-demoboard.md#pins-and-pmods) | Parts per demo, pull-ups and Pmod wiring |  |
| P7 | "your design needs to use the reset signal (rst_n)" | JS FAQ | [Clock](signoff-extra.md#clock) · [Reset fix](verification.md#reset-could-pull-a-driven-high-gpio-low-gate-level) | Reset release tested at every 0.1 ns step. One reset bug found and fixed |  |
| P8 | "plan to reload the program after it's selected again" | JS FAQ | [Deselect and reselect](tt-demoboard.md#deselect-and-reselect) | `chip.ensure()` reloads the last program |  |
| P9 | "How does the program get loaded? That's part of your design." | JS FAQ | [Programming: host side](programming.md#host-side) · [What the loader does](tt-demoboard.md#what-the-loader-does) | Register writes over SPI, and a MicroPython loader for the demo board |  |

## Protocols and speeds

| # | Asked for | Source | Where | What is there | Pending merge |
|---|---|---|---|---|---|
| S1 | "common UART baud rates, SPI modes 0-3, I2C at 100 and 400 kHz" | JS FAQ | [Spec audit](spec-audit.md#per-protocol) · [SPI modes 1 to 3](new-protocols.md#spi-modes-1-to-3-and-an-i2c-target) | UART at 9,600 and 115,200 Bd, SPI modes 0 to 3, I²C at 100 and 400 kHz, against datasheet limits. Modes 1 to 3 are firmware added on 15 Dec, outside the counted runs |  |
| S2 | "Running protocols concurrently ... is a plus" | JS FAQ | [Three protocols at once](writeup.md#two-protocols-at-once) · [DMX512 to WS2812 bridge](bridge.md) | UART and SPI kept sending while the third engine was reloaded 20 times, between I²C and WS2812. DMX512 in and WS2812 out on two engines |  |
| S3 | "supporting both controller and target roles, is a plus" | JS FAQ | [Required protocols](new-protocols.md#required-protocols) · [I²C target](new-protocols.md#spi-modes-1-to-3-and-an-i2c-target) | SPI and I²C as controller and target. USB as device. The I²C target is firmware added on 15 Dec, outside the counted runs |  |
| S4 | "the more of the protocol work ... your chip does itself" | JS FAQ | [ISA: receive line decoding](isa.md#26-receive-line-decoding) · [Ethernet: chip and host](ethernet.md#what-the-chip-does-and-what-the-host-does) | On-chip NRZI, Manchester, unstuffing and CRC-32. The host does IP |  |

## What to submit

| # | Asked for | Source | Where | What is there | Pending merge |
|---|---|---|---|---|---|
| D1 | "public repository with your RTL, tests and a passing GDS/precheck" | JS FAQ | [Claims, evidence, rerun](verification.md#claims-evidence-rerun) | GDS and precheck run linked in the first row |  |
| D2 | "documentation of your architecture and instruction set" | JS FAQ | [Architecture and ISA reference](isa.md#overview) | Pins, engines, timing, encoding, host interface and register map |  |
| D3 | "your assembler or toolchain with example programs" | JS FAQ | [Programming: assembler](programming.md#assembler) · [Every program](new-protocols.md#every-program-with-its-size) | Assembler, timing tool, Python model and every shipped program |  |
| D4 | "a write-up of your verification approach" | JS FAQ | [Write-up: how the proof works](writeup.md#how-the-proof-works) · [Write-up: limits](writeup.md#limits) · [Verification](verification.md) | Each claim, its check and its limits |  |
| D5 | "A video or demo isn't required, but we'll look at it" | JS FAQ | [Demos](https://jeddfadhley.github.io/protocol-emulator-asic/demos.html) · [Keyboard clip](media/board/usb-keyboard-mac.mp4) | A block that loads an invented protocol in the browser, and board clips: VGA, audio and the USB keyboard |  |
| D6 | "We strongly recommend gate-level simulation" | JS FAQ | [Claims, evidence, rerun](verification.md#claims-evidence-rerun) · [Every program at gate level](gl-programs.md#result) | Chip tests on the timed netlist at three corners, and the 68 full programs |  |
| D7 | "run the flow locally and submit using Tiny Tapeout's custom GDS action" | JS FAQ | [GDS workflow](../.github/workflows/gds.yaml) | Hardened on GitHub with the `ttihp27a` action, so not needed |  |
| D8 | "tests also run on open-source tools ... helps us run them" | JS FAQ | [Write-up: check it yourself](writeup.md#check-it-yourself) · [Running the checks](../test/README.md#running-the-checks-locally) | Six checks with commands. The full run is `./reproduce.sh` |  |
| D9 | "A final submission form will be added closer to the deadline." | TT | Not in the repository | A submission step |  |
