# Why Chronium?

Chronium is a programmable protocol chip, designed for fabrication on Tiny Tapeout, and this is its entry to the Jane Street × Tiny Tapeout competition. It learns a new protocol when you load a short program.

I gave the manual to 68 AI agents who’d never seen it, and asked each to write a transmitter for a protocol I hadn’t picked. I predicted 50 would pass. In simulation, **65 of 68** did. On an FPGA, a reprogrammable chip, Chronium has exchanged data with real devices over all nine competition protocols. No chip has been made yet.

What’s hard about that? Start with one small program that gets the timing wrong.

<!-- play -->

The sender below is written the way firmware usually is. It is not Chronium’s program.

It sends one byte down a wire, and the reader at the far end looks once per bit. The sender takes one path for a 1 and another for a 0, and the path for a 1 has one extra step. Send an `A` and an `A` arrives. Send a `7` and you get a `w`, with no error. In simulation, 37 of the 256 possible bytes arrive wrong.

Does one late step matter? Often it doesn’t. This sender has only 8 steps per bit, and with 14 or more no byte is misread. 
**If the data picks the path, the data picks the time.** [Try it on the site](https://jeddfadhley.github.io/protocol-emulator-asic/judges.html).

Chronium’s UART program never asks whether a bit is a 1 or a 0. One instruction puts the next bit on the pin, and the same steps run for every byte. So the data decides whether the pin changes, and the program decides when it can.

Couldn’t you just take the extra step out by hand? Yes, and then no byte is misread. But you have to know it’s there, and one more line on either path brings it back. Here there’s only one path, so there’s nothing to balance.

A Raspberry Pi Pico can send a UART with one path too. Chronium adds a tool that names the faulty line, a proof for every program that follows the rule below, and checksums and timeouts inside the engine.

The rule is that no branch and no wait may depend on the data.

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

UART is a good first example because it’s short. But the chip is there so that you can load something else.

So I tested it on protocols I didn’t choose. sigrok is an open-source toolkit that reads recorded signals, and it has 68 decoders for raw signals. Each AI agent got one of them, the manual and the tools. It had to write a program that sends a message sigrok could read back.

<!-- round5-grid -->

*Each tile represents a decoder. Green means a pass. Pink crosses mark both RTL failures. The orange plus marks host help. The failing `spi` was a blind submission. The project ships a different SPI program.*

Load another program into the same simulated chip: [a CAN frame](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=can), [LED colours](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=ws2812) or [Maple Bus](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=maple), from a Sega Dreamcast.

Could the agents have remembered these protocols? Later ones were [invented for the test](writeup.md#protocols-nobody-had-published), and Claude agents passed 27 of 30. On the board, all nine competition protocols reached real devices, though [PS/2 remains a FAIL](writeup.md#measured-on-an-fpga-board).

## Where next?

| To find | Open |
|---|---|
| How it works | [The write-up](writeup.md) builds that UART program one tick at a time, then explains the proof. |
| Where it stops | [Every limit](writeup.md#limits), including the failures |
| The competition entry | [Requirements and answers](asked-where.md), [how AI was used](ai-usage.md) |
| Your own program | [Playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html), [instruction set](isa.md), [programming guide](programming.md) |
