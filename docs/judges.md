# Why Chronium?

Chronium is the chip I designed for the Jane Street × Tiny Tapeout competition. A protocol is the set of rules two devices follow when they talk. You can teach Chronium a new one by loading a short program.

Take TURNSTILE, which a Claude agent invented after I froze the design. Two other AI agents, one Claude and one GPT, got the rules and Chronium’s manual. Each [wrote a program](../stranger/f04b-inv-claude/turnstile_tx.pasm) that passed in simulation. No chip has been made yet.

Across 30 invented protocols including TURNSTILE, Claude agents [passed 27](writeup.md#protocols-nobody-had-published) and GPT agents passed 23. On 68 real signals, **65 passed**, more than the 50 I’d predicted.

<!-- play -->

Think of TURNSTILE’s two wires as a dial. Each wire can be high or low, which gives the dial four positions. Changing one wire moves the dial one place clockwise for a 1 or back for a 0.

A computer stores the character `7` as eight bits, `00110111`. TURNSTILE sends a `7` in eight steps, starting with the bit on the right.

A full turn forward starts the message and a full turn back ends it. The reader looks for the start only after a pause, so four 1s later on don’t confuse it. After three 0s in a row, the sender adds a step forward so the data can’t look like the ending.

TURNSTILE expects evenly spaced steps, so the reader rejects a late one. **How do you know each new program you load into Chronium will keep time?**

A delay can be harder to spot with an ordinary serial reader. Let’s send a character over one wire using a protocol called UART. The reader looks at set times, once per bit, so a late change can give it the wrong letter. There’s no check number here to catch the mistake.

Before we try Chronium’s program, I’ll use ordinary firmware, the code a device runs. It sends the eight bits of a byte one at a time.

Send an `A` and you get an `A`, but send a `7` and you get a `w` with no warning. In simulation, the reader misreads 37 of the 256 possible bytes. [Try it on the site](https://jeddfadhley.github.io/protocol-emulator-asic/judges.html).

The sender branches, taking one path for a 1 and another for a 0. The reader expects 8 steps per bit, but each 1 takes an extra step. The delays add up until the reader sees the previous bit again. **If the data picks the path, it can pick the time too.**

Once you know where the fault is, you can fix it by changing a five to a four. That holds the wire high for one step less, so every byte arrives intact.

If this were the only program you’d ever run, you wouldn’t need Chronium. But each new protocol needs a new program, with its own paths to count. Nobody tells you which one is late.

You can miss the fault even if you try every byte. In simulation I set both ends to 14 steps per bit and ran the original sender. A 1 still took 15, yet all 256 bytes arrived intact.

A reader whose clock runs 2% fast looks a little earlier and misreads 36 of them. Your `7` turns into a `w` again, with no warning. The fault isn’t in the clocks, since the same reader gets every byte right when the sender follows one path.

In video, one start signal covers a whole line of 128 pixels, so the delays add up and bend the picture.

Chronium’s UART program avoids the delay by taking the same path for a 1 and a 0. One instruction copies the bit to the pin where the wire connects. The bit decides whether the pin changes, and the program decides when it can.

A Raspberry Pi Pico could run this sender too, with the same kind of single-path loop. Each of Chronium’s three engines holds 512 instructions, while every four pin programs on a Pico [share 32](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf). That gives a Chronium pin program room to calculate checksums and stop waiting for a missing reply.

Chronium’s timing tool shows where the data could make the program write to a pin earlier or later. Here it points to the line at fault.

The tool has been tested, but there’s no proof it always works. For each of the 17 shipped programs it passes, a separate solver [proved the answer right](certify-results.md).

I also have two timing proofs for the chip design itself. In any program, each instruction takes exactly the time written beside it, plus any waiting. That’s [proved for one engine](verification.md#pin-timing-is-fixed-by-the-program).

The other proof says that **if no branch or wait depends on the data**, the data can’t change when a pin write happens. Of the 48 shipped programs that drive pins, 17 follow that rule. Nearly all the others need the data to set their timing. The tool flags TURNSTILE’s program too, so this proof doesn’t cover it.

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

To see what else Chronium could send, I used sigrok, an open-source toolkit for reading recorded signals. I tried all 68 raw signal decoders, covering 61 protocols and seven measurements such as counting pulses.

Each agent got the manual, the tools and a task sheet for one decoder. Its program had to run on the simulated hardware (RTL) without help from the host computer. To pass, it had to send a message sigrok could read back.

<!-- round5-grid -->

*Of the 68 transmitters, 65 passed (green). Two failed in hardware simulation (pink crosses) and one needed host help (orange plus).*

The `spi` program that failed was a blind submission, separate from the SPI program that ships with the project.

Send [a CAN frame](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=can) or [LED colours](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=ws2812), then load the Sega Dreamcast’s [Maple Bus](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=maple) program into the same simulated chip.

The agents might have remembered published protocols. For the test that included TURNSTILE, Claude sessions unfamiliar with Chronium [invented new ones](writeup.md#protocols-nobody-had-published) after I froze the design.

Of the 30 picked in a public draw, Claude agents passed 27 and GPT agents passed 23. The other ten attempts sent or read the right messages, but their host computers built lookup tables for them.

I also ran Chronium on an FPGA, a reprogrammable chip, where it exchanged data with real devices over all nine competition protocols.

UART reception failed at the highest speed I tested when four stray bytes arrived along with the message. [Glitches on the pin](uart-rx-limits.md) are the likely cause, though that’s unproven.

[PS/2 failed once](writeup.md#measured-on-an-fpga-board), then passed when I ran it again. I’d made a typo and the board’s keyboard chip most likely lost a command.

## Where next?

| To find | Open |
|---|---|
| How it works | [The write-up](writeup.md) builds that UART program one tick at a time, then explains the proof. |
| Where it stops | [Every limit](writeup.md#limits), including the failures |
| The competition entry | [Requirements and answers](asked-where.md), [how AI was used](ai-usage.md) |
| Your own program | [Playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html), [instruction set](isa.md), [programming guide](programming.md) |
