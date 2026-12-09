# LPC on PEMU: notes

**Claimed grade: pass**

Judge's last output line (local stand-in judge):

    lpc: PASS  (2149 clocks, decoder lpc)

I also checked every annotation class (start, cycle-type, addr, tar1, sync,
data, tar2) on 30 other rng seeds. All were correct and none had a warning.
The second judge (real sigrok-cli) could not run here because `sigrok-cli`
is not installed in the sandbox. `--export` works, but `pemu.sigrok_cli
compare` fails with FileNotFoundError. The decoder's `wait()` conditions
only use the 6 required channels, so I expect the same result there, but I
have not checked it.

## Firmware

- `lpc_host.pasm` is the LPC host (controller) on engine 0. It has **24
  instructions**.
  - Pins: LAD0-3 are uio 0-3, LFRAME# is uio 4, LCLK is uio 5 (side-set).
  - One LCLK period is 8 clocks (6.25 MHz at 50 MHz): 4 low and 4 high.
    LAD and LFRAME# only change while LCLK is low.
  - The firmware drives START, CT/DR and the address (4 or 8 nibbles, most
    significant first, counted in X). It then drives TAR 1111 and releases
    LAD for TAR cycle 2 with `set pindirs`. The released uio pins read as
    pulled up, like LPC's pull-ups.
  - It keeps clocking through SYNC, the 2 DATA clocks and TAR. It samples
    the two data nibbles on the rising edges (`in pins,4` with IN_RIGHT and
    `in null,8`), pushes the byte to the host, and drives the idle 1111
    again.
  - The clock stops (high) while the engine waits for the next cycle with
    `pull`.

## What the host does

- Before starting, it sets PIN_OUT and PIN_OE for the idle levels.
- For each cycle it feeds one control word (`CT/DR << 12 | address
  nibbles - 1`) followed by the address words.
- It reads back the data byte that the firmware sampled, and checks that it
  matches the byte the target sent.
- The host computes nothing that the protocol needs.
- The other side of the bus (the target) is a device model in attempt.py
  (`LpcTarget`). It pulls LAD low (open drain) to send SYNC = Ready (0000),
  the data byte low nibble first, and TAR. Its state machine follows the
  host's cycle and records which CT/DR and address it received. The
  scenario asserts that these match what was sent.
- Messages: 16 cycles. Each is randomly an I/O read (16-bit address) or a
  memory read (32-bit address), with a random address and a random reply
  byte, all from rng. The checked class is `addr`.

## Decisions and things that were unclear

1. **The decoder's START timing, a quirk of the decoder and not real LPC.**
   - The decoder enters GET START at the first rising edge with LFRAME#
     low. It then reports as START the LAD value at the next rising edge,
     and moves on only when that edge has LFRAME# high.
   - In real LPC, that edge already carries CT/DR, so a waveform that
     follows the spec exactly decodes one nibble out of step.
   - I followed the task ("exactly as the decoder reads it"). LFRAME# is
     low for one clock with LAD = 0000, and LAD stays 0000 for one more
     clock after LFRAME# goes high. The target model frames cycles the
     same way.
2. **Only read cycles.**
   - The decoder's field order is START, CT/DR, ADDR, TAR, SYNC, DATA,
     TAR, which is the read order. LPC writes send DATA before TAR/SYNC,
     so the decoder would misread them.
   - DMA cycle types crash the decoder (no address nibbles gives a
     negative shift).
   - Its SYNC handling accepts exactly one SYNC clock, so I added no wait
     states.
3. **The decoder's `oldlclk` is not updated on a rising edge.** Because of
   this, any later pin change while LCLK is still high counts as another
   rising edge. All changes (the host's and the target's) therefore happen
   while LCLK is low.
4. **Manual:**
   - It was enough for this protocol. The section 1 synchronizer timing
     ("two clocks after") left me unsure whether sampling on the rising-edge
     tick was safe. The target changes LAD 1 clock after the falling edge,
     which leaves 3 clocks before the rising edge, and the read-back check
     confirms the margin.
   - Section 1 says that released uio pins read as pulled up. It does not
     say that devices on the bench can only pull low (open drain). I found
     that in `sw/pemu/periph.py` `resolve`.
   - The isa.md pin-write section says "engine 1 wins over engine 0", while
     the revisions note lists the order of all three engines. This did not
     matter here, because only one engine is used.
