.program replay
; Plays back a signal captured by `record`, from the packet RAM by DMA,
; with every edge at the recorded tick. No host is involved once it starts.
; Written after the hardware was frozen (firmware only).
;
; Word 0 sets the starting level; each later word is an interval I (ticks).
; Each edge costs 6 ticks of loop plus a countdown of I - 6, so the edges
; land exactly I ticks apart. Run at the CLKDIV the recording used.
; Config: out_base = the output pin, out_count 1, OUT_RIGHT; DMA (TX) from
; the packet RAM.
    set y, 5
    mov y, ~y               ; Y = -6: this loop's own cost per edge
    pull                    ; word 0: the starting level
    out isr, 1              ; ISR bit 0 = the level
    mov pins, isr
.wrap_target
    pull                    ; 1  the next interval I
    mov x, osr              ; 2
    mov x, x + y            ; 3  X = I - 6
count:
    jmp x--, count          ;    I - 5 ticks
    mov isr, ~isr           ; 4
    mov pins, isr           ; 5  the edge (the pull above is tick 6 of the last)
.wrap
