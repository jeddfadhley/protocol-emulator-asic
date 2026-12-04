.program record
; Records any digital signal, edge by edge, into the packet RAM, so that
; `replay` can play it back later with no host. Written after the hardware
; was frozen (firmware only).
;
; Word 0 is the starting level (bit 0). Every word after it is the time from
; the previous edge (or from the start) to this edge, in engine ticks, exact
; to the tick: each edge's TIME both ends one interval and starts the next,
; as in sent_rx. Edges must be at least 6 ticks apart (the loop is 5
; instructions, and the next wait must see the new level when it arms), and
; at most 65,535 ticks; CLKDIV sets the tick.
; Config: in_base = the signal, autopush at 16; DMA (RX) into the packet RAM.
    in pins, 16             ; word 0: the starting level
    mov y, ~time            ; S: the recording starts (as if an edge at S - 2)
.wrap_target
    wait any edge 0         ; an edge, seen at tick E
    mov x, y                ; E+1: X = ~(E' + 2), E' = the previous edge
    mov y, ~time            ; E+2: Y = ~(E + 2)
    mov x, x + time         ; E+3: X = E - E'
    in x, 16                ; push the interval
.wrap
