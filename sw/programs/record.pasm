.program record
; Records any digital signal, edge by edge, into the packet RAM, so that
; `replay` can play it back later with no host. Written after the hardware
; was frozen (firmware only).
;
; Word 0 bit 0 is the level just after the first edge (the starting level
; is its inverse). Word 1 is the time from the start to the first edge,
; and every word after it the time from the previous edge to this one, in
; engine ticks, exact to the tick: each edge's TIME both ends one interval
; and starts the next, as in sent_rx. Edges must be at least 6 ticks apart
; (the loop is 5 instructions, and the next wait must see the new level
; when it arms), and at most 65,535 ticks; CLKDIV sets the tick. Nothing is
; written until the first edge; edges in the first 5 ticks are not recorded.
;
; Why word 0 is read after the first edge: the first version read the
; starting level and armed `wait any edge` two ticks later, so on a signal
; that was already running an edge in between was taken as the starting
; level, and every level recorded after it came out inverted. Here the wait
; is armed first, and the level read after it cannot disagree with it.
; Config: in_base = the signal, autopush at 16; DMA (RX) into the packet RAM.
    nop                     ; (keeps S on the same tick as before: word 1 unchanged)
    mov x, ~time    [3]     ; S: the recording starts (as if an edge at S - 2)
    wait any edge 0         ; the first edge, seen at tick E (armed at S + 4, so
                            ; word 1 >= 6, a gap replay can play)
    in pins, 16             ; E+1: word 0 = the level after it
    mov y, ~time            ; E+2: Y = ~(E + 2), as in the loop
    mov x, x + time         ; E+3: X = E - S + 2, from the start to the first edge
    in x, 16                ; E+4: word 1
.wrap_target
    wait any edge 0         ; an edge, seen at tick E
    mov x, y                ; E+1: X = ~(E' + 2), E' = the previous edge
    mov y, ~time            ; E+2: Y = ~(E + 2)
    mov x, x + time         ; E+3: X = E - E'
    in x, 16                ; push the interval
.wrap
