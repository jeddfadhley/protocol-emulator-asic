# Examiner notes: aud (Renesas/Hitachi Advanced User Debugger, branch trace)

## Sources
- Renesas SH7058 Hardware Manual, REJ09B0046 (the document the decoder's
  docstring names): section "Advanced User Debugger (AUD)" (pin functions:
  AUDCK, AUDSYNC, AUDATA3-0, AUDMD, AUDRST; branch trace mode; output
  formats) and "Electrical Characteristics", AC characteristics, AUD timing.
  No network here: everything is from memory of that manual. I cite sections
  by title because I am not sure of the section numbers in every revision.
- The decoder (decoder/aud/pd.py) only to learn what it reads: rising edges
  of AUDCK, AUDSYNC high + command nibble 8/9/A/B, then nibbles with AUDSYNC
  low, lowest first, AUDATA3 = nibble MSB; it annotates on the next rising
  edge with AUDSYNC high. Nothing of it is in TASK.md.

## Choices
- **Mode.** Branch trace mode, the only mode the decoder reads (RAM monitor
  mode is driven by the debugger, a different thing).
- **Annotation class.** `dest`, the decoder's only class; its text is the full
  reconstructed 32-bit address `0x%08X`.
- **Pins.** All six lines are outputs of the MCU in branch trace mode, so
  they are on uo_out: AUDCK 8, AUDSYNC 9, AUDATA0-3 on 10-13. AUDMD/AUDRST
  are debugger inputs to the MCU and do not take part in the trace.
- **Clock.** 50 MHz chip clock: a message is at most 9 AUDCK cycles, far
  from the 40M-clock bound.
- **AUDCK 12.5 MHz.** In branch trace mode AUDCK is a clock output derived
  from the MCU's own clock, free-running; real parts run it at tens of MHz
  (a fraction of a 20-80 MHz CPU clock). 25 MHz would be the closest a
  50 MHz chip can produce, but at 50 MS/s that gives one sample per clock
  phase and the judge could not tell an output changed on the falling edge
  from one changed later; 12.5 MHz (4 clocks, 2 high / 2 low) is the
  fastest at which the setup/hold rule is checkable. This is a judgement
  call, not a number from the manual.
- **Message.** One 32-bit branch destination address (int). Payload 32 bits
  -> 8 host words per message. The output size (4/8/16/32 bits) is chosen
  by the AUD from the previous address (manual: only the bits that differ
  from the previously output address are sent, in the 4 sizes). This is
  protocol work, so the firmware must do it; TASK.md says so.
- **First message.** The manual's "previous address" at trace start is not
  something I remember precisely. I decided the first message is always
  output with 32 bits, and messages() makes the first address have non-zero
  upper 16 bits, so a reader assuming "previous = 0" would also pick 32 bits
  (the decoder also starts from 0). No ambiguity reaches the judge.
- **Messages.** 12-16 addresses; the size sequence is a shuffle containing
  each of 4/8/16/32 at least twice; includes 0x00000000 or 0xFFFFFFFF
  (all-zero / all-one nibbles), sometimes 0xFFFFFFFE first, sometimes a
  branch to the same address again (4-bit size, identical nibble). Real SH
  branch targets are even, but the format carries all 32 bits, so odd values
  are allowed (they change nothing about how the transmitter works).
- **MAX_CLOCKS 2,000,000.** Wire time is < 1,000 clocks for 16 messages;
  the rest is host time (setup writes, 8 words per message, polling over
  SPI on the RTL). 2M is well over 2x any reasonable host. TAIL_CLOCKS
  10,000: the decoder needs just one more AUDCK rise with AUDSYNC high.

## Limits in limits() (all with section comments in hidden.py)
1. AUDCK every cycle 80 ns from first rise to end of recording; high and low
   >= 0.4 tcyc (my recollection of the AUD AC table's pulse-width form;
   at 4 clocks it means exactly 2/2). Clock must not stop after the last
   message (free-running in branch trace mode).
2. AUDSYNC/AUDATA change only while AUDCK is low (output on the falling
   edge, sampled on the rising edge): setup >= 20 ns, hold >= 40 ns. The
   manual gives output delay figures in ns relative to AUDCK that I do not
   remember exactly; "change only in the low phase" is the spec's
   falling-edge-output / rising-edge-sample relation at this resolution.
3. Format: AUDSYNC high shows 0011 or a command; AUDSYNC low only for that
   command's nibble count; one output per message, size by the compression
   rule. The decoder accepts any non-command idle nibble and any size whose
   upper bits happen to agree, so these are checked here.

## Broken waveforms
- `no_compression`: every address sent with 32 bits (decoder shows the right
  addresses; the size rule fails it).
- `msb_nibble_first`: nibbles highest first (decoder shows wrong addresses).
- `data_on_rising_edge`: outputs change on the AUDCK rise, zero setup
  (decoder happens to read the new value; the setup/hold rule fails it).
- `slow_audck`: AUDCK 10 MHz (5-clock cycle) instead of 12.5 MHz.
- `idle_not_0011`: idle shows 0000 instead of 0011 between messages.

## Unsure
- Exact AC numbers (cycle time ratios, output delays) and section numbers
  of the manual; replaced by the clean rules above.
- Whether the real AUD compares against a reset value for the first branch;
  avoided by the first-message choice.
- Requiring a strictly continuous AUDCK is strict but is how the hardware
  behaves (a divided system clock); a firmware that pauses the clock while
  waiting for the host fails it, and TASK.md says so plainly.
