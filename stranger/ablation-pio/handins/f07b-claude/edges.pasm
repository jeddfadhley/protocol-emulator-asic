; SEESAW receiver, engine 0: edge finder.
; In: wires A, B = pins 8, 9 (in_base 8).  Out: STROBE = pin 0 (set_base 0).
; One STROBE pulse per edge of either wire:
;   short (7 clocks)  the edge is on the same wire as the edge before it
;   long (16 clocks)  the edge is on the other wire: a new burst starts
; "Same wire" = the levels are back to what they were before the last edge.
; Y = levels now, OSR = levels before the last edge, X = sample.
.program seesaw_edges
.wrap_target
poll:
    mov isr, null
    in pins, 2
    mov x, isr
    jmp x!=y, edge
    jmp poll
edge:
    set pins, 1             ; pulse starts (clock 0)
    mov isr, y
    mov y, osr              ; levels two edges ago
    mov osr, isr
    jmp x!=y, other
    mov y, x
    jmp drop
other:
    mov y, x         [10]
drop:
    set pins, 0
.wrap
