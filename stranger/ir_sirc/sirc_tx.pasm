.program sirc_tx
; Sony SIRC transmitter, active-low output (idle high, a mark is low), as
; sigrok's ir_sirc decoder reads it with its default polarity.
;
; Tick = 20 us (CLKDIV = 999 at 50 MHz), so the 600 us unit T is 30 ticks.
;   start:  AGC mark 4T low, then (as for every bit) a 1T space high
;   bit 1:  2T low, bit 0: 1T low; each bit is preceded by a 1T high space
;   after the last bit: line high, then a 10 ms gap before the next frame.
;
; Host words per frame (TX FIFO):  nbits-1,  bits 0-15,  [bits 16-19]
; Bits go LSB first (command bit 0 first), so SHIFT.OUT_RIGHT, autopull at 16.
; Config: set_base = the IR pin, set_count = 1.
.wrap_target
    pull                    ; the frame's bit count - 1 (line idles high)
    out y, 16               ; Y = nbits - 1; OSR now empty, autopull refills
    set pins, 0     [31]    ; AGC: 32
    nop             [31]    ;      64
    nop             [31]    ;      96
    nop             [23]    ;     120 ticks = 2400 us
bitloop:
    set pins, 1     [27]    ; space: 28
    out x, 1                ;        29 (autopulls the data words)
    jmp !x, zero            ;        30 ticks = 600 us
    set pins, 0     [29]    ; a 1: an extra 30 ticks of mark
zero:
    set pins, 0     [28]    ; mark: 29
    jmp y--, bitloop        ;       30 (a 0: 600 us, a 1: 1200 us)
    set pins, 1             ; the line returns high after the last mark
    set x, 15               ; gap: 16 x 32 ticks = about 10 ms
gap:
    jmp x--, gap    [31]
.wrap
