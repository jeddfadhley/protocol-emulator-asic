; STAIRWALK sender (task f15b), engine 0, CLKDIV 0: 1 tick = 1 clock = 1 sample.
;
; Pins: OUT_BASE = SET_BASE = 0, OUT_COUNT = SET_COUNT = 2: pin 0 = P, pin 1 = Q.
; A 2-bit pin value v = P | Q<<1. At rest v is 2 (P=0,Q=1) or 1 (P=1,Q=0).
;   outbound: UP -> 3, DOWN -> 0;  return: PULSE -> v, CROSS -> 3 - v (= ~v).
; Y holds v (only its low 2 bits matter). Between messages v = 2.
;
; Host words (DMA from the packet RAM): N, then b_1 .. b_N (one byte per word).
; ISR = bytes still to send, CRC (V half, CRC unit not fed) = k, the weight
; of the next byte. MAC: ACC = 17 N + sum k b_k, so K = ACC[7:0].
;
; Timing (ticks): every outbound->return = 50 (150 for OPEN/CLOSE), every
; return->next outbound = 50. "R" below = tick of a return write.

idle:
    pull block              ; header: N
    mov x, osr
    mov isr, x              ; remaining = N
    set x, 1
    mput mac.bias, x  [3]   ; ACC = 0
    set x, 17
    mput mac.mula, x  [3]   ; A = 17
    mov x, isr
    mput mac.macc, x  [3]   ; ACC = 17 N
    set x, 1
    mov crc, x              ; k = 1
; OPEN: up pulse, long dwell
    set pins, 3       [31]  ; O: P rises (v = 2 -> 3)
    nop               [31]
    nop               [31]
    nop               [31]  ; O + 128
    nop               [21]  ; O + 150
    set pins, 2       [8]   ; R = O + 150: P falls; byte at R + 9
byte:                       ; entered at R + 9
    pull block              ; OSR = b_k
    mov x, crc
    mput mac.mula, x        ; A = k
    mov x, osr
    mput mac.macc, x        ; ACC += k * b_k
    mov x, ~crc
    jmp x--, kinc           ; X = ~(k + 1)
kinc:
    mov crc, ~x             ; k = k + 1
    out null, 8       [28]  ; drop the zero high byte; R + 17 .. R + 46
    jmp sym                 ; R + 46 -> sym at R + 47
symw:                       ; R + 2 (from the !osre loop)
    nop               [31]
    nop               [12]  ; -> sym at R + 47
sym:                        ; outbound at sym + 3
    out x, 1                ; direction bit
    skip !xodd
    mov x, ~null            ; UP: 3, DOWN: 0
    mov pins, x       [31]  ; O
    out x, 1          [15]  ; path bit, O + 32
    skip !xodd
    mov y, ~y               ; CROSS: v = 3 - v
    mov pins, y             ; R = O + 50
    jmp !osre, symw         ; R + 1
; byte done                 ; R + 2
    mov x, isr
    jmp x--, rdec
rdec:
    mov isr, x              ; remaining - 1
    jmp !x, sendk           ; R + 5: all data sent -> K
    skip !xneg              ; R + 6
    jmp close               ; R + 7: K sent (remaining went 0 -> 0xFFFF)
    jmp byte                ; R + 8 -> byte at R + 9
sendk:                      ; R + 6
    mget x, mac.acc0
    mov osr, x              ; OSR = ACC[15:0], count 0
    out null, 8       [31]  ; R + 8 .. R + 39
    jmp sym           [6]   ; R + 40 -> sym at R + 47
; CLOSE: down, long dwell, return to v = 2
close:                      ; R + 8
    set y, 2          [31]
    nop               [9]   ; -> R + 50
    set pins, 0       [31]  ; C: the high wire falls
    nop               [31]
    nop               [31]
    nop               [31]  ; C + 128
    nop               [21]  ; C + 150
    set pins, 2             ; C + 150: back to P=0,Q=1
; gap: hold the wires >= 800 samples before the next OPEN
    set x, 28
gap:
    jmp x--, gap      [31]  ; 29 x 32 = 928 ticks
    push noblock            ; tell the host this message is out
