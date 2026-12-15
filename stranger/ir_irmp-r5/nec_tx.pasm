; NEC IR transmitter (extended 16-bit address), demodulated, active low, pin 8.
; Engine 0, CLKDIV 1124: one tick = 1125 clocks = 22.5 us; T = 562.5 us = 25 ticks.
; Side-set (1 bit, pin 8) drives the line: side 0 = mark, side 1 = idle/space.
; Config: SIDE_BASE 8, OUT_RIGHT (LSB first), PULL_THRESH 16, no autopull.
; Host pushes per message: word 1 = A (16-bit custom code), word 2 = C | R << 8.
; Registers during a transmission: Y = TIME at its start, CRC = repeats left,
; OSR = bits being sent, ISR = the second 16 bits (C, then ~C).
.program nec_tx
.side_set 1

init:                              ; line high >= 10 ms before the first leader
    set x, 31          side 1
iw: jmp x--, iw        side 1 [15] ; 32 * 16 = 512 ticks = 11.5 ms
idle:
    pull block         side 1      ; A
    mov y, osr         side 1
    pull block         side 1      ; W2 = C | R << 8
    mov x, ~osr        side 1
    mov isr, null      side 1
    in x, 8            side 1      ; ISR = ~C
    in osr, 8          side 1      ; ISR = ~C << 8 | C  (sent LSB first: C, ~C)
    out null, 8        side 1
    out x, 2           side 1      ; X = R
    mov crc, x         side 1
    mov osr, y         side 1      ; OSR = A, count 0
; ---- data frame ----
    mov y, time        side 0      ; leader mark starts; Y = start time
    set x, 23          side 0
lm: jmp x--, lm        side 0 [15] ; 384
    nop                side 0 [13] ; 1 + 1 + 384 + 14 = 400 ticks = 9 ms
    set x, 11          side 1
ls: jmp x--, ls        side 1 [15] ; 192
    nop                side 1 [6]  ; 1 + 192 + 7 = 200 ticks = 4.5 ms
b1: out x, 1           side 0 [15] ; bit mark 16 + 9 = 25 ticks
    nop                side 0 [8]
    jmp !x, z1         side 1 [15] ; space: 16
    nop                side 1 [15] ; "1": +50
    nop                side 1 [15]
    nop                side 1 [15]
    nop                side 1 [1]
z1: jmp !osre, c1      side 1 [6]  ; 7
    mov osr, isr       side 1 [1]  ; 2: A done, load C|~C, go on to b2
b2: out x, 1           side 0 [15]
    nop                side 0 [8]
    jmp !x, z2         side 1 [15]
    nop                side 1 [15]
    nop                side 1 [15]
    nop                side 1 [15]
    nop                side 1 [1]
z2: nop                side 1 [6]
    jmp !osre, b2      side 1 [1]  ; space "0" = 16 + 7 + 2 = 25, "1" = 75
stp:nop                side 0 [15] ; stop burst 25 ticks (data frame and repeat code)
    nop                side 0 [8]
; ---- after a transmission: wait until Y + 108 ms ----
after:
    mov isr, null      side 1
    set x, 18          side 1      ; 0b10010
    in x, 5            side 1
    set x, 23          side 1      ; 0b10111
    in x, 5            side 1
    set x, 2           side 1      ; 0b010 -> ISR = 0b1001010111010 = 4794
                                   ; (4800 ticks = 108 ms, less the 6 ticks from
                                   ; reading TIME here to the next leader's start)
    in x, 3            side 1
    mov x, isr         side 1
    mov x, x + y       side 1      ; target
    mov y, ~time       side 1
    mov x, x + y       side 1      ; target - now - 1
wt: jmp x--, wt        side 1
    mov x, crc         side 1
    jmp !x, idle       side 1      ; no repeats left: next message
    jmp x--, rp        side 1      ; X = X - 1
rp: mov crc, x         side 1
; ---- repeat code ----
    mov y, time        side 0
    set x, 23          side 0
rm: jmp x--, rm        side 0 [15]
    nop                side 0 [13] ; 400 ticks = 9 ms
    set x, 5           side 1
rs: jmp x--, rs        side 1 [15] ; 96
    jmp stp            side 1 [2]  ; 1 + 96 + 3 = 100 ticks = 2.25 ms, then the stop mark
c1: jmp b1             side 1 [1]  ; 2
