; Signature-analysis stimulus (HP 5004A style): START, STOP, CLOCK, DATA.
; Engine 0, CLKDIV 0 (one tick = one 20 ns chip clock).
;   SET_BASE 8, SET_COUNT 2 : bit0 = START (pin 8), bit1 = STOP (pin 9)
;   SIDE_BASE 10, 1 bit      : CLOCK (pin 10)
;   OUT_BASE 11, OUT_COUNT 1 : DATA (pin 11), MSB first, autopull at 16
; Host words per message: N, then the data bytes packed two per word (big-endian).
; CLOCK: 10 clocks low, 10 clocks high (200 ns period, 5 MHz). START/STOP/DATA
; only change during the low phase at least 5 clocks before a rising edge, or
; on the clock after a rising edge (hold 0), never on the clock CLOCK rises.
.side_set 1
.wrap_target
    pull block          side 0          ; header: N (stalls with all pins low)
    out x, 16           side 0 [2]      ; X = N; OSR now empty -> next out autopulls
    jmp x--, pre        side 0 [2]      ; X = N - 1 (N >= 1)
pre:
    nop                 side 1 [9]      ; preamble edge: START = 0, STOP = 0
    set pins, 1         side 0 [4]      ; START high, CLOCK falls
bit:
    out pins, 1         side 0 [9]      ; DATA = next bit (low phase)
    nop                 side 1 [7]      ; rising edge: bit taken (first one opens)
    set pins, 0         side 1          ; START low again (window open, ignored)
    jmp x--, bit        side 1
    set pins, 2         side 0 [9]      ; STOP high, CLOCK falls
    nop                 side 1 [7]      ; closing edge (DATA not taken)
    set pins, 0         side 1 [1]      ; STOP low
    mov pins, null      side 0 [4]      ; CLOCK falls, DATA low: all four low
.wrap
