.program nrz_frames
; Sends NRZ frames, each bit at a bit time chosen per frame by the host.
; Two TX FIFO words per frame:
;   word 0: Y = T - 4, where T is the bit time in ticks (T >= 4)
;   word 1: the frame's bits, LSB first; PULL_THRESH (here 10) bits are sent
; Every bit lasts exactly T ticks. After the last bit the line keeps that
; level for 3 more ticks (T + 3 in all) before the next frame's first bit (pull, mov, pull),
; provided the TX FIFO is kept non-empty (the host feeds it by DMA).
; Config: CLKDIV = 0, out_base = line pin, out_count = 1, out_right,
; pull_thresh = 10, no autopull.
.wrap_target
    pull block              ; bit time word
    mov y, osr              ; Y = T - 4
    pull block              ; the frame (OSR count 0)
bit:
    out pins, 1             ; 1 tick: the bit goes out
    mov x, y                ; 1 tick
dly:
    jmp x--, dly            ; Y + 1 ticks
    jmp !osre, bit          ; 1 tick: total T = Y + 4 per bit
.wrap
