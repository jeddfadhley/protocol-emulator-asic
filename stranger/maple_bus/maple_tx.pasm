; Maple bus transmitter (SEGA Dreamcast), as sigrok's maple_bus decoder reads it.
;
; Pins: SDCKA = SET_BASE (SET_COUNT 1), SDCKB = OUT_BASE (OUT_COUNT 1).
; Both idle high (the host sets them before starting the engine).
;
; Host feeds one frame as 16-bit words, two bytes per word, high byte first,
; in wire order: size N, source AP, destination AP, command, then 4*N data
; bytes. That is 2N+2 words. The firmware reads N from the first byte,
; sends the start pattern, the 4N+4 bytes, the XOR checksum (computed here by
; the CRC unit, polynomial x^8+1: CRCPOLY = 0x0100, SHIFT.CRC_OUT), and the
; end pattern.
;
; Each bit pair: phase 1 SDCKB carries the bit and SDCKA falls;
;                phase 2 SDCKA carries the bit and SDCKB falls.

.program maple_tx
.wrap_target
frame:
    pull                    ; first word: size << 8 | source AP
    mov x, osr
    out y, 8                ; Y = N (an 8-bit OUT does not feed the CRC)
    mov osr, x              ; put the whole word back (count 0: 16 bits)
    mov y, y + y            ; 2N
    set x, 1
    mov y, y + x            ; 2N+1: the word loop runs 2N+2 times
    mov crc, null           ; checksum = 0
    ; start pattern: SDCKA low, four SDCKB pulses, SDCKA high
    set pins, 0      [1]
    set x, 3
start:
    mov pins, null   [1]    ; SDCKB low
    mov pins, ~null         ; SDCKB high
    jmp x--, start
    set pins, 1      [1]    ; SDCKA high
    jmp pair
word:
    pull
pair:
    out pins, 1             ; SDCKB = even bit (feeds the checksum)
    set pins, 0             ; SDCKA falls: bit sampled from SDCKB
    mov pins, ~null         ; SDCKB high (clock for phase 2)
    out x, 1                ; odd bit (feeds the checksum)
    skip !xodd
    set pins, 1             ; SDCKA = odd bit
    mov pins, null          ; SDCKB falls: bit sampled from SDCKA
    set pins, 1             ; SDCKA high
    jmp !osre, pair
    jmp y--, word
    ; checksum byte: the top 8 bits of CRC
    mov osr, crc
    set y, 3
ck:
    out pins, 1
    set pins, 0
    mov pins, ~null
    out x, 1
    skip !xodd
    set pins, 1
    mov pins, null
    set pins, 1
    jmp y--, ck
    ; end pattern: SDCKB low, SDCKA falls twice, then both high
    set pins, 0      [1]
    set pins, 1      [1]
    set pins, 0      [1]
    set pins, 1      [1]
    mov pins, ~null  [3]    ; SDCKB high: bus idle
.wrap
