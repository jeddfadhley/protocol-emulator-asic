# AVR XMEGA PDI monitor

**Claimed grade — pass.** Engine 0 runs `pdi.pasm`, 112 assembled 16-bit
instructions (64 on page 0 and 48 on page 1, counting `ljmp` as two).
Engines 1 and 2 are unused. The program never drives a pin.

## What crosses the host interface

The firmware finds starts, samples all eight bits, skips parity and stop
time, dispatches on the opcode and counts bytes separately for each address
and data item. It shifts the first byte into the low half of each completed
word. It zero-extends an odd final byte before pushing, so two fields never
share a word.

Each message starts with a word containing the instruction in bits 7–0,
actual data width in bytes in 11–8, and actual address width (zero if
absent) in 15–12. LD and ST also get two words giving the number of
additional items, zero for an ordinary transfer. Then come the address if
present and the data items, least significant word first.

The firmware saves REPEAT operands in the two CRC halves with automatic
CRC updates off. It decrements this 32-bit counter with borrow after each
item that has a successor. The last item sees zero and ends the message.
The host needs no state from the previous instruction. It splits headers,
maps opcode numbers to names, joins field words with shifts and OR, and
puts the items in order.

## Timing and buffering

* At 50 MHz and CLKDIV 0, either phase lasts at least 0.4 × 864 / 20 =
  17.28 clocks before quantization. DATA settles at least 245.6 ns before
  the rise even at 100 ns lag. CLK and DATA pass through the same two
  synchronizer stages. The instruction after the high wait samples DATA,
  one tick into the synchronized high phase. The bit loop reaches the next
  low wait three ticks after the rise.
* The longest path from the first stop rise back to the low wait takes
  37 clocks, including the LD/ST header and both counter words. Even with
  varying duty, the earliest next start rise is at least 0.4 + 1 + 0.4
  minimum periods later (77.76 clocks before quantization). The search may
  see the second stop as idle or miss it safely. It ignores any number of
  high bits, so the enable sequence and both directions of transfer need no
  special timing. I rely on the specified valid frames and absence of BREAK.
  There is no parity or stop error reporting.
* RX DMA streams through the 1,024-word packet RAM. The largest burst is
  three pushes into a four-word FIFO, with hundreds of clocks between
  characters. The host checks the DMA write pointer after at most 100,000
  clocks of waiting between batches. At 223 clocks per read, even a batch
  of 500 words plus a pointer read takes under 112,000 clocks. In 212,000
  clocks fewer than 415 characters can finish at 12 × 864 ns each, plus
  at most 34 extra counter words over the whole session. Thus starting
  empty, each batch stays below 500 words and cannot lap the host.
* With B wire characters and M messages, at most B + 2M words are produced.
  Pointer reads cost at most two plus the signal duration in clocks divided
  by 100,000, including lead and settling time. Even allowing 14 bit times
  per character and 140 more per message for guard and idle, this fits
  4(B + 4M) + 64 reads. There are zero receive-time writes.

## Checks

I generated the sender independently from TASK.md in `sender.py`. It
serializes little-endian fields, adds start, parity and stops, applies
guard time after reads, and rounds transition times up to the next 20 ns
sample. I used `stranger/kit/run_receive.py` with randomized initial SRAM
(`PEMU_MEMINIT=random:39`). All 15 runs below returned the exact lists
and reported rules OK.

| Session | Timing and host | Result per run |
| --- | --- | --- |
| All opcodes, all count widths, all pointer modes, zero and nonzero repeats, seed 78 | Each of fast-early, fast-late, slow-early, slow-late and mixed, each with normal host and `--slow 220` | 17/17, 71 reads of 672 |
| Every CTRL guard setting, seed 456 | mixed, `--slow 220` | 16/16 |
| Every address/data width pair, seed 456 | separate LDS and STS sessions, mixed, `--slow 220` | 16/16 each |
| LDCS only, seed 456 | mixed, `--slow 220` | 12/12 |
| REPEAT 1111 followed by 1,112 one-byte LD items and later messages, seed 45 | fast-early, `--slow 220` | 17/17, ring wrapped, 1,181 reads of 5,096 |

Fast uses 864 ns and minimum gaps, slow uses 1167 ns and maximum gaps.
Early uses 40% high with zero DATA lag, late uses 60% high with 100 ns
lag. Mixed independently varies the period over 950–1050 ns, high fraction
over 40–60%, lag over 0–100 ns and gaps over the allowed ranges. Guards
range from 2 to 128 bits. For example, from the repository root run

```sh
python3 -B stranger/avr_pdi/sender.py fast-early --case long --seed 45
PEMU_MEMINIT=random:39 python3 -B stranger/kit/run_receive.py avr_pdi \
  stranger/avr_pdi/SIGNAL.txt stranger/avr_pdi/MSGS.json --slow 220
```

Separately, I drove the model through just the first two ST items after
REPEAT 0x10000, 0x80000001 and 0xffffffff. I inspected the CRC halves in
this firmware-only test and saw 0xfffe, 0x7fffffff and 0xfffffffd
respectively. These were prefix checks of borrow and high bits. I did
not simulate those entire transfers or run RTL.

## Manual observations and decisions

* ISA §1 and §3, “WAIT sources”. With IN_BASE on DATA (9), CLK (8) would
  need relative index 15. The edge form only has three index bits. I used
  consecutive low/high waits on absolute GPIO 8 to qualify each rise.
* ISA §2.3 and §4, “Restart”. The CRC swap was useful for storing a wide
  count. Restart preserves both halves. I enabled the 32-bit configuration
  to have the setup helper explicitly initialize both halves to zero.
* ISA §3, “Program memory and pages”, and Programming, “Assembler”.
  A computed dispatch needs an exact table location. I found no page
  alignment directive in the syntax list, so I placed the table immediately
  after 64 words and check its assembled address in setup.
* Programming, “Host side”, shows register sequences. I used
  `sw/pemu/hostapi.py` for the async setup, wide DMA and start calls.
  TASK.md left the lead time in `info["clocks"]` ambiguous. The supplied
  runner includes the 2,000 clocks, so I wait through that duration once
  plus 64 clocks for settling. The task gives no small cap on REPEAT,
  which is why I drain during capture.
