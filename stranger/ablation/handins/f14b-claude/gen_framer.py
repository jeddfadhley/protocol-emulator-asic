"""Convenience only: writes framer.pasm (unrolls its 8 data-bit blocks)."""
import os

bit = '''    out x, 1            ; data bit, MSB first (autopull)
    clr flag, {f}
    skip !xodd
    set flag, {f}         ; symbol bit {f}
    mov y, x
    mov x, isr          ; ISR[15] = next bit of rotate_left_8(c, 1)
    skip !xneg
    mov y, ~y           ; XOR: flip the data bit when that bit is 1
    in y, 1             ; the new check bit enters at the bottom
'''
s = '''; SEESAW framer (engine 0): splits the bytes into 2-bit symbols, counts them,
; computes and appends the check byte, marks the end of the message.
; Input words: n, then the n data bytes, two per word, first byte in [15:8].
; To engine 1: flags 0/1 = symbol bits 0/1, flag 4 = "no more gaps",
; flag 2 = token valid; flag 3 comes back when the token has been read.
; OUT and IN shift left (MSB first), autopull at 16, no autopush.
; The multiply unit is only a down counter: ACC = bytes left, A = 1.
.program seesaw_framer
    set x, 1
    mput mac.mula, x
.wrap_target
    pull                ; header n (drops an unused odd half word)
    out x, 16           ; n; the OSR is now empty, the next OUT autopulls
    mput mac.mul, x     ; ACC = n
    mov isr, x          ; c = n
    in isr, 8           ; ISR = c:c
byte:
    in null, 1          ; ISR[15:8] = rotate_left_8(c, 1)
'''
for k in range(4):
    s += f'; symbol {k}: data bits {7-2*k}-{6-2*k}\n' + bit.format(f=1) + bit.format(f=0)
    s += '    set flag, 2         ; token valid\n    wait 1 flag 3       ; engine 1 has read it\n'
s += '''    in isr, 8           ; ISR = c:c, c = the new check value
    mov x, ~null
    mput mac.macc, x    ; ACC -= 1
    mget x, mac.acc0
    ljmp !x, check
    ljmp byte
check:
    mov osr, isr        ; c in the top byte
    set y, 3
chk:
    out x, 1
    clr flag, 1
    skip !xodd
    set flag, 1
    out x, 1
    clr flag, 0
    skip !xodd
    set flag, 0
    set flag, 2
    wait 1 flag 3
    jmp y--, chk
    set flag, 4         ; end token
    set flag, 2
    wait 1 flag 3       ; returned after the end gap
.wrap
'''
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'framer.pasm'), 'w').write(s)
