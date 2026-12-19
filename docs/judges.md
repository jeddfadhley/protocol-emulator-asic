# Why Chronium?

Chronium is a programmable chip designed for fabrication on Tiny Tapeout. It’s my entry in the Jane Street × Tiny Tapeout competition.

A protocol tells devices how to talk to each other. Load a short program and Chronium can speak a new one.

Could it handle protocols I hadn’t chosen? I gave the manual to 68 AI agents who’d never seen Chronium. Each wrote a transmitter, a program that sends messages. I predicted 50 would pass. In simulation, **65 of 68** did.

No chip has been made yet. On an FPGA, a reprogrammable chip, Chronium exchanged data with real devices over all nine competition protocols. One keyboard test still failed.

What could go wrong with a single character?

<!-- play -->

I’ll start with ordinary firmware, the code a device runs. Chronium’s program comes later.

This UART sender puts a byte on one wire, sending its eight bits in turn. The reader looks once per bit. The sender branches, taking one path for a 1 and another for a 0. A 1 takes one extra step.

Send an `A` and an `A` arrives. Send a `7` and you get a `w`, with no error reported. In simulation, 37 of the 256 possible bytes arrive wrong.

Why? The reader expects 8 steps per bit. **When a 1 and a 0 take different paths, they can take different times.** The delays add up until the reader sees the previous bit. [Try it on the site](https://jeddfadhley.github.io/protocol-emulator-asic/judges.html).

Chronium’s UART program takes the same path for a 1 or a 0. One instruction copies each bit to the pin where the wire connects. The bit decides whether the pin changes. The program decides when it can.

Couldn’t you fix the first sender by hand? Yes, if you spot the extra step. Shorten that path and every byte arrives intact. Add a line to one path and the fault returns.

Would you always spot it? Give the same sender 14 steps per bit and all 256 bytes arrive right on your desk. Connect a device whose clock runs 2% fast and it misreads 36 of them. With one path it misreads none. In a video line, with one sync for 64 pixels, the delays bend the picture.

A Raspberry Pi Pico can send a UART with one path too. Chronium’s pin processor can calculate checksums to catch errors and stop waiting for a missing reply.

Chronium’s timing tool points to the faulty line here. It’s tested, not proved. The proof covers pin timing for programs where **no branch or wait depends on the data**.

<!-- /play -->

<a id="3-what-the-architecture-makes-possible"></a>
<a id="1-flexibility-protocols-nobody-here-chose"></a>
<a id="2-which-protocols-are-demonstrated"></a>
<a id="4-how-it-was-built-and-verified"></a>
<a id="4-how-it-was-built-and-checked"></a>
<a id="what-is-weak"></a>
<a id="limits"></a>
<a id="5-how-ai-was-used"></a>
<a id="how-ai-was-used"></a>
<a id="everything-the-competition-asks-for"></a>
<a id="where-to-find-everything"></a>

## That was one program. Here are 68 more

UART was one short program. You can load another.

To see how far that goes, I used all 68 raw signal decoders in sigrok, an open-source toolkit for reading recorded signals.

Each agent got one decoder assignment, the manual and tools. Its program had to run on the simulated hardware (RTL) without help from the host computer. Could sigrok read the message back?

<!-- round5-grid -->

*Each tile represents a decoder, with passes in green. Pink crosses mark both RTL failures and the orange plus marks host help.*

The failed `spi` was a blind submission. The project ships a different SPI program.

Send [a CAN frame](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=can) or [LED colours](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=ws2812). Then load the Sega Dreamcast’s [Maple Bus](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=maple) program into the same simulated chip.

Could the agents have remembered the protocols? On protocols [invented for a later test](writeup.md#protocols-nobody-had-published), Claude agents passed 27 of 30.

On the FPGA, all nine competition protocols reached real devices, though [PS/2 remains a FAIL](writeup.md#measured-on-an-fpga-board).

## Where next?

| To find | Open |
|---|---|
| How it works | [The write-up](writeup.md) builds that UART program one tick at a time, then explains the proof. |
| Where it stops | [Every limit](writeup.md#limits), including the failures |
| The competition entry | [Requirements and answers](asked-where.md), [how AI was used](ai-usage.md) |
| Your own program | [Playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html), [instruction set](isa.md), [programming guide](programming.md) |
