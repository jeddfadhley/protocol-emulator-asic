# lfast on PEMU

**Claimed grade: pass.** One caveat: about 0.55 % of random frames cannot be
read by the sigrok decoder, whatever the transmitter does (see below). That
gives a run of 8 frames about a 4 % chance of failing.

Judge's last output line (`python3 stranger/judge.py lfast`):

    lfast: PASS  (14014 clocks, decoder lfast)

`--export` also works, but I could not run the second judge (the real
sigrok-cli) because sigrok-cli is not installed on this machine.

## Firmware

`lfast_tx.pasm`: **17 instructions** (9 run once at start-up, 8 in the frame
loop). It runs on engine 0 and drives pin 8 (`uo_out[0]`). The line idles low.

- At start-up the program builds the sync pattern 0xA84B in Y from 5-bit
  `set` immediates shifted through the ISR (10101 00001 00101 1).
- For each frame: `pull` reads the frame length. Then `mov osr, y` loads the
  sync pattern, and a 2-instruction loop (`out pins,1` / `jmp x--`) sends
  every bit MSB first: the 16 sync bits, then the header and payload bits.
  Autopull fetches the header and payload words. A bit is 2 ticks. With
  CLKDIV=4 that is 10 clocks, or 5 Mbit/s at 50 MHz, which is LFAST's
  low-speed rate.
- After the frame it drives the sleep bit (0, "no sleep") and holds the line
  low for 24 bit times. The decoder needs this gap: it ends a frame through
  its own timeouts, which can be up to 16 bit times.

## What the host does besides feeding data

- It packs the header byte and payload bytes MSB first into 16-bit FIFO words.
- Before each frame it pushes one word: the frame length in bits minus 1
  (16 + 8 + 8·size − 1). This is a byte count. The host computes no checksum
  or encoding.
- It does not set the idle level. The pin is low after reset.
- The sync pattern, sleep bit, bit timing and inter-frame gap all come from
  the firmware.

Each frame's content comes from rng: the size code (all 8 sizes, 1 to 64
bytes), a data channel A–H, the CTS bit and the payload bytes. The returned
texts are the payload bytes in hex, which is the decoder's `payload`
annotation class.

## The decoder limitation (why it is not a guaranteed pass)

When the decoder finds the sync pattern, it sets an edge timeout of 9.4 bit
times. It keeps that timeout until it has processed the first payload bit.
If the line holds one level for 10 or more bits, starting at an edge in the
header or at the header/payload boundary, the timeout fires. The decoder then
treats it as end-of-frame: it resets and loses the frame, and it gives
"Wrong Sync" warnings when it tries to resync on the following data. One
example is header CTS=1 followed by payload 00 01: the payload starts with
15 zeros.

I wrote a predictor for this condition. On 300 seeds it matched every
failure exactly: 13 runs failed, and in each one a frame met the condition.
No run failed for any other reason. Over 100k random frames, the rate is
0.55 %.

LFAST has no bit stuffing, so any faithful NRZ transmitter would produce the
same waveform for these frames, and the chip cannot fix it. I decided **not**
to resample or alter the rng messages (for example by choosing CTS from the
data, or rejecting bad frames), because that would mean picking easy
messages. So if the final seed draws one of these frames, the verdict will be
FAIL, and the reason is the one given here.

## What was hard, missing or unclear in the manual

- isa.md §2.4 / §3 PUSH/PULL: the text does not say directly whether an
  explicit blocking `pull` still works when autopull is on, or that it throws
  away leftover OSR bits. I assumed it replaces the OSR and resets the count,
  and the model confirmed this. I rely on it to drop the padding bits at the
  end of a frame.
- isa.md §3 MOV destinations: `mov osr, isr` sets the OSR count to 0, which
  means "full". That is clear, but the word "count" means the number of bits
  already shifted out, the opposite of what it means for the ISR. I had to
  read it twice.
- isa.md §4 STATUS: the PC is split ([4:0] and bit 15). Fine, but easy to get
  wrong when polling for "engine idle at label".
- Not the manual: the decoder's timeouts, not the chip, set the limits here.
