; DALI forward-frame transmitter (IEC 62386-101 clause 8), 1200 bit/s bi-phase.
; Engine 0, CLKDIV = 2603: one tick = 2604 clocks = 52.08 us at 50 MHz,
; one half-bit = 8 ticks = 20832 clocks = 416.64 us.
; Pin 8 (uo_out[0]) is SET_BASE and OUT_BASE, OUT_COUNT = SET_COUNT = 1.
; Host pushes one word per frame: address << 8 | data, sent MSB first.
; Logical 1 = low half then high half; logical 0 = high half then low half.

.program dali_tx
.wrap_target
    set pins, 1                 ; idle high (stop condition / settling)
    set x, 31
settle:
    jmp x--, settle   [9]       ; 32 x 10 = 320 ticks = 16.7 ms idle high
    pull block                  ; wait for a frame word (line stays high)
    set pins, 0       [7]       ; start bit (1): low half, 8 ticks
    set pins, 1       [6]       ; high half: 7 ticks + the out below = 8
bitloop:
    out x, 1                    ; next bit, MSB first (1 tick, level unchanged)
    mov pins, ~x      [7]       ; first half = inverted bit, 8 ticks
    mov pins, x       [5]       ; second half = bit: 6 + jmp 1 + out 1 = 8
    jmp !osre, bitloop
    nop                         ; last bit's second half: 6 + 1 + 1 = 8 ticks
.wrap                           ; -> set pins, 1 ends the frame
