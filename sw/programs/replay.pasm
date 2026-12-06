.program replay
; Plays back a signal captured by `record`, from the packet RAM by DMA,
; with every edge at the recorded tick. No host is involved once it starts.
; Written after the hardware was frozen (firmware only).
;
; Word 0 bit 0 is the level after the first edge (record's format), so the
; starting level is its inverse; each later word is an interval I (ticks).
; Every interval from the second on is exact, at any CLKDIV, and must be at
; least 8 ticks (record takes 6: v4's replay took 6 too, see below). The
; first edge comes word 1 + 10 ticks after the starting level (word 1 may
; be anything; record's is the time from its own start, which has no
; meaning to the replay). The starting level is written on tick 7. Run at
; the CLKDIV the recording used.
; Config: out_base = the output pin, out_count 1, OUT_RIGHT, autopull at 16
; (autopull = True); DMA (TX) from the packet RAM.
;
; Timing (v5 fetch pipeline, docs/isa.md 2.1a): a taken jump costs at least
; 2 ticks at CLKDIV 0, so the count loop has a delay of 1 and takes 2 ticks
; per pass at any CLKDIV. Each word I = 2H + P is split into its half H
; (the count) and its lowest bit P, which adds one tick (the nop) when it
; is 1. Per edge: 6 ticks + P + 2 (H - 3) = I, so H >= 4: I >= 8. The level
; is in the code: two copies of the loop, `low` and `high`, take turns.
; (v4: one loop of I - 5 one-tick passes, and I >= 6.)
.pipelined
    out x, 1                ; word 0 (autopull): bit 0 = the level after the first edge
    out null, 15            ; (record's word 0 holds the other pins too: dropped)
    set y, 3
    mov crc, ~y             ; CRC = -4: the loop's own cost, in 2-tick passes
    jmp !x, start_high  [1] ; the first edge falls: the replay starts high
start_low:
    mov pins, null      [1] ; tick 7: the starting level
    out y, 1                ; word 1 (autopull): Y = its lowest bit
    out x, 15               ; X = its half
    jmp low_odd         [1] ; the first edge: word 1 + 10 ticks from tick 7
start_high:
    mov pins, ~null     [1]
    out y, 1
    out x, 15
    jmp high_odd        [1]
.wrap_target
low:
    mov pins, null          ; 1  the edge: low
    out y, 1                ; 2  the next interval I (autopull): Y = P
    out x, 15               ; 3  X = H
    mov x, x + crc          ; 4  X = H - 4
low_odd:
    jmp !y, low_wait    [1] ; 5, 6
    nop                     ;    P = 1: one more tick
low_wait:
    jmp x--, low_wait   [1] ;    2 (H - 3) ticks
high:
    mov pins, ~null         ; 1  the edge: high (I ticks after the last)
    out y, 1
    out x, 15
    mov x, x + crc
high_odd:
    jmp !y, high_wait   [1]
    nop
high_wait:
    jmp x--, high_wait  [1]
.wrap
