; Philips RC-5 (extended) transmitter, demodulated active-low line on pin 8.
; CLKDIV = 1388: one tick = 1389 clocks = 27.78 us (one 36 kHz period).
; Half bit = 32 ticks = 44448 clocks = 888.96 us; bit = 1777.9 us.
; Config: OUT_BASE = SET_BASE = 8, OUT_COUNT = SET_COUNT = 1, MSB-first shifts,
; no autopull/autopush.
; Host words per message, in this order: command (0-127), toggle (0/1),
; address (0-31). The firmware builds the frame S1 S2 T A4..A0 C5..C0,
; with S2 = NOT command bit 6.

    set pins, 1              ; line idle high
.wrap_target
; ---- idle gap: at least 50 bit times (3200 ticks) before every frame ----
    set x, 24
gap_outer:
    set y, 3
gap_inner:
    jmp y--, gap_inner [31]  ; 4 x 32 = 128 ticks
    jmp x--, gap_outer       ; 25 x (1 + 128 + 1) = 3250 ticks + 1 = ~90.3 ms
; ---- take one message and build the 14-bit frame in the ISR ----
    pull block               ; command
    mov y, osr               ; Y = command (C5..C0 in bits 5..0)
    mov isr, null
    set x, 1
    in x, 1                  ; S1 = 1
    out null, 9
    out x, 1                 ; X = C6
    mov x, ~x
    in x, 1                  ; S2 = NOT C6
    pull block               ; toggle
    in osr, 1                ; T
    pull block               ; address
    in osr, 5                ; A4..A0
    in y, 6                  ; C5..C0
    in null, 2               ; left-justify: frame in ISR[15:2]
    mov osr, isr             ; OSR count 0
    set y, 13                ; 14 bits
; ---- Manchester: 1 = high then low, 0 = low then high; 32 ticks per half ----
bitloop:
    out x, 1                 ; 1 tick
    mov pins, x  [31]        ; first half = bit (1: high, 0: low): 32 ticks
    mov pins, ~x [29]        ; second half = NOT bit: 30 + jmp 1 + out 1 = 32 ticks
    jmp y--, bitloop
    nop                      ; 30 + 1 + 1 = 32 ticks after the mid-bit edge
    set pins, 1              ; back to idle high (no edge if last bit was 0)
.wrap
