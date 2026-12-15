; RAILFLIP-T2 receiver, engine 2: the alternating-polynomial CRC-8.
;
; Config (handin.py): CLKDIV 0, X = 128, CRC register = 255, Y = 255; this
; engine owns the MAC. Packet RAM words 0..767 hold a next-state table
; (written once by setup(), before the signal; it does not depend on any
; message):
;   state Y = base_p + R, R the 8-bit CRC register, p the parity of the next
;   bit's index j (base_0 = 0, base_1 = 384). A bit b reads the word at
;   Y + 128 b (= base_p + (R xor b<<7) mod 256, so f = bit 7 of it), which is
;   base_(1-p) + ((R << 1) & 0xFF xor f * P_p), P_0 = 0x07, P_1 = 0x31.
; Start: Y = 255 (j = 0, R = 0xFF). After the 6+16k message bits and the
; 8 CRC bits (an even count) R is 0 exactly when the CRC matches, so Y = 0.
;
; Engine 1 raises flag 5 for every bit to feed (the value is flag 1, from
; engine 0) and flag 6 at the end of a frame: then this engine raises flag 2
; if Y != 0, raises flag 4 (answer ready) and starts over at Y = 255.
.program rx_crc

.wrap_target
loop:
    wake flag 6                 ; end of frame ...
    wait 1 flag 5               ; ... or a bit to feed
    skip !flag 6
    jmp answer
    skip !flag 1
    mov y, y + x                ; bit 1: + 128
    mput mac.rd, y
    mget y, mac.rdq             ; next state
.wrap
answer:
    clr flag, 6
    jmp !y, good
    set flag, 2                  ; CRC wrong
good:
    set flag, 4
    mov y, crc                  ; 255: R = 0xFF, j = 0
    jmp loop
