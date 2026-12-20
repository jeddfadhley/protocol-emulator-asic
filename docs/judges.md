# Why Chronium?

Chronium is the chip I designed for the Jane Street × Tiny Tapeout competition. A protocol is the set of rules two devices follow when they talk. You can teach Chronium a new one by loading a short program.

Take TURNSTILE, which a Claude agent invented after I froze the design. Two other AI agents, one Claude and one GPT, got a task sheet with the rules, Chronium’s manual and its tools. [Claude’s sender](../stranger/f04b-inv-claude/turnstile_tx.pasm) used one engine. [GPT’s](../stranger/f04b-inv-gpt/NOTES.md) used two, one to time each step and one to change the wires. Both passed in simulation. No chip has been made yet.

Across 30 invented protocols including TURNSTILE, Claude agents [passed 27](writeup.md#protocols-nobody-had-published) and GPT agents passed 23. In simulation, senders for **65 of 68** signal decoders passed, more than the 50 I’d predicted.

<!-- play -->

Think of TURNSTILE’s two wires as a dial. Each wire can be high or low, which gives the dial four positions. Changing one wire moves the dial one place clockwise for a 1 or back for a 0.

A computer stores the character `7` as eight bits, `00110111`. TURNSTILE sends a `7` in eight steps, starting with the bit on the right.

A full turn forward starts the message and a full turn back ends it. The reader looks for the start only after a pause, so four 1s later on don’t confuse it. After three 0s in a row, the sender adds a step forward so the data can’t look like the ending.

TURNSTILE’s steps come 50 clocks apart, and the reader rejects a gap outside 43 to 57. **How do you know each new program you load into Chronium will keep time?**

A delay can be harder to spot with an ordinary serial reader. Let’s send a character over one wire using a protocol called UART. The reader looks at set times, once per bit, so a late change can give it the wrong letter. There’s no check number here to catch the mistake.

Before we try Chronium’s own program, I’ll run a sender written the way firmware usually is. Firmware is the code a device runs, and this sender runs on the same model of Chronium. It sends the eight bits of a byte one at a time.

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

I also have two timing proofs for the chip design itself. In any program, each instruction that completes takes exactly the time written beside it, plus any waiting. That’s [proved for one engine](verification.md#pin-timing-is-fixed-by-the-program).

The other proof says that **if no branch or wait depends on the data**, the data can’t change when a pin write happens. Of the 48 shipped programs that drive pins, 17 follow that rule. In most of the others, the data, a length or another device sets the timing. The tool flags TURNSTILE’s program too, because its extra steps make some messages longer. In the sender’s own tests, every step still came 50 clocks after the last, but this proof doesn’t cover it.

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

To see what else Chronium could send, I used sigrok, an open-source toolkit for reading recorded signals. I tried all 68 raw signal decoders in the version I used. They cover 54 protocols, six signal formats and seven measurements such as counting pulses. Two of them read NEC infrared.

Each agent got the manual, the tools and a task sheet for one decoder. The host computer could load the program and pass on each message’s fields, but do no protocol work. To pass, the program’s messages had to reach sigrok within timing and host limits, on the model and the simulated hardware (RTL).

<!-- round5-grid -->

*Of the 68 transmitters, 65 passed (green). Two failed in hardware simulation (pink crosses) and one needed host help (orange plus).*

The `spi` program that failed was a blind submission, separate from the SPI program that ships with the project.

Send [a CAN frame](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=can) or [LED colours](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=ws2812), then load the Sega Dreamcast’s [Maple Bus](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=maple) program into the same simulated chip.

The agents might have remembered published protocols. For the test that included TURNSTILE, Claude sessions unfamiliar with Chronium [invented new ones](writeup.md#protocols-nobody-had-published) after I froze the design. Each was one-way, on up to four wires.

Of the 30 picked in a public draw, Claude agents passed 27 and GPT agents passed 23. Both passed all 15 sending tasks. The other ten attempts were receivers that read the right messages, but their host computers built lookup tables for them.

I also ran Chronium on an FPGA, a reprogrammable chip, where it exchanged data with real devices over all nine competition protocols.

UART reception failed at the highest speed I tested when four stray bytes and one receive overflow came along with the message. [Glitches on the pin](uart-rx-limits.md) are the likely cause, though that’s unproven.

[PS/2 still counts as a failure](writeup.md#measured-on-an-fpga-board), though data moved both ways. I mistyped a word, and a keyboard light command got no reply. The next run passed before I’d explained that second fault.

## Where next?

| To find | Open |
|---|---|
| How it works | [The write-up](writeup.md) builds that UART program one tick at a time, then explains the proof. |
| Where it stops | [Every limit](writeup.md#limits), including the failures |
| The competition entry | [Requirements and answers](asked-where.md), [how AI was used](ai-usage.md) |
| Your own program | [Playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html), [instruction set](isa.md), [programming guide](programming.md) |
