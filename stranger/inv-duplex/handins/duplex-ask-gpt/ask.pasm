; ---- Page 0 ----
.program tallyhop
.trap expired
; Engine 0, one tick per sample, sole MAC owner. RAM map:
; 0 try, 1 sum, 2 tag, 3..10 bytes followed by -1,
; 11..15 constants, 16..25 YES, 26..29 NO, 30..66 ASK and zero.
; All three run lists contain nominal widths in samples (without marks).
.define SUM 1
.define TAG 2
.define MOD_C 11
.define MOD_R 12
.define MIN_GAP 13
.define MIN_YES 14
.define MIN_NO 15
.define YES 16
.define NO 26
.define ASK 30
; Flags 0 emitting check, 1 reply phase, 2 fixed NO phase,
; 3 received NO mark.
; Flags 6 and 7 are owned by idle.pasm.

    set x, MOD_C
    mput mac.pw, x
    set x, 31
    mov isr, x
    set y, 28
    in y, 5
    mov y, ~isr
    mput mac.wr, y             ; -1021
    set x, 7
    mov isr, x
    set y, 26
    in y, 5
    mov y, ~isr
    mput mac.wr, y             ; -251
    set x, 30
    mov isr, x
    set y, 10
    in y, 5
    mput mac.wr, isr           ; 970
    set x, 19
    mov isr, x
    set y, 27
    in y, 5
    mput mac.wr, isr           ; 635
    set x, 26
    mov isr, x
    set y, 3
    in y, 5
    mput mac.wr, isr           ; 835

message:
    pull                       ; byte count
    mov x, osr
    set y, TAG
    mput mac.pw, y
    pull
    mov isr, osr
    mput mac.wr, isr           ; tag
    set y, 0
    jmp x--, byte              ; convert length to loop counter
byte:
    pull
    mov isr, osr
    mput mac.wr, isr
    mov y, y + osr
    jmp x--, byte
    mov isr, ~null
    mput mac.wr, isr
    set x, 0
    mput mac.pw, x
    mput mac.wr, x
    mput mac.wr, y

; Build ASK and the only two acceptable reply patterns.
prepare:
    clr flag, 0
    clr flag, 1
    clr flag, 2
    clr flag, 3
    set y, ASK
    mput mac.pw, y
    set y, 10
    mput mac.cfg, y

; Page alignment
    nop
    nop
    nop
    nop
    nop
    nop
    nop

; ---- Page 1 ----
    set x, 0
    mput mac.rd, x
    set y, 1
    mov isr, y                 ; C starts at 1
    mov crc, y
    mov crc, crc swap          ; H = 1 (pre-increment to TAG)
    mov crc, null              ; V = class
    mget osr, mac.rdq
    out null, 14               ; try
    ljmp digit

field_done:
    skip !flag 2
    jmp ready
    skip !flag 0
    jmp check_done
    skip !flag 1
    jmp emit_check
    mov crc, crc swap
    set x, 1
    mov x, x + crc
    mov crc, x
    mov crc, crc swap
    mput mac.rd, x
    set y, TAG
    mget osr, mac.rdq
    jmp x!=y, data
    out null, 12               ; tag
    ljmp digit
data:
    mov x, ~osr
    jmp !x, emit_check
    out null, 8
    ljmp digit

emit_check:
    set flag, 0
    mov osr, isr               ; C (10 bits) or R (8)
    out null, 6
    skip !flag 1
    out null, 2
    ljmp digit
check_done:
    skip !flag 1
    jmp start_no
    set x, 0
    mput mac.wr, x             ; end ASK
    set x, YES
    mput mac.pw, x
    set x, 8
    mput mac.cfg, x
    set x, SUM
    mput mac.rd, x
    set flag, 1
    clr flag, 0
    mov crc, null
    mget osr, mac.rdq
    out null, 4                ; 12-bit total, ISR still C
    ljmp digit
ready:
    ljmp transmit
start_no:
    ljmp fixed_no

; Page alignment
    nop
    nop

; ---- Page 2 ----
; OSR holds one field MSB first. ISR holds the running check.
digit:
    out x, 2
    set y, 1
    mov y, y + x               ; d + 1
    mov x, y
    mov x, x + crc
    mov crc, x
    set x, 4
    mov x, ~x
    mov x, x + crc
    skip xneg
    mov crc, x                 ; (previous + d + 1) mod 5
    skip !flag 0
    jmp width

    mput mac.mula, isr
    mov isr, y
    set y, 19
    mov y, y + y
    jmp y--, product           ; 38 -> 37
product:
    mput mac.mul, y            ; P = check * 37
    set x, MOD_C
    skip !flag 1
    set x, MOD_R
    mget y, mac.res            ; floor(P / 1024) or floor(P / 256)
    mput mac.rd, x
    mget x, mac.rdq            ; negative modulus
    mput mac.mula, x
    mput mac.macc, y
    mov y, x
    mget x, mac.acc0
    mov x, x + isr             ; P - estimate * modulus + d + 1
