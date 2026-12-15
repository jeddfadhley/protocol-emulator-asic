; LFAST transmitter, low-speed mode 5 Mbit/s at 50 MHz: one bit = 10 clocks.
; CLKDIV 0 (one tick = one clock). TXP = pin 8 (OUT_BASE = SET_BASE = 8, SET_COUNT 1).
; Autopull, PULL_THRESH 16, shift left (MSB first).
;
; TX FIFO (fed by DMA from the packet RAM), per frame:
;   word 0 : len<<8 | ch<<5 | cts<<4      (raw message fields; len = byte count)
;   word 1+: data bytes two per word, first byte in [15:8]; odd last byte in [15:8]
; The firmware computes the size code, the channel type (4 + ch) and the bit
; count, and sends sync 0xA84B, header, payload and the sleep bit.
.program lfast_tx
.wrap_target
start:
    pull block              ; control word
    out x, 6                ; X = len >> 2  (q)
    out y, 2                ; Y = len & 3
    mov isr, null
    in x, 6
    in y, 2
    in null, 3              ; ISR = 8 * len
    mov crc, isr            ; keep the payload bit count in CRC (the CRC unit is not stepping)
    ; size code: q = 0,1,2,3,4 (len 1,4,8,12,16) -> code q; q 8 -> 5, 9 -> 7, 16 -> 6
    set y, 8
    skip x!=y
    set x, 5
    set y, 9
    skip x!=y
    set x, 7
    set y, 16
    skip x!=y
    set x, 6
    mov isr, null
    in x, 3                 ; size code
    out x, 3                ; ch
    set y, 4
    mov x, x + y            ; channel type = 4 + ch
    in x, 4
    out x, 1                ; cts
    in x, 1
    in null, 8              ; ISR = header << 8
    mov osr, isr            ; OSR = header in [15:8], count 0
    mov x, crc
    jmp x--, sync           ; X = 8*len - 1 (goes on to sync either way)
sync:                       ; 0xA84B = 1 0 1 0 1 0000 1 00 1 0 11
    set pins, 1 [9]
    set pins, 0 [9]
    set pins, 1 [9]
    set pins, 0 [9]
    set pins, 1 [9]
    set pins, 0 [19]
    set pins, 0 [19]
    set pins, 1 [9]
    set pins, 0 [19]
    set pins, 1 [9]
    set pins, 0 [9]
    set pins, 1 [19]
    ; header, 8 bits from OSR
    out pins, 1 [9]
    out pins, 1 [9]
    out pins, 1 [9]
    out pins, 1 [9]
    out pins, 1 [9]
    out pins, 1 [9]
    out pins, 1 [9]
    out pins, 1 [8]
    out null, 8             ; OSR count 16: the next out autopulls payload
data:
    out pins, 1 [8]
    jmp x--, data
    set pins, 0 [31]        ; sleep bit (0, 10 clocks), then idle
    nop [31]
    nop [31]
    nop [31]                ; 128 clocks low after the last data bit, plus the parse
.wrap
