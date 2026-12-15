; PDI data engine (engine 0), CLKDIV 0, ORIGIN 0, two pages.
; Pins: OUT_BASE = SET_BASE = IN_BASE = JMP_PIN = 0 (PDI_DATA, uio 0),
; OUT_COUNT = SET_COUNT = 1. SHIFT: OUT_RIGHT (bytes LSB first), IN left,
; PULL_THRESH = 8 (the OSR count counts the 8 data bits), CRC_OUT with
; CRCPOLY 0x8000 (a 1-bit CRC: CRC[15] = XOR of the data bits = even parity).
; The clock engine (pdi_clk.pasm) sets flag 0 on every PDI_CLK falling edge;
; every bit here starts with "wait 1 flag 0", and every pin write is the
; instruction right after it (2 clocks after the falling edge, CLK low).
;
; Host words: one header word, then one word per operand byte (low 8 bits).
; Header: [2:0] = PDI opcode (jump table at the start of page 1), then the
; op's fields, as given:
;   LDS/STS   [5:3] asize, [8:6] dsize
;   LD/ST     [4:3] ptr,   [7:5] dsize, [14:8] n (items / number of values)
;   LDCS/STCS [6:3] reg
;   REPEAT    [5:3] dsize
;   KEY       -
; The firmware builds the instruction byte, counts the operand bytes (S, in X)
; and the reply bytes (R, in Y; n x dsize with the MAC), frames every byte
; (start, 8 data LSB first, even parity, 2 stops), releases PDI_DATA for the
; reply and clocks through the guard time and every reply frame (it waits for
; each reply start bit, so it does not need to know the guard time).

; ---------------- page 0: framing ----------------
start:                      ; >= 16 PDI_CLK cycles with DATA high (we do 20)
    set x, 19
st_loop:
    wait 1 flag 0
    jmp x--, st_loop
idle:
    wait 1 flag 0           ; one idle bit (DATA high)
idlechk:
    skip !txdata
    jmp header
    jmp idle
header:
    pull                    ; header word (the FIFO holds it)
    mov isr, null
    out x, 3                ; X = opcode
    in x, 3
    in null, 1              ; ISR = 2 x opcode
    page 1
    mov pc, isr             ; to the table at word 0 of page 1

go:
    mov osr, isr            ; the instruction byte, count 0
frame:                      ; send the byte in OSR as one PDI frame
    mov crc, null
    wait 1 flag 0
    set pins, 0             ; start bit
bitl:
    wait 1 flag 0
    out pins, 1             ; data bit (feeds the parity CRC)
    jmp !osre, bitl
    wait 1 flag 0
    mov pins, ::crc         ; even parity = CRC[15]
    wait 1 flag 0
    set pins, 1             ; stop bit 1
    wait 1 flag 0           ; stop bit 2 (DATA stays high)
    jmp x--, getbyte        ; more operand bytes?
    jmp y--, rx             ; a reply to clock through?
    jmp idlechk             ; next message may start in the next bit

getbyte:                    ; next operand byte, at a frame boundary
    skip !txdata
    jmp have
    wait 1 flag 0           ; FIFO empty: one more idle bit
    jmp getbyte
have:
    pull
    jmp frame

rx:                         ; Y = reply bytes - 1
    wait 1 flag 0           ; first guard bit
    set pindirs, 0          ; release PDI_DATA
rxbyte:
    mov isr, null           ; give up after 248 high bits (target silent;
    set x, 31               ; the guard time is at most 128 bits)
    in x, 5
    in null, 3
    mov x, isr              ; X = 248
rxwait:
    wait 1 flag 0
    nop [31]                ; sample in the high phase (34 clocks after the fall)
    jmp pin, rxhigh
    jmp rxstart
rxhigh:
    jmp x--, rxwait
    jmp rxdone
rxstart:                    ; start bit seen: clock its 11 other bits
    set x, 10
rxbits:
    wait 1 flag 0
    jmp x--, rxbits         ; now at the start of the last stop bit
    jmp y--, rxbyte
