.program i2s
; I2S (Philips) audio transmitter for a stereo DAC: 16-bit samples, 32 bit
; clocks per frame, MSB first, WS low = left. Written after the hardware
; was frozen.
;
; Each bit clock is 2 ticks: SDATA and WS change as BCLK falls, the DAC
; samples on the rising edge one tick later. WS changes one bit before each
; word's MSB, so it changes with the last (least significant) bit of the
; previous word, as the I2S specification requires.
; CLKDIV = 15: BCLK = 50 MHz / 32 = 1.5625 MHz, a sample rate of exactly
; 48.828 kHz (+1.7% from 48 kHz). 50 MHz has no integer divider for 48 kHz
; x 32; DACs that make their own master clock from BCLK (PCM5102A, MAX98357A)
; accept this rate. With a 49.152 MHz chip clock, CLKDIV = 15 gives exactly
; 48 kHz (and 45.1584 MHz gives 44.1 kHz).
; Pins: BCLK = side_base, WS = side_base + 1 (side-set bits 0 and 1),
; SDATA = out_base = set_base. Config: set_count = 1, autopull at 16, shift
; left (MSB first).
;
; TX words: left, right, left, right, ... (signed 16-bit samples). Fed by a
; DMA ring over the packet RAM (COUNT = 255), 64 stereo frames loop forever
; with no host; or a one-shot DMA count plays N words and stops with BCLK
; low after a complete right sample. A word is needed every 32 ticks, far
; slower than the DMA can supply.
.side_set 2
; ---- start: one bit with WS high, then WS falls one bit before the first MSB
    nop                 side 2
    set x, 14           side 3
    set pins, 0         side 0
    nop                 side 1
.wrap_target
left:
    out pins, 1         side 0          ; WS low: left channel
    jmp x--, left       side 1          ; the DAC samples on the rising edge
    out pins, 1         side 2          ; left LSB; WS high announces the right word
    set x, 14           side 3
right:
    out pins, 1         side 2
    jmp x--, right      side 3
    out pins, 1         side 0          ; right LSB; WS low announces the left word
    set x, 14           side 1
.wrap
