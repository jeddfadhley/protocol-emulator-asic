; SDQ transmitter (TI bq26100 style, as sigrok's "sdq" decoder reads it).
; Line idles high (the host sets PIN_OUT before start). One tick = 25 clocks
; at CLKDIV 24, one bit = 20 ticks = 500 clocks = 10 us (100 kbit/s).
;   bit 1: low 5 ticks  (125 clocks, < half bit)
;   bit 0: low 15 ticks (375 clocks, > half bit, < 1.2 bits)
;   break: low 64 ticks (1600 clocks, > 1.2 bits), then 16 ticks high
; TX FIFO word: bit 0 = "send a break first", bits 8:1 = data byte (LSB first).
; Needs out_right, autopull with PULL_THRESH = 9, SET_BASE = pin, SET_COUNT 1.
.program sdq_tx
.wrap_target
    out x, 1                ; break flag (autopull: line stays high while empty)
    jmp !x, bits
    set pins, 0     [31]    ; break: 32 ticks low
    nop             [31]    ; + 32 = 64 ticks low
    set pins, 1     [15]    ; recovery high
bits:
    set y, 7
bit:
    out x, 1                ; 1 tick high
    set pins, 0     [3]     ; 4 ticks low
    jmp !x, zero            ; 1 tick low  (low = 5 so far)
    set pins, 1     [11]    ; '1': 12 ticks high
    jmp next                ; 1 tick high
zero:
    nop             [9]     ; '0': 10 more ticks low (low = 15)
    set pins, 1     [1]     ; 2 ticks high
next:
    jmp y--, bit            ; 1 tick high: 20 ticks per bit either way
.wrap
