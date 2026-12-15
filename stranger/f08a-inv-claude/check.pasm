; OTQ-4 receiver, engine 1: the check (c = (c*11 + v + 1) mod 509).
;
; IN_BASE 14, OUT_RIGHT, CRC_OUT, CRCPOLY 0x0001, line decoder on (BITINC 0).
; CRC_X (H) = 165 from the host. TIMEOUT ends a message (about 150 ticks
; after its last event).
;
; Mask by XOR in the CRC unit: V holds the previous snapshot (pin 13 at bit
; 15, pin 12, P, A2, A1, A0 at bit 10). Feeding the new snapshot's same six
; bits in that order makes each fed bit fb = old ^ new, so V[3:0] = mask
; (P A2 A1 A0) and V[2:0] = the digit.
;
; Instead of c we keep u = c + 51 (mod 509), so u' = 11u + v (51 = 1/10 mod
; 509). The ISR is a digit delay line (it keeps the newest 16 bits): at each
; event the digit 4 events back (ISR[14:12]) is folded in, so after the last
; (closing) event exactly the 4W data digits have been folded, and
; ISR[11:3] = the 3 check digits K. The first 4 folds add 0; starting at
; u = 165 (= 51 / 11^4) they give u = 51. u stays below 560 by the fold
; u = (u mod 512) + 3 (u div 512)  (512 = 3 mod 509).
; Valid iff K + 51 - u is 0 or 509. Error: flag 6.
.program otq_check
.trap msg_end
start:
    mov crc, crc swap       ; V = 165
    mov y, crc              ; u
    mov crc, crc swap       ; H = 165 again
    mov crc, null           ; idle levels
    mov isr, null
    wait 1 flag 1 [10]      ; first event of a message (no timeout)
    jmp ev
loop:
    wait 1 flag 1 timeout [11]
ev:
    mov x, pins             ; T+16
    mov osr, ::x
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1             ; V[2:0] = digit
    in crc, 3               ; delay line
    mov crc, x              ; V = this snapshot
    mov osr, isr
    out null, 12
    out x, 3                ; p = digit 4 events back
    mov x, x + y            ; p + u
    mov y, y + y            ; 2u
    mov x, x + y            ; p + 3u
    mov y, y + y            ; 4u
    mov y, y + y            ; 8u
    mov x, x + y            ; p + 11u
    mov osr, x
    out y, 9                ; low 9 bits
    out x, 7                ; high bits
    mov y, y + x
    mov y, y + x
    mov y, y + x            ; u = low + 3 high
    jmp loop
msg_end:
    mov osr, isr
    out null, 3             ; closing digit
    out x, 9                ; K = 64 k0 + 8 k1 + k2
    mov x, ~x
    mov x, x + y            ; u - K - 1
    set y, 25
    mov y, y + y            ; 50
    jmp x!=y, try2
    jmp start               ; u - K = 51
try2:
    mov isr, null
    set y, 28
    in y, 5
    set y, 11
    in y, 4
    mov y, isr              ; 459
    mov x, x + y
    jmp !x, start           ; u - K = 51 - 509
    set flag, 6             ; check mismatch
    jmp start
