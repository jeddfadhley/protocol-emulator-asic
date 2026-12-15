; TALLY receiver, engine 1: framing, bytes and the check byte.
; Takes the events engine 0 posts in the flags (see tally_e0.pasm):
;   flag 0 = d, flags 1-2 = (n - 1), flag 3 = n is 5, flag 4 = boundary,
;   flag 5 = timing error, flag 7 = strobe
; and pushes, through the RX FIFO (DMA'd to packet RAM by channel 1):
;   0x00bb   a message byte (pushed once the next byte completes, so the
;            check byte, the last whole byte, is never pushed)
;   0x8000   end of a message that passed every check
;   0x4000   end of a rejected group (drop its bytes)
;
; Config: CLKDIV 0, SHIFT = CRC_OUT (left shifts, no autopush/autopull,
; thresholds 16), CRCPOLY = 0x0100, CRC_X = 0.
;
; Registers inside a message:
;   ISR  bits of the byte being assembled (MSB first, from bit 0 up)
;   Y    bits still missing in that byte, minus 1 (7..0)
;   OSR  the last complete byte (low 8 bits), not yet known to be data
;   CRC  V = the check c, left-justified (8-bit LFSR, poly 0x0100).
;        `out null, 1` of a 0 rotates c left by one; 8 `out null, 1` of a
;        byte b, MSB first, make c = c XOR b. A byte is fed (rotate, then
;        XOR) when the next byte completes, so at the end marker c covers
;        exactly the message bytes and OSR holds the check byte.
;        H (CRC_X) = K, the number of complete bytes.
.program tally_e1
.define R2 10                ; = r2 (`set` takes no labels; handin.py checks)
.define R1 19                ; = r1
.define R0 28                ; = r0

    ljmp idle
bit2:
    set x, 0
    skip !flag 2
    set x, 1
    in x, 1
    jmp y--, bit1
    set y, R2
    ljmp byte_done
r2:
    set y, 7
bit1:
    set x, 0
    skip !flag 1
    set x, 1
    in x, 1
    jmp y--, bit0
    set y, R1
    ljmp byte_done
r1:
    set y, 7
bit0:
    set x, 0
    skip !flag 0
    set x, 1
    in x, 1
    jmp y--, symdone
    set y, R0
    ljmp byte_done
r0:
    set y, 7
symdone:
    clr flag, 0
    clr flag, 1
    clr flag, 2
msg:
    wait 1 flag 7
    skip !flag 5
    jmp msg_err              ; timing error inside the group
    skip !flag 4
    jmp msg_cut              ; boundary before the end marker
    skip flag 3
    jmp bit2                 ; a symbol burst
    skip !flag 0
    jmp msg_err              ; (5,1) inside the group
    clr flag, 3
endp:                        ; after (5,0): only a boundary may follow
    wait 1 flag 7
    skip flag 4
    jmp msg_err              ; a burst (or an error) after the end marker
    clr flag, 4
    set x, 4
    skip x<y                 ; Y >= 5: at most 2 padding bits
    jmp reject
    mov x, isr
    jmp !x, chk_go           ; padding bits all 0
reject:
    ljmp reject_far
msg_cut:
    clr flag, 4
    ljmp reject_far
msg_err:
    ljmp err_far
chk_go:
    ljmp chk_k
    nop                      ; (padding to the page end)
    nop                      ; (padding to the page end)
    nop                      ; (padding to the page end)
    nop                      ; (padding to the page end)
; ---------------------------------------------------------------- page 1
chk_k:                       ; 2 <= K <= 16
    mov crc, crc swap
    mov x, crc
    mov crc, crc swap
    jmp x--, chk_k2
chk_k2:
    jmp x--, chk_k3
chk_k3:
    set y, 15
    skip x<y
    jmp reject_far
    out null, 8              ; OSR = check byte: c XOR check byte
chk_feed:
    out null, 1
    jmp !osre, chk_feed
    mov x, crc
    jmp !x, accept
    jmp reject_far
accept:
    set x, 1
    mov isr, ::x             ; 0x8000: message accepted
    push
    ljmp idle

idle:
    wait 1 flag 7
    skip !flag 5
    jmp bad                  ; an error before any start marker
    skip flag 3
    jmp notstart
    skip flag 0
    jmp bad                  ; (5,0) first
    clr flag, 0              ; start marker (5,1)
    clr flag, 3
    mov crc, null
    mov crc, crc swap        ; H = K = 0
    set y, 15
    mov y, y + y
    set x, 15
    mov y, y + x
    mov y, y + y             ; 90 = bitrev16(0x5A00)
    mov crc, ::y             ; V = c = 0x5A, left-justified
    set y, 7                 ; (ISR is empty: every push and restart clears it)
    ljmp msg
notstart:
    skip flag 4
    jmp bad                  ; a first burst that is not a 5-pulse burst
    clr flag, 4
    jmp idle                 ; boundary between groups
reject_far:                  ; push 0x4000, back to idle
    set x, 2
    mov isr, ::x
    push
    jmp idle
err_far:                     ; push 0x4000, ignore all until a boundary
    set x, 2
    mov isr, ::x
    push
bad:
    clr flag, 0
    clr flag, 1
    clr flag, 2
    clr flag, 3
    clr flag, 5
    wait 1 flag 7
    skip flag 4
    jmp bad
    clr flag, 4
    jmp idle

    nop                      ; (padding to the page end)
    nop                      ; (padding to the page end)
    nop                      ; (padding to the page end)
    nop                      ; (padding to the page end)
; ---------------------------------------------------------------- page 2
byte_done:                   ; 8 bits in ISR; Y = return address in page 0
    mov crc, crc swap
    mov x, crc               ; K
    jmp !x, bd_first
    mov x, ~x
    jmp x--, bd_inc
bd_inc:
    mov crc, ~x              ; K + 1
    mov crc, crc swap
    mov x, isr               ; the new byte
    mov isr, osr             ; the previous byte is a message byte:
    push                     ; report it ...
    out null, 7
    out null, 1              ; ... and feed it: rotate c left ...
bd_feed:
    out null, 1              ; ... then XOR the byte in, MSB first
    jmp !osre, bd_feed
    mov osr, x
    page 0
    mov pc, y
bd_first:
    set x, 1
    mov crc, x               ; K = 1
    mov crc, crc swap
    mov osr, isr
    mov isr, null
    page 0
    mov pc, y
