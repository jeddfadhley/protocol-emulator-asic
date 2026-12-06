.program pulse_bits
; Pulse-width bit receiver: every bit starts with a rising edge, and a long
; high pulse is a 1, a short one a 0 (DShot, WS2812/NeoPixel and their
; relatives). Firmware only, written for the autodetect feature
; (sw/pemu/autodetect.py), which measures the two pulse widths first and
; sets the sampling point between them.
;
; The engine samples the line 2X + 4 ticks after each rising edge is seen
; (at any CLKDIV): still high = 1. A low longer than TIMEOUT ticks (between
; frames, or the WS2812 reset) traps and drops a partial word, so every
; frame starts on a word boundary.
; Config: in_base = the signal, shift left (MSB first), autopush at the
; frame/byte size (16 for DShot, 8 for WS2812), X = (sample delay - 4) / 2,
; TIMEOUT = longer than any low inside a frame, shorter than the gap.
;
; Timing (v5 fetch pipeline, docs/isa.md 2.1a): a taken jump costs at least
; 2 ticks at CLKDIV 0, so the delay loop's jump has a delay of 1: 2 ticks per
; pass at any CLKDIV, and the sampling point moves in steps of 2 ticks (v4:
; X + 3 ticks, in steps of 1). The trap takes one more tick at CLKDIV 0; it
; only ends a frame.
.pipelined
.trap gap
gap:
    mov isr, null           ; a frame gap: drop any partial word
    wait 1 pin 0            ; the first rising edge of the next frame: tick E
.wrap_target
    mov y, x                ; E+1
delay:
    jmp y--, delay      [1] ; E+2 .. E+2X+3
    in pins, 1              ; E+2X+4: the bit (high = 1)
    wait 0 pin 0            ; the pulse ends
    wait 1 pin 0 timeout    ; the next bit's rising edge (E), or a gap (trap)
.wrap
