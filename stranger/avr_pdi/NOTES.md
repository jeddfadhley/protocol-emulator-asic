# avr_pdi on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py avr_pdi`):

    avr_pdi: PASS  (9548 clocks, decoder avr_pdi)

I also ran it under 40 other seeds (a throwaway script in $TMPDIR that replaced
`judge.beacon_for`): 40/40 PASS. The second judge could not be run here.
`judge.py --export` works, but `python3 -m pemu.sigrok_cli compare` fails with
`FileNotFoundError: 'sigrok-cli'` because sigrok-cli is not installed in this
sandbox. So only the stand-in decoder has judged this attempt.

## Firmware

`pdi_tx.pasm`, one program on engine 0: **23 instructions**.

- PDI_CLK (the decoder's `reset` channel) is pin 8 (uo_out[0]) and is
  driven by side-set. PDI_DATA is pin 0 (uio[0]), which can be released.
- Each byte is one frame of 12 clock periods: start 0, 8 data bits LSB first,
  even parity, stop 1, and one idle 1 (PDI's second stop bit). DATA changes
  while CLK is low, and the decoder samples it on the rising edge. The idle
  bit gives the last stop bit a falling edge after it. Without that edge the
  decoder never finishes the frame.
- **Parity is computed on chip.** The CRC unit runs as a 1-bit CRC
  (`CRCPOLY = 0x8000`, `CRC_OUT`), so after the 8 `out pins, 1` steps
  CRC[15] is the XOR of the data bits. `mov osr, ::crc` moves it to bit 0, and
  `out pins, 1` sends it.
- If the host word has bit 15 set, the engine runs a receive slot: it
  releases DATA (`set pindirs, 0`, so the pull-up holds the line high) and
  clocks 12 periods. That lets the target answer LDS/LD/LDCS.
- While the FIFO is empty, CLK stays high and stops.

## What the host does besides feeding data

- Setup: sets the idle levels of CLK and DATA high (PIN_SET) and drives DATA
  (PIN_OE).
- Pushes one word per frame: the bytes of each instruction, plus one
  receive-slot word (0x8000) for each byte the target returns.
- **The target's replies** come from `PdiDevice` in attempt.py, a scripted
  stand-in for the ATxmega. It counts falling CLK edges, and in the receive
  slots it pulls DATA low for the 0 bits of a reply frame (random reply data
  from rng). It does not decode the instructions; attempt.py tells it which
  slots carry replies. This is the "other side" stimulus that the task allows.
- The host computes nothing that the protocol needs: no parity and no
  checksum. Expected texts are built in attempt.py to match the decoder's
  text format.

## Messages

Each run sends 14 random PDI instructions from rng. All 8 opcodes can
appear: LDS and STS with random address and data widths of 1-4 bytes, LD and
ST with any pointer mode, LDCS and STCS with any of the 16 registers, and KEY
(8 bytes). A REPEAT (1-4 bytes wide, count 0-4) is always followed by an LD or
ST that moves count+1 items. The annotation class is `cmd-data`: one text per
instruction, for example `STS 0x1234 0xab`.

## Hard, unclear or decided

- The manual was enough. The side-set, `skip`, `pindirs` and CRC sections
  (isa.md 2.1, 2.3, 2.5) were clear. I worked out the parity trick from the
  CRC formula in isa.md 2.3; the manual lists no 1-bit example. Section
  order in isa.md is odd (2.6 comes before 2.4), but nothing is missing.
- Decided: a REPEAT is always followed by LD or ST. The decoder keeps a
  REPEAT count until the next LD/ST, so another instruction in between
  would still be decoded correctly, but real PDI applies the count to the
  next instruction. Keeping them adjacent avoids an expected text that does
  not match the real protocol.
- Decided: no BREAK or PDI enable sequence is sent. The decoder ignores the
  enable phase. Its BREAK end test compares `bitval == '0'` (a string with
  an int), so a BREAK ends after one more bit, and I avoided BREAKs.
  Frames never contain 11 zeros in a row, because every frame has a stop bit.
- Timing: the decoder uses only clock edges. CLKDIV = 1 gives 4 clocks per
  half period (2 ticks of 2 clocks), so PDI_CLK is 6.25 MHz at 50 MHz,
  under the roughly 10 MHz that ATxmega PDI allows. CLK's high phase gets
  longer while the engine waits for data; PDI is synchronous, so that is
  allowed.
