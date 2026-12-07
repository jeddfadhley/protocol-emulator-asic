.program lfast_tx
; LFAST frame transmitter (NRZ, MSB first, line idles low).
;
; One bit = 2 ticks (out + jmp). With CLKDIV = 4 (5 clocks per tick) a bit is
; 10 clocks: 5 Mbit/s at a 50 MHz clock, LFAST's low-speed rate.
;
; Config: out_base = set_base = TX pin, set_count = 1, MSB first (shift
; left), autopull with PULL_THRESH 16.
;
; Per frame the host pushes into the TX FIFO:
;   word 0     : number of frame bits - 1 (16 sync + 8 header + 8 * payload)
;   words 1..  : header byte then payload bytes, packed MSB first, 16 bits
;                per word, the last word padded with anything
; The firmware itself makes the sync pattern 0xA84B, the sleep bit (0) and
; the idle gap between frames.

    ; prologue (once): build the sync pattern 0xA84B in Y
    ; 10101 00001 00101 1
    set y, 21
    in y, 5
    set y, 1
    in y, 5
    set y, 5
    in y, 5
    set y, 1
    in y, 1
    mov y, isr              ; Y = 0xA84B
.wrap_target
frame:
    pull block              ; frame length word (line stays low while waiting)
    out x, 16               ; X = bits - 1
    mov osr, y              ; the sync pattern is the first 16 bits sent
bitloop:
    out pins, 1             ; 1 tick; autopulls header/payload words
    jmp x--, bitloop        ; 1 tick -> 2 ticks per bit
    set pins, 0             ; sleep bit = 0 (no sleep request), then idle low
    set x, 23
idle:
    jmp x--, idle    [1]    ; 24 bit times of idle so the decoder ends the frame
.wrap