rxdone:
    wait 1 flag 0           ; the bit after the last stop bit
    set pindirs, 1          ; drive DATA high again
    jmp idlechk
    nop                     ; pad to page 1
    nop                     ; pad to page 1
    nop                     ; pad to page 1
    nop                     ; pad to page 1
    nop                     ; pad to page 1
    nop                     ; pad to page 1
    nop                     ; pad to page 1
    nop                     ; pad to page 1
    nop                     ; pad to page 1
; ---------------- page 1: one handler per instruction ----------------
    ljmp h_lds              ; 64+0 LDS    000
    ljmp h_ld               ; 64+1 LD     001
    ljmp h_sts              ; 64+2 STS    010
    ljmp h_st               ; 64+3 ST     011
    ljmp h_ldcs             ; 64+4 LDCS   100
    ljmp h_rep              ; 64+5 REPEAT 101
    ljmp h_stcs             ; 64+6 STCS   110
    ljmp h_key              ; 64+7 KEY    111

h_lds:                      ; byte 000 0 (a-1) (d-1); S = a, R = d
    in x, 3                 ; opcode (X)
    in null, 1
    out y, 3                ; Y = a
    mov x, y
    jmp x--, l1
l1: in x, 2                 ; a-1
    out x, 3                ; X = d
    mov osr, y              ; OSR (header used up) = a
    mov y, x                ; Y = d
    jmp x--, l2
l2: in x, 2                 ; d-1
    mov x, osr              ; X = a
    ljmp go
h_sts:                      ; byte 010 0 (a-1) (d-1); S = a + d, R = 0
    in x, 3                 ; opcode (X)
    in null, 1
    out y, 3                ; Y = a
    mov x, y
    jmp x--, l5
l5: in x, 2                 ; a-1
    out x, 3                ; X = d
    mov osr, y              ; OSR = a
    mov y, x                ; Y = d
    jmp x--, l6
l6: in x, 2                 ; d-1
    mov x, osr              ; X = a
    mov x, x + y            ; X = a + d
    set y, 0
    ljmp go
h_ld:                       ; byte 001 0 ptr (d-1); S = 0, R = n*d
    in x, 3                 ; opcode (X)
    in null, 1
    out x, 2                ; ptr
    in x, 2
    out x, 3                ; d
    mput mac.mula, x
    jmp x--, l3
l3: in x, 2                 ; d-1
    out y, 7                ; n
    mput mac.mul, y         ; ACC = d * n
    mget y, mac.acc0        ; Y = n*d (stalls while the MAC is busy)
    set x, 0
    ljmp go
h_st:                       ; byte 011 0 ptr (d-1); S = n*d, R = 0
    in x, 3                 ; opcode (X)
    in null, 1
    out x, 2                ; ptr
    in x, 2
    out x, 3                ; d
    mput mac.mula, x
    jmp x--, l7
l7: in x, 2                 ; d-1
    out y, 7                ; n
    mput mac.mul, y         ; ACC = d * n
    mget x, mac.acc0        ; X = n*d
    set y, 0
    ljmp go
h_ldcs:                     ; byte 100 0 reg; S = 0, R = 1
    in x, 3                 ; opcode (X)
    in null, 1
    out x, 4
    in x, 4
    set x, 0
    set y, 1
    ljmp go
h_stcs:                     ; byte 110 0 reg; S = 1, R = 0
    in x, 3                 ; opcode (X)
    in null, 1
    out x, 4
    in x, 4
    set x, 1
    set y, 0
    ljmp go
h_rep:                      ; byte 101 0 00 (d-1); S = d, R = 0
    in x, 3                 ; opcode (X)
    in null, 3
    out y, 3                ; Y = d
    mov x, y
    jmp x--, l4
l4: in x, 2                 ; d-1
    mov x, y                ; X = d
    set y, 0
    ljmp go
h_key:                      ; byte 111 00000; S = 8, R = 0
    in x, 3                 ; opcode (X)
    in null, 5
    set x, 8
    set y, 0
    ljmp go
