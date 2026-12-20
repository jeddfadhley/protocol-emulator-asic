# Why Chronium?

Chronium is my chip for the Jane Street × Tiny Tapeout competition. A protocol is the set of rules two devices use to talk. Load a short program, and Chronium speaks a new one.

So could it learn a protocol that didn’t exist when I designed it? After I froze the design, a Claude agent invented one called TURNSTILE. Two other agents, one Claude and one GPT, got its rules and Chronium’s manual. Both [wrote a program](../stranger/f04b-inv-claude/turnstile_tx.pasm) that passed. No chip has been made yet, so this was in simulation.

TURNSTILE was one of 30 invented protocols. Claude agents [passed 27](writeup.md#protocols-nobody-had-published) and GPT agents passed 23. On 68 real signals, **65 passed**. I’d predicted 50.

<!-- play -->

TURNSTILE treats two wires as a dial. Each wire can be high or low, so there are four positions in a circle. One wire changes to move one place. A step clockwise is a 1 and a step back is a 0.

A computer’s code for a `7` is eight bits, `00110111`, so a `7` is eight steps, the last bit first. A full turn forward starts the message and a full turn back ends it. The reader only looks for that first turn after a pause, so four 1s later on don’t confuse it. If your data has three 0s in a row, the sender adds one step forward, so it can’t look like the ending. The steps come at an even pace, so the reader refuses a late one.

So Chronium can learn. Now the second question: does each new program keep time?

An ordinary serial reader just looks at the wire at set times. A late change can give it the wrong letter. Here’s a signal with one wire and no check number to catch a mistake.

I’ll start with ordinary firmware, the code a device runs. Chronium’s program comes later.

This UART sender puts a byte on one wire, sending its eight bits in turn. The reader looks once per bit. The sender branches, taking one path for a 1 and another for a 0. A 1 takes one extra step.

Send an `A` and an `A` arrives. Send a `7` and you get a `w`, with no error reported. In simulation, 37 of the 256 possible bytes arrive wrong.

Why? The reader expects 8 steps per bit. **If the data picks the path, it can pick the time too.** The delays add up until the reader sees the previous bit. [Try it on the site](https://jeddfadhley.github.io/protocol-emulator-asic/judges.html).

Chronium’s UART program takes the same path for a 1 or a 0. One instruction copies each bit to the pin where the wire connects. The bit decides whether the pin changes. The program decides when it can.

Couldn’t you fix the first sender by hand? Yes. Shorten that path and every byte arrives intact. If it were the only program you’d ever run, you wouldn’t need Chronium. But every new protocol needs a new program, with its own paths to count, and nobody tells you which one is late.

Would you always spot it? In simulation I set both ends to 14 steps per bit. A 1 still takes 15, yet all 256 bytes arrive right. A reader whose clock runs 2% fast looks a little earlier and misreads 36 of them. Your `7` turns into a `w` again, with no warning. With one path it misreads none. In a line of video, with one start signal for 128 pixels, the delays bend the picture.

You could use a Raspberry Pi Pico for this sender. It can send each bit with the same kind of single-path loop. So what does Chronium add? Room for bigger jobs: each engine holds 512 instructions, and every four of a Pico’s pin programs [share 32](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf). A Chronium pin program can also calculate checksums and stop waiting for a missing reply.

And a check on its timing. Chronium’s tool shows where changing the data could move a pin write. Here it points to the line at fault. The tool itself is tested, not proved. So for each of the 17 shipped programs it passes, a separate solver [proved the answer right](certify-results.md). Beneath it are two proofs on the chip’s own design. In any program, every instruction takes exactly the time written beside it, plus any waiting. That’s [proved for one engine](verification.md#pin-timing-is-fixed-by-the-program). And **if no branch or wait depends on the data**, the data can’t move a pin write. 17 of the 48 shipped programs that drive pins follow that rule. Nearly all the others can’t, because their job needs the data to set the timing. The tool flags TURNSTILE’s program too, so the proof doesn’t cover it.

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

To see how far that goes, I used all 68 raw signal decoders in sigrok, an open-source toolkit for reading recorded signals. They cover 61 protocols and seven measurements, such as counting pulses.

Each agent got the manual, the tools and a task sheet for one decoder. Its program had to run on the simulated hardware (RTL) without help from the host computer. Could sigrok read the message back?

<!-- round5-grid -->

*Of 68 transmitters, 65 passed (green), two failed in hardware simulation (pink crosses) and one needed host help (orange plus).*

The failed `spi` was a blind submission. The project ships a different SPI program.

Send [a CAN frame](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=can) or [LED colours](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=ws2812). Then load the Sega Dreamcast’s [Maple Bus](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=maple) program into the same simulated chip.

Could the agents have remembered the protocols? After I froze the design, Claude sessions unfamiliar with Chronium [invented new ones](writeup.md#protocols-nobody-had-published). A public draw picked 30. Claude agents passed 27 and GPT agents passed 23. The other ten attempts sent or read the right messages, but their hosts built lookup tables for them.

On an FPGA, a reprogrammable chip, Chronium exchanged data with real devices over all nine competition protocols. Receiving UART failed at the highest speed I tested: the message arrived, but so did four stray bytes. [Glitches on the pin](uart-rx-limits.md) are the likely cause, not proven. [PS/2 failed once](writeup.md#measured-on-an-fpga-board), then passed on a rerun. I made a typo, and the board’s keyboard chip most likely lost a command.

## Where next?

| To find | Open |
|---|---|
| How it works | [The write-up](writeup.md) builds that UART program one tick at a time, then explains the proof. |
| Where it stops | [Every limit](writeup.md#limits), including the failures |
| The competition entry | [Requirements and answers](asked-where.md), [how AI was used](ai-usage.md) |
| Your own program | [Playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html), [instruction set](isa.md), [programming guide](programming.md) |
