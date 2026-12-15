; GAPQUAD-251 sender, one engine, CLKDIV 0 (1 tick = 1 clock = 1 sample).
; T = 40 ticks. DATA = pin 0, driven with `set pins` (SET_BASE 0, SET_COUNT 1).
;
; Host: each message's bytes, one per word (0..255), are written to packet
; RAM and streamed by DMA channel 0 into the TX FIFO. The firmware finds the
; end of the data with `txdata` and pushes one RX word (a "token") when the
; message's last byte has been taken, so the host may load the next one.
;
; Registers:
;   X   U = (250 - S) mod 251, the running check, kept in 0..250
;   Y   -K, where K = k+1 is the 1-based number of the current data dibit
;   CRC constant 251 (host preload; the CRC unit is never stepped)
;   OSR the byte being sent (low 8 bits; the top 8 are discarded first)
;   flag 1 = the check byte is being sent
;
; Each data dibit d adds K to S (d+1) times: one add per T of its high run.
; Every add is  x += -K ; if x < 0: x += 251  (U -= K mod 251).
; At the end C = S mod 251 = 250 - U = ~U + 251.
;
; Addresses 0-3 are the dibit jump table (`out pc, 2`). They are also the
; restart entry: the host sets X = Y = 0, so every `jmp x!=y` falls through
; to word 4 (init). While sending, X <= 250 and Y >= 0xFFBB, so X != Y.

table0: jmp x!=y, blkD          ; d = 0: 1 T high
table1: jmp x!=y, blkC          ; d = 1: 2 T
table2: jmp x!=y, blkB          ; d = 2: 3 T
table3: jmp x!=y, blkA          ; d = 3: 4 T

init:
    push noblock                ; first token: the host may load a message
idle:                           ; line goes (or stays) high: idle gap
    set pins, 1
    set x, 25
idl:
    jmp x--, idl      [31]      ; 26 x 32 = 832 ticks (gap >= 835 + pull wait)
frame_start:
    pull block                  ; first data byte of the next message
    set pins, 0                 ; start pulse: low 160
    out null, 8                 ; drop the word's top 8 bits
    mov x, ~null                ; X = -1
    mov x, x + crc              ; X = 250 (U for S = 0)
    mov y, ~null                ; Y = -1 (K = 1)
    nop               [31]
    nop               [31]
    nop               [31]
    nop               [31]      ; t5 + 128 = t133
    jmp sym           [26]      ; 27 -> rise at t160

sym:                            ; symbol: high (d+1) T, from this tick
    set pins, 1                 ; t0
    out pc, 2                   ; t1 -> table d
                                ; t2 table jmp
blkA:                           ; 40 ticks
    mov x, x + y
    skip !xneg
    mov x, x + crc    [31]
    nop               [5]
blkB:                           ; 40 ticks
    mov x, x + y
    skip !xneg
    mov x, x + crc    [31]
    nop               [5]
blkC:                           ; 40 ticks
    mov x, x + y
    skip !xneg
    mov x, x + crc    [31]
    nop               [5]
blkD:                           ; 37 ticks (+3 for set/out/table)
    mov x, x + y
    skip !xneg
    mov x, x + crc    [31]
    nop               [2]

low:                            ; closing pulse: low 40
    set pins, 0                 ; t0
    jmp y--, low1               ; t1  K += 1
low1:
    jmp !osre, more             ; t2  dibits left in this byte
    skip !flag 1                ; t3
    jmp frame_end               ; t4  (only after the check byte)
    skip txdata                 ; t5
    jmp end_data                ; t6  (no data byte left)
    pull block                  ; t7  next data byte
    out null, 8                 ; t8
    jmp sym           [30]      ; t9..t39 -> rise at t40
more:
    nop               [31]      ; t3..t34
    jmp sym           [4]       ; t35..t39 -> rise at t40

end_data:                       ; t7: the data is all sent, the check byte next
    push noblock                ; t7  token: the host may load the next message
    set flag, 1                 ; t8
    mov x, ~x                   ; t9  -U-1
    mov x, x + crc              ; t10 250 - U = C
    mov osr, x                  ; t11
    out null, 8                 ; t12
    jmp sym           [26]      ; t13..t39 -> rise at t40

frame_end:                      ; t5, after the last check dibit's closing pulse
    clr flag, 1                 ; t5
    nop               [31]      ; t6..t37
    jmp idle          [1]       ; t38..t39 -> rise at t40
