; ORDINAL-4 sender (task f10b), engine 0.
; Config (handin.py): CLKDIV 1 (one tick = 2 clocks = 40 ns), SET_BASE 0,
; SET_COUNT 4 (wires Q0..Q3 = pins 0..3), OUT shifts left (MSB first), no
; autopull. MAC owned by engine 0 and enabled. Uses the CRC register only
; as a spare 16-bit store (CRC_IN/CRC_OUT off, so it never steps).
;
; Host words (via DMA 0 into the TX FIFO), per message: n = len(data),
; then tag, then the n data bytes, one byte per word (bits 7..0).
;
; Timing, in ticks of 40 ns: 20 ticks (800 ns) between edges in a group,
; 50 ticks (2000 ns) from the 4th edge of a group to the 1st of the next.
; Every path below is counted so that, with E4 = the tick of a group's 4th
; edge, the next group's 1st edge is at E4 + 50:
;   table entry: set v4 (E4), page 0 (E4+1), jmp ret (E4+2), ret at E4+3;
;   a dispatch takes 6 ticks, the entry's first set is on its 7th.
.program f10b
start:
    set x, 0
    mput mac.cfg, x          ; MAC: S = 0, signed operands (all values small)
idle:
    pull block               ; header: n = number of data bytes (0..15)
    mov crc, osr             ; CRC = FIFO bytes still to come after the tag
    set x, 1
    mput mac.mula, x         ; A = 1
    set x, 7
    mput mac.mul, x [2]      ; ACC = 7: the check's constant
    set y, 0                 ; Y = byte index i (B1 = tag has i = 1)
    set pins, 7 [19]         ; SOF, V 23, order 3210: 1111 -> 0111
    set pins, 3 [19]         ;                         -> 0011
    set pins, 1 [19]         ;                         -> 0001
    set pins, 0 [7]          ;                         -> 0000 (E4)
    jmp nb                   ; E4+8, nb at E4+9
ret_lo:                      ; after a low-nibble group: E4+3
    jmp !y, eof              ; Y = 0: the check byte was the last byte
    mov x, crc
    jmp !x, check            ; no FIFO byte left: send the check byte
    jmp x--, retlo2          ; (always to the next word; decrements X)
retlo2:
    mov crc, x
    jmp nb                   ; nb at E4+9
nb:                          ; next byte from the FIFO, at E4+9
    pull block               ; never stalls inside a message (DMA keeps up)
    mov isr, osr             ; ISR = the byte
    mov y, ~y
    jmp y--, nb1             ; (always to the next word)
nb1:
    mov y, ~y                ; Y = i + 1
    mput mac.mula, y         ; A = i
    mput mac.macc, isr [2]   ; ACC += i * Bi
    out null, 8 [25]         ; drop bits 15..8; the high nibble is next
disp_hi:                     ; at E4+44: high nibble -> pages 2/3
    out x, 1                 ; nibble bit 3
    out isr, 3               ; bits 2..0
    in null, 3               ; ISR = (V % 8) * 8: entry address in its page
    jmp !x, dh0
    page 3
    mov pc, isr
dh0:
    page 2
    mov pc, isr              ; entry's first set at E4+50
ret_hi:                      ; after a high-nibble group: E4+3
    nop [31]
    nop [8]
disp_lo:                     ; at E4+44: low nibble -> pages 4/5
    out x, 1
    out isr, 3
    in null, 3
    jmp !x, dl0
    page 5
    mov pc, isr
dl0:
    page 4
    mov pc, isr
check:                       ; E4+6
    ljmp check_body          ; check_body at E4+8
eof:                         ; E4+4
    nop [31]
    nop [13]
    set pins, 8 [19]         ; EOF, V 18, order 3012: 0000 -> 1000 (E4+50)
    set pins, 9 [19]         ;                         -> 1001
    set pins, 11 [19]        ;                         -> 1011
    set pins, 15             ;                         -> 1111 (idle)
    set x, 23
