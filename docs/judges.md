# Why Chronium?

Chronium is a programmable protocol chip, designed for fabrication on Tiny Tapeout, and this is its entry to the Jane Street × Tiny Tapeout competition. It learns a new protocol when you load a short program. Before the chip, try the problem it was built for.

<!-- play -->

The sender below is written the way firmware usually is. It is not Chronium’s program.

It sends one byte down a wire, and the reader at the far end looks once per bit. The sender takes one path for a 1 and another for a 0, and the path for a 1 has one extra step. Send an `A` and an `A` arrives. Send a `7` and you get a `w`, with no error. In simulation, 37 of the 256 possible bytes arrive wrong.

Does one late step matter? Often it doesn’t. This sender has only 8 steps per bit, and with 14 or more no byte is misread. You could also pad the short path by hand, as long as you remember to do it on every path.

**If the data picks the path, the data picks the time.** [Try it on the site](https://jeddfadhley.github.io/protocol-emulator-asic/judges.html).

Chronium’s UART program never asks whether a bit is a 1 or a 0. One instruction puts the next bit on the pin, and the same steps run for every byte. So the data decides whether the pin changes, and the program decides when it can.

Isn’t that just padding the short path in hardware? Padding keeps two paths and makes them equal, so you have to balance them again after every change. Here there’s only one path, so there’s nothing to balance.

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

## Where next?

| To find | Open |
|---|---|
| How it works | [The write-up](writeup.md) builds that UART program one tick at a time, then explains the proof. |
| Where it stops | [Every limit](writeup.md#limits), including the failures |
| The competition entry | [Requirements and answers](asked-where.md), [how AI was used](ai-usage.md) |
| Your own program | [Playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html), [instruction set](isa.md), [programming guide](programming.md) |
