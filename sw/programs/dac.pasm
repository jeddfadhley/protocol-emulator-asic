.program dac
; The "sound card": a 1-bit DAC. The host mixes the music (any number of
; notes, any waveform) and turns it into a 1-bit sigma-delta stream
; (sw/pemu/dac.py); this program puts one bit on the pin every tick, the
; first bit of each word first (bit 15). An RC low-pass after the pin
; (1 kOhm, 10 nF) turns the bit density back into the audio.
; Written after the hardware was frozen (firmware only).
;
; One instruction, one tick per bit, no gaps: autopull refills the OSR from
; the TX FIFO in the same tick as the first OUT of each word. If the FIFO
; ever runs dry the OUT stalls and the pin holds its level.
; Config: out_base = the speaker pin, out_count 1, AUTOPULL, PULL_THRESH 16.
; CLKDIV 63: 781.25 kbit/s at 50 MHz (48,828 words a second). The words come
; by DMA (TX) from the packet RAM, used as a 128-word ring (DMA count 255)
; that the host keeps topped up: 2.6 ms of slack against the host's jitter.
.wrap_target
    out pins, 1
.wrap
