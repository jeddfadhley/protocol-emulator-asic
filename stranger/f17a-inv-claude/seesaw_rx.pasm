; SEESAW receiver, engine 0, CLKDIV 0 (1 tick = 1 sample).
; Config (handin.py): IN_BASE = 8 (LINE = ui_in[0]), AUTOPUSH at 9 bits,
; PULL_THRESH 8, CRC_IN + CRC_OUT, CRCPOLY 0x0100 (CRC[15:8] is an 8-bit
; register: each 1-bit IN/OUT does c = rotl8(c) ^ bit), TIMEOUT 984 (the
; GAP), RX DMA channel 0 to packet RAM.
;
; Registers: Y = LOW length (and, between cells, the start time of the
; next LOW), X = HIGH length / scratch, ISR = 0 + 8 data bits per byte
; (autopush at 9), OSR count = 2 x cells done in the current byte,
; CRC V = running check c, CRC H = c before the current byte.
;
; Words to the host: one per received byte (0..255, CHECK last), then a
; status word: 0xFFFF = CHECK good on whole bytes, 0xFFFE = error.

.program seesaw_rx
.trap gap

init:
    set x, 20
    in x, 5                 ; ISR = 10100
    set x, 5
    in x, 3                 ; ISR = 0xA5 (8 bits: below the autopush)
    mov crc, ::isr          ; V = 0xA500 (0xA5 is a bit palindrome)
    mov isr, null           ; ISR count 0
    out null, 16            ; OSR count 16: the first cell starts a byte
    wait 1 pin 0            ; rising edge: HEADER starts
    wait 0 pin 0            ; HEADER falls at tick f
    nop [7]                 ; f+1..f+8
    mov y, ~time [5]        ; f+9: Y = -(f+9)-1 (+ TIME's offset); the
                            ; delay starts the LOW wait at f+15, as after a cell,
                            ; so the GAP timeout counts from the same point
.wrap_target
cell:
    wait 1 pin 0 timeout    ; LOW run, rises at tick r; a GAP traps to gap
    mov y, y + time         ; r+1: Y = L - 9
    jmp !osre, nobyte       ; r+2: OSR count < 8: not a byte's first cell
    mov osr, ~null          ; r+3: cell counter 0; OSR = 0xFFFF
    mov x, crc              ; r+4
    mov crc, crc swap       ; r+5
    mov crc, x              ; r+6: H = V = c before this byte
    in null, 1 [1]          ; r+7, r+8: c = rotl8(c); ISR's leading 0
meas:
    mov x, ~time            ; r+9
    wait 0 pin 0            ; HIGH run, falls at tick f
    mov x, x + time         ; f+1: X = H - 9
    out null, 2             ; f+2: count the cell (OUT_RIGHT: bit 0 stays 1)
    skip x>=y               ; f+3: H < L ?
    jmp lt                  ; f+4
    mov y, y + y            ; f+5: Y = 2L - 18
    skip x<y                ; f+6: H >= 2L - 9 ?
    jmp v3                  ; f+7
v2:
    in osr, 1               ; f+8: OSR bit 0 is always 1 here
    in null, 1              ; f+9
    jmp tail [1]            ; f+10, f+11
lt:
    mov x, x + x            ; f+5: X = 2H - 18
    skip x>=y               ; f+6: 2H < L + 9 ?
    jmp v0                  ; f+7
v1:
    in null, 1              ; f+8
    in osr, 1               ; f+9
    jmp tail [1]            ; f+10, f+11
v0:
    in null, 1              ; f+8
    in null, 1              ; f+9
    jmp tail [1]            ; f+10, f+11
v3:
    in osr, 1               ; f+8
    in osr, 1 [2]           ; f+9..f+11
tail:
    mov y, ~time            ; f+12
    set x, 3                ; f+13
    mov y, y + x            ; f+14: Y = -(f+9)-1 (+ TIME's offset)
.wrap                       ; back to cell, free
nobyte:
    jmp meas [5]            ; r+3..r+8

gap:                        ; a LOW run of ~1000 samples: the message ends
    mov x, crc              ; X = E = rotl8(c_n) ^ CHECK
    mov crc, crc swap       ; V = c_n, H = E
    mov y, crc              ; Y = c_n (low byte 0)
    skip osre               ; cells not a whole number of bytes:
    set y, 1                ;   force a mismatch
    in null, 1              ; V = rotl8(c_n)
    mov osr, ::x            ; OUT_RIGHT: E[15] goes out first
    set x, 7
chk:
    out null, 1             ; V ^= E bit by bit: V = CHECK
    jmp x--, chk
    mov x, crc
    mov isr, ~null          ; 0xFFFF: good
    skip x==y
    in null, 1              ; 0xFFFE: error
    push block
    jmp init
