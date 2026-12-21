; SEESAW framer (engine 0): splits the bytes into 2-bit symbols, counts them,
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
; symbol 0: data bits 7-6
    out x, 1            ; data bit, MSB first (autopull)
    clr flag, 1
    skip !xodd
    set flag, 1         ; symbol bit 1
    mov y, x
    mov x, isr          ; ISR[15] = next bit of rotate_left_8(c, 1)
    skip !xneg
    mov y, ~y           ; XOR: flip the data bit when that bit is 1
    in y, 1             ; the new check bit enters at the bottom
    out x, 1            ; data bit, MSB first (autopull)
    clr flag, 0
    skip !xodd
    set flag, 0         ; symbol bit 0
    mov y, x
    mov x, isr          ; ISR[15] = next bit of rotate_left_8(c, 1)
    skip !xneg
    mov y, ~y           ; XOR: flip the data bit when that bit is 1
    in y, 1             ; the new check bit enters at the bottom
    set flag, 2         ; token valid
    wait 1 flag 3       ; engine 1 has read it
; symbol 1: data bits 5-4
    out x, 1            ; data bit, MSB first (autopull)
    clr flag, 1
    skip !xodd
    set flag, 1         ; symbol bit 1
    mov y, x
    mov x, isr          ; ISR[15] = next bit of rotate_left_8(c, 1)
    skip !xneg
    mov y, ~y           ; XOR: flip the data bit when that bit is 1
    in y, 1             ; the new check bit enters at the bottom
    out x, 1            ; data bit, MSB first (autopull)
    clr flag, 0
    skip !xodd
    set flag, 0         ; symbol bit 0
    mov y, x
    mov x, isr          ; ISR[15] = next bit of rotate_left_8(c, 1)
    skip !xneg
    mov y, ~y           ; XOR: flip the data bit when that bit is 1
    in y, 1             ; the new check bit enters at the bottom
    set flag, 2         ; token valid
    wait 1 flag 3       ; engine 1 has read it
; symbol 2: data bits 3-2
    out x, 1            ; data bit, MSB first (autopull)
    clr flag, 1
    skip !xodd
    set flag, 1         ; symbol bit 1
    mov y, x
    mov x, isr          ; ISR[15] = next bit of rotate_left_8(c, 1)
    skip !xneg
    mov y, ~y           ; XOR: flip the data bit when that bit is 1
    in y, 1             ; the new check bit enters at the bottom
    out x, 1            ; data bit, MSB first (autopull)
    clr flag, 0
    skip !xodd
    set flag, 0         ; symbol bit 0
    mov y, x
    mov x, isr          ; ISR[15] = next bit of rotate_left_8(c, 1)
    skip !xneg
    mov y, ~y           ; XOR: flip the data bit when that bit is 1
    in y, 1             ; the new check bit enters at the bottom
    set flag, 2         ; token valid
    wait 1 flag 3       ; engine 1 has read it
; symbol 3: data bits 1-0
    out x, 1            ; data bit, MSB first (autopull)
    clr flag, 1
    skip !xodd
    set flag, 1         ; symbol bit 1
    mov y, x
    mov x, isr          ; ISR[15] = next bit of rotate_left_8(c, 1)
    skip !xneg
    mov y, ~y           ; XOR: flip the data bit when that bit is 1
    in y, 1             ; the new check bit enters at the bottom
    out x, 1            ; data bit, MSB first (autopull)
    clr flag, 0
    skip !xodd
    set flag, 0         ; symbol bit 0
    mov y, x
    mov x, isr          ; ISR[15] = next bit of rotate_left_8(c, 1)
    skip !xneg
    mov y, ~y           ; XOR: flip the data bit when that bit is 1
    in y, 1             ; the new check bit enters at the bottom
    set flag, 2         ; token valid
    wait 1 flag 3       ; engine 1 has read it
    in isr, 8           ; ISR = c:c, c = the new check value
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
