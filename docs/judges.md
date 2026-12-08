# For judges

Allow ten minutes to run the UART example in your browser and inspect the timing proof and protocol results.

## The idea in two minutes

PEMU runs a program to decide when to drive or sample a pin. With the same instructions, timing settings, host accesses and control decisions, the permitted times for an output edge stay the same. Changing a data bit can leave the pin where it is. In the UART transmitter, for example, two adjacent equal bits produce no edge at their boundary. The next boundary still arrives on time. [Timing guarantee and assumptions](writeup.md#the-timing-guarantee)

The proof covers the 15 protocol outputs in the digital design, down to the rising or falling clock edge. The host’s SPI return pin and the physical delay from clock to pad are outside its scope. The routed chip is signed off at 50 MHz. [Layout and sign-off](writeup.md#hardware-and-area)

## Try it in the browser

Open [UART bit boundaries in the playground](playground/index.html#tour-2). Select **Send 8 new random bytes**. The display overlays eight runs of the same program. The byte values change which edges appear, but every transition still falls on the same eight-tick grid.

## Protocols written after the freeze

The firmware catalogue lists 27 protocols. In a separate test, a public draw chose ten transmitters after the hardware and the rules were frozen. A fresh AI programmer wrote each one using the manual and tools, without changing the hardware. [Firmware catalogue](new-protocols.md#every-program-with-its-size) · [Draw and verdicts](writeup.md#protocol-draw-results)

**Maple Bus.** The two wires take turns carrying a bit and signalling when to read it. The host supplies the header and payload. For the checksum, the firmware sets the CRC polynomial to x⁸ + 1 so that shifting the bytes through the unit computes their exclusive-or. The decoder recovered all 24 payload bytes across six frames through SPI in full-chip simulation. The gate-level pin trace matched the RTL for all 41,221 clocks. [Program and annotated frame](writeup.md#maple-bus)

**FlexRay.** All ten transmitters passed sigrok-cli on the reference model. The decoder harness accepted nine when the host had to use the simulated chip’s SPI port. FlexRay needs a new byte every 40 clocks. A host write takes about 220 clocks, so the transmit FIFO empties mid-frame. [SPI rerun and host-rate experiment](../stranger/README.md#rule-8-reruns-on-the-rtl)

## Why the results can be trusted

**Proofs.** A solver compares two copies of the chip running on different data. Induction establishes the pad-timing guarantee for runs of any length. Separate bounded proofs check eight firmware programs against protocol specifications. They cover UART transmit and receive, Ethernet transmit, WS2812, the SPI and I²C controllers, IrDA transmit and SENT receive. [Pad proof](../formal/ni_pad.sh) · [Firmware proof list](../formal/prog/run.sh)

**Tests.** Random programs run on both the RTL and an independently written Python model. The checker compares the pins and engine state every clock. The default chip suite also exercises 157 tests through the SPI pins. [Lockstep checker](../test/test_cosim.py) · [Chip tests](../test/test.py)

**Catalogue sweep.** The stranger test sampled protocols at random. A separate sweep assigned all 28 remaining eligible sigrok decoders, including seven measurement decoders. In the local run recorded at `1cd2644`, 27 of 28 passed the required judges. The RC-5 attempt could not load a helper file. Of the 27 that ran through SPI on the RTL, 26 decoded successfully. DCF77 lost its lead-in during host setup. The public rerun is pending in that record. [Pre-registered scope and rules](../stranger/SWEEP.md)

## Rerun the checks

From the repository root in the project’s development container, one command runs every stage in the reproduction suite.

```sh
./reproduce.sh --full
```

It runs the model tests, RTL and engine-timing proofs, lockstep comparisons, SPI chip tests, mutation tests, sigrok checks and the UART and Ethernet transmitter proofs. Read the measured totals and PASS, FAIL or SKIP in the stage table in `build/reproduce/summary.txt`. A failed stage gives a non-zero exit status. The whole-chip pad proof, the other six firmware proofs, the protocol experiments and physical sign-off have separate runners. [Development container](../.devcontainer/Dockerfile) · [Full-suite workflow](../.github/workflows/reproduce.yaml) · [Protocol rerun commands](writeup.md#limits-and-reproduction)

The [neural signal recogniser](extras.md#neural-signal-recogniser) and the [three-engine band](extras.md#the-band) are further examples of what firmware can do on the same chip.