gap:                         ; 24 x 32 ticks = 30.72 us of silence, then
    jmp x--, gap [31]        ; the next message (if any) starts ~0.3 us later
    jmp idle
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; ---- page 1 (word 64)
check_body:                  ; E4+8. Bm = (7 + sum i*Bi) mod 251; ACC holds the sum
    mget x, mac.acc0         ; X = R <= 7 + 255*136 = 34687
    mov osr, x               ; fold: 256 = 5 (mod 251), so R = 5*hi + lo
    out y, 8
    out x, 8
    mov x, x + y
    mov x, x + y
    mov x, x + y
    mov x, x + y
    mov x, x + y             ; X <= 5*135 + 255 = 930
    mov osr, x
    out y, 8
    out x, 8
    mov x, x + y
    mov x, x + y
    mov x, x + y
    mov x, x + y
    mov x, x + y             ; X = v <= 5*3 + 255 = 270, v = R (mod 251)
    mov y, x
    mov isr, null
    set x, 31
    in x, 5
    set x, 2
    in x, 3                  ; ISR = 0b11111010 = 250
    mov x, ~isr              ; X = -251
    mov x, x + y             ; X = v - 251
    skip !xneg
    mov x, y                 ; v < 251: keep v
    mov osr, x               ; the check byte, as if pulled
    out null, 8
    set y, 0 [4]             ; Y = 0 marks "check byte sent"
    ljmp disp_hi             ; disp_hi at E4+44
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; ---- page 2 (word 128): high nibble (odd group), wires start 0000; V 0..7, entry V at word 8*(V%8)
    set pins, 1 [19]     ; V=0: order 0123
    set pins, 3 [19]
    set pins, 7 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
    set pins, 1 [19]     ; V=1: order 0132
    set pins, 3 [19]
    set pins, 11 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
    set pins, 1 [19]     ; V=2: order 0213
    set pins, 5 [19]
    set pins, 7 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
    set pins, 1 [19]     ; V=3: order 0231
    set pins, 5 [19]
    set pins, 13 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
    set pins, 1 [19]     ; V=4: order 0312
    set pins, 9 [19]
    set pins, 11 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
    set pins, 1 [19]     ; V=5: order 0321
    set pins, 9 [19]
    set pins, 13 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
    set pins, 2 [19]     ; V=6: order 1023
    set pins, 3 [19]
    set pins, 7 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
    set pins, 2 [19]     ; V=7: order 1032
    set pins, 3 [19]
    set pins, 11 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
; ---- page 3 (word 192): high nibble (odd group), wires start 0000; V 8..15, entry V at word 8*(V%8)
    set pins, 2 [19]     ; V=8: order 1203
    set pins, 6 [19]
    set pins, 7 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
    set pins, 2 [19]     ; V=9: order 1230
    set pins, 6 [19]
    set pins, 14 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
    set pins, 2 [19]     ; V=10: order 1302
    set pins, 10 [19]
    set pins, 11 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
    set pins, 2 [19]     ; V=11: order 1320
    set pins, 10 [19]
    set pins, 14 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
    set pins, 4 [19]     ; V=12: order 2013
    set pins, 5 [19]
    set pins, 7 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
    set pins, 4 [19]     ; V=13: order 2031
    set pins, 5 [19]
    set pins, 13 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
    set pins, 4 [19]     ; V=14: order 2103
    set pins, 6 [19]
    set pins, 7 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
    set pins, 4 [19]     ; V=15: order 2130
    set pins, 6 [19]
    set pins, 14 [19]
    set pins, 15
    ljmp ret_hi
    nop
    nop
; ---- page 4 (word 256): low nibble (even group), wires start 1111; V 0..7, entry V at word 8*(V%8)
    set pins, 14 [19]     ; V=0: order 0123
    set pins, 12 [19]
    set pins, 8 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
    set pins, 14 [19]     ; V=1: order 0132
    set pins, 12 [19]
    set pins, 4 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
    set pins, 14 [19]     ; V=2: order 0213
    set pins, 10 [19]
    set pins, 8 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
    set pins, 14 [19]     ; V=3: order 0231
    set pins, 10 [19]
    set pins, 2 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
    set pins, 14 [19]     ; V=4: order 0312
    set pins, 6 [19]
    set pins, 4 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
    set pins, 14 [19]     ; V=5: order 0321
    set pins, 6 [19]
    set pins, 2 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
    set pins, 13 [19]     ; V=6: order 1023
    set pins, 12 [19]
    set pins, 8 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
    set pins, 13 [19]     ; V=7: order 1032
    set pins, 12 [19]
    set pins, 4 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
; ---- page 5 (word 320): low nibble (even group), wires start 1111; V 8..15, entry V at word 8*(V%8)
    set pins, 13 [19]     ; V=8: order 1203
    set pins, 9 [19]
    set pins, 8 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
    set pins, 13 [19]     ; V=9: order 1230
    set pins, 9 [19]
    set pins, 1 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
    set pins, 13 [19]     ; V=10: order 1302
    set pins, 5 [19]
    set pins, 4 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
    set pins, 13 [19]     ; V=11: order 1320
    set pins, 5 [19]
    set pins, 1 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
    set pins, 11 [19]     ; V=12: order 2013
    set pins, 10 [19]
    set pins, 8 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
    set pins, 11 [19]     ; V=13: order 2031
    set pins, 10 [19]
    set pins, 2 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
    set pins, 11 [19]     ; V=14: order 2103
    set pins, 9 [19]
    set pins, 8 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
    set pins, 11 [19]     ; V=15: order 2130
    set pins, 9 [19]
    set pins, 1 [19]
    set pins, 0
    ljmp ret_lo
    nop
    nop