reduce:
    mov isr, x
    mov x, x + y
    skip xneg
    jmp reduce

width:
    mov x, crc
    mput mac.mula, x
    set x, 30
    mov x, x + x
    mput mac.mul, x
    set y, 25
    mov y, y + y
    mov y, y + y
    mget x, mac.acc0
    mov x, x + y
    mput mac.wr, x
    jmp !osre, digit
    ljmp field_done
fixed_no:
    set flag, 2
    mov crc, null
    set x, 13
    mov isr, x
    set x, 8
    in x, 4                    ; 0xd8 = 3 1 2 0
    mov osr, isr
    out null, 8
    jmp digit

; Page alignment
    nop
    nop
    nop
    nop
    nop
    nop
    nop

; ---- Page 3 ----
transmit:
    set y, ASK
    set x, 1
    mov crc, x
    set x, 10
    mov isr, ~x
    mov osr, null
idle:
    skip !flag 6
    jmp test_line
    jmp idle
test_line:
    jmp pin, mark
    jmp idle
mark:
    set pindirs, 1 [13]        ; 14 + 2 + 15*32 + fetch(4) = 500
    set x, 14 [1]
hold:
    jmp x--, hold [31]
fetch:
    mput mac.rd, y [2]
    mget x, mac.rdq
    mov pindirs, osr
    jmp !x, window             ; zero sentinel releases after last low
    mov osr, ~osr
    mov y, y + crc
    mov x, x + isr             ; width - 11
count:
    jmp x--, count
    jmp fetch

window:
    ; The input pipeline still sees low just after release.
    wait 1 pin 0               ; synchronized E, even if LINE was held
    mov x, ~time
    wait 0 pin 0 timeout       ; E+2 through E+5200 inclusive
    mov isr, ~time             ; timestamp on mark + 1
    mov x, x + time            ; exact E to mark
    set y, MIN_GAP
    mput mac.rd, y
    mget y, mac.rdq
    skip x>=y
    jmp invalid
    mov x, isr
    wait 1 pin 0 timeout
    mov isr, ~time
    mov x, x + time            ; exact mark width
    set y, MIN_NO
    mput mac.rd, y
    mget y, mac.rdq
    skip x<y
    jmp negative
    set y, MIN_YES
    mput mac.rd, y
    mget y, mac.rdq
    skip x>=y
    jmp invalid
    jmp mark_max
negative:
    set flag, 3
mark_max:
    mov y, ~y
    mov x, x + y               ; width - minimum - 1
    set y, 16
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov y, ~y                  ; -129
    mov x, x + y               ; width - maximum
    jmp !x, receive
    skip xneg
    jmp invalid
receive:
    ljmp verify
invalid:
    ljmp discard


; ---- Page 4 ----
; Compare every edge interval with its expected nominal width.
; Matching all ten is equivalent to decoding YES, testing the sum
; and recomputing R, since hops are invertible at each step.
verify:
    set x, YES
    set y, NO
    skip !flag 3
    set x, NO
    skip !flag 3
    set y, ASK
    mov crc, x
    mov osr, y
run:
    mput mac.rd, x
    mov x, isr
    wait any edge 0 timeout
    mov isr, ~time
    mov x, x + time
    mget y, mac.rdq
    mov y, ~y
    mov x, x + y
    set y, 31
    mov x, x + y               ; width - nominal + 30
    set y, 30
    mov y, y + y
    skip x==y
    jmp range
    jmp advance
range:
    skip x<y
    jmp discard
advance:
    set x, 1
    mov x, x + crc
    mov crc, x
    mov y, osr
    jmp x!=y, run
    wake flag 7
    wait 0 pin 0               ; another run before 600 invalidates
    nop
    skip flag 7
    jmp discard
    skip !flag 3
    jmp refused
    set x, 0                   ; OK
    ljmp report
refused:
    set x, 1
    ljmp failure

expired:
    ; Window expired at E+5200 (also handles truncated bursts).
    ; Leave 3072 more clocks before even starting preparation.
    set x, 31
pause:
    nop [31]
    nop [31]
    jmp x--, pause [31]
discard:
    skip flag 7
    jmp discard
    set x, 2                   ; silent
    ljmp failure

; Page alignment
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

; ---- Page 5 ----
; X = outcome code. Retry with no host involvement unless exhausted.
failure:
    set y, 0
    mput mac.rd, y
    mov osr, x
    mget x, mac.rdq
    set y, 2
    jmp x!=y, retry
    mov x, osr
    jmp report
retry:
    set y, 0
    mput mac.pw, y
    set y, 1
    mov x, x + y
    mput mac.wr, x
    ljmp prepare

report:
    ; One RX word: result[15:14], tries[13:12], sum[11:0].
    set y, 0
    mput mac.rd, y
    mov isr, x
    mget y, mac.rdq
    set x, 1
    mov y, y + x
    in y, 2
    mput mac.rd, x
    mget y, mac.rdq
    in y, 12
    push
    ljmp message
