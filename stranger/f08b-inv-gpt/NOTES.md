# SWL-4 transmitter

**Claimed grade — pass.** Engine 0 runs `swl4.pasm`, 37 assembled instructions
in one page. It generates the entire waveform and the check byte.

## Host and buffering

I interpreted the list length as message metadata. It lets the engine
distinguish arbitrary byte strings without reserving a delimiter. Each
`send` writes the length and the unchanged bytes to successive packet RAM
words, using B + 1 writes of the B + 4 allowed. The length stays internal.

I chose to queue the whole batch because the capture spans all calls and
TASK.md sets no deadline for an individual `send`. At most 16 × 17 = 272
words fit easily in the 1,024-word RAM. In `finish`, the host reads the
advanced RAM address for the word count, starts wide TX DMA with two writes
and waits for one RX acknowledgment. An empty batch needs no DMA. This
keeps SPI latency out of both the pulses and the intermessage gaps. By
the end of the check byte, DMA has had hundreds of clocks since the last
payload pull to refill the FIFO if another record exists. The engine
acknowledges only when the FIFO is empty and all four outputs are low.

## Firmware decisions and manual feedback

- The hardest part was deriving XOR from the CRC unit in ISA §2.3. With
  the check in bits 15..8 and polynomial 0x0100, one bit b updates the
  upper byte to rol8(c, 1) XOR b. The engine seeds 0xA5 each message.
  Each payload word starts with eight zero bits. Discard seven together
  and feed the eighth to rotate once. Then feed the byte MSB first.
  Those eight rotations restore the orientation and XOR the eight
  incoming bits into their correct positions.
- ISA §2.3 describes one-bit feeds. I took that to exclude **all** wider
  OUTs, including the seven-bit discard and four-bit nibble extraction.
  That distinction matters here and would be useful to state explicitly.
  I confirmed it in `sw/pemu/model.py` and in the traces. ISA §§2.4 and 3
  also let the OSR count test distinguish the two nibbles at threshold 8
  with autopull off. Each MOV to OSR resets that count.
- The burst example in Programming, “Tips”, mentions the short DMA form.
  I used ISA §3a and `sw/pemu/hostapi.py` to select `dma_wide` because the
  short form wraps at 128 words and count 255 means continuous transfer.
- I targeted exact nominal timing. At CLKDIV 0, every path updates data
  30 clocks after a fall and raises STB 30 clocks later within a frame.
  ISA §2.5 says a cancelled jump keeps its delay, giving 20 + 1 + 19
  clocks high, plus 32 + 8 when the saved nibble MSB is set. After the
  last fall the data clears at +30, the program wraps at +435 and the
  next rise is at +500.

## Verification

From the repository root run `python3 -B stranger/f08b/check.py`. It calls
`stranger/kit/run_tx.py` with the default tail and checks the host rule.
It reconstructs the four-wire samples starting at the reported setup
return, pairs STB edges, groups pulses, decodes bytes and recomputes the
rotate-XOR in Python for comparison. It checks both idle endpoints, the
final 250-clock minimum, pulse counts, exact widths and low times, and
every data transition including the return to zero. Requiring the exact
transition list also checks the keep-out and minimum edge spacing.

All 21 model runs passed, covering 320 messages and 2,960 pulses. Cases
included idle, lengths 1..16, the worked example (check 0x49), all 256
single-byte messages, and full batches of ascending, zero and 0xFF bytes.
The longest run took 182,496 clocks including the 100,000-clock tail.

In a separate model check I stretched each host read and write to 220
clocks by inserting idle cycles before the access. For the full ascending
batch, all 1,584 pin changes matched the ordinary model run relative to
the first change, and all four output enables stayed set. This simulated
host latency only. I did not run RTL or the hidden decoders.
