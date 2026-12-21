.program tallyhop
.trap timeout
; Single engine, one tick per sample. Only the direction of LINE changes.
; RAM[0] holds the complemented E timestamp. RAM[1..36] holds prefixes
; through each digit, reused for 10 reply digits. RX DMA starts at 128.
; Flag 0 means the timeout belongs to the digit loop. Flag 1 selects YES.

; Qualify idle at power-up and discard the rest of any invalid burst.
discard:
    clr flag, 0
    wait 1 pin 0
    wait 0 pin 0 timeout
    jmp discard
timeout:
    jmp pin, quiet
    jmp discard
quiet:
    skip !flag 0
    jmp end_ask
idle:
    clr flag, 0
    wait 0 pin 0
    mov x, ~time
    wait 1 pin 0 timeout
    mov x, x + time
    mov osr, ~time
    ; X = mark - 1. Accept 435..565 samples in the device clock.
    set y, 13
    mov isr, y
    set y, 18
    in y, 5
    mov y, isr
    skip x>=y
    jmp discard
    set y, 17
    mov isr, y
    set y, 21
    in y, 5
    mov y, isr
    skip x<y
    jmp discard

    mov crc, null       ; V is previous class, H is number of digits
    mov crc, crc swap
    mov crc, null
    mov isr, null
    set y, 1
    mput mac.pw, y
    set flag, 0
    ljmp next_run
end_ask:
    mov x, osr
    set y, 0
    mput mac.pw, y
    mput mac.wr, x
    mov crc, crc swap
    mov x, crc
    set y, 12
    skip x>=y
    jmp invalid
    mov osr, x
    out y, 2
    ljmp !y, count_ok
invalid:
    ljmp idle
count_ok:
    set y, 4
    mov y, ~y
    mov x, x + y        ; count - 5, index of last payload digit
    mov crc, x
    mov crc, crc swap   ; H holds last index
    mov crc, null
    set x, 18
    mov x, x + x
    set y, 1
    mov x, x + y
    mput mac.mula, x    ; A remains 37 for both checks
    mov isr, ~null
    in null, 8
    set x, 3
    in x, 2             ; ISR = -1021
    set x, 1
    ljmp check_digit

next_run:
    mov x, osr
    wait any edge 0 timeout
    mov x, x + time     ; width - 2 (start stamp taken one tick later)
    mov osr, ~time
    set y, 16
    mov y, ~y
    mov y, y + y
    mov y, y + y
    mov x, x + y        ; width - 70
    skip !xneg
    jmp bad_run
    set y, 29
    mov y, ~y
    mov y, y + y        ; -60
    mov x, x + y
    skip !xneg
    jmp class0
    mov x, x + y
    skip !xneg
    jmp class1
    mov x, x + y
    skip !xneg
    jmp class2
    mov x, x + y
    skip !xneg
    jmp class3
    mov x, x + y
    skip !xneg
    jmp class4
    jmp !x, class4
bad_run:
    ljmp discard
class0:
    set x, 0
    jmp hop
class1:
    set x, 1
    jmp hop
class2:
    set x, 2
    jmp hop
class3:
    set x, 3
    jmp hop
class4:
    set x, 4
hop:
    mov y, crc
    ljmp x!=y, different
    ljmp discard
different:
    mov crc, x
    mov y, ~y
    mov x, x + y
    set y, 5
    skip !xneg
    mov x, x + y
    in x, 2
    mov crc, crc swap
    set y, 1
    mov y, y + crc
    mov crc, y
    mov crc, crc swap
    set x, 18
    mov x, x + x
    skip x>=y
    jmp too_many
    mput mac.wr, isr
    ljmp next_run
too_many:
    ljmp discard

check_digit:
    mput mac.mul, x
    set y, 1
    mov y, y + crc
    mput mac.rd, y
    mov crc, y
    set x, 1
    mget osr, mac.rdq
    out y, 2
    mov y, y + x
    mget x, mac.acc0
    mov x, x + y
    ; 1024 = 3 mod 1021. One fold gives at most 1023+3*36.
    mov osr, x
    out x, 10
    mov x, x + osr
    mov x, x + osr
    mov x, x + osr
    mov y, x
    mov x, x + isr
    skip !xneg
    mov x, y
    mov osr, x
    mov x, crc
    mov crc, crc swap
    mov y, crc
    mov crc, crc swap
    skip x==y
    jmp more_digits
    ljmp verify
more_digits:
    mov x, osr
    ljmp check_digit
verify:
    set y, 5
    mov y, y + crc
    mput mac.rd, y
    mov x, osr
    clr flag, 1
    mget osr, mac.rdq
    out y, 10
    ljmp x!=y, schedule
    mov crc, crc swap
    mov crc, x          ; H will hold C
    mov crc, crc swap
    set x, 3
    mput mac.rd, x
    mget isr, mac.rdq   ; try and tag
    mov osr, isr
    out null, 4
    out y, 2
    ljmp x!=y, accepted
    ljmp idle           ; try 3 with a matching C

accepted:
    set flag, 1
    set x, 6
    mov x, ~x
    mov x, x + crc      ; last - 7 = 4 * (n - 1)
    mov osr, x
    out null, 2
    set x, 1
    mov x, x + osr
    in x, 3
    push                ; header: try[8:7], tag[6:3], size[2:0]
    mov y, crc
    mov crc, null
    set x, 7
byte_loop:
    mput mac.rd, x
    mget osr, mac.rdq
    out isr, 8
    mov osr, x
    mov x, crc
    mov x, x + isr
    mov crc, x
    push
    mov x, osr
    ljmp x!=y, another_byte
    ljmp sum_ready
another_byte:
    set x, 4
    mov x, x + osr
    ljmp byte_loop

sum_ready:
    mov isr, crc
    in null, 4           ; total left aligned
    mov crc, crc swap
    mov x, crc           ; R starts at C
    set y, 1
    mput mac.pw, y
    set y, 5
    mov crc, y           ; loop counter
    mov crc, crc swap
    set y, 31
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov crc, y
    set y, 2
    mov y, y + crc
    mov crc, ~y          ; -251
reply_digit:
    mput mac.mul, x
    mov osr, isr
    out null, 14
    out y, 2
    in null, 2
    mput mac.wr, y
    set x, 1
    mov y, y + x
    mget x, mac.acc0
    mov x, x + y
    ; 256 = 5 mod 251. Two folds reduce even the first step
    ; (seed up to 1020) to at most 255 + 5*3.
    mov osr, x
    out x, 8
    mov x, x + osr
    mov x, x + osr
    mov x, x + osr
    mov x, x + osr
    mov x, x + osr
    mov osr, x
    out x, 8
    mov x, x + osr
    mov x, x + osr
    mov x, x + osr
    mov x, x + osr
    mov x, x + osr
    mov y, x
    mov x, x + crc
    skip !xneg
    mov x, y
    mov crc, crc swap
    mov y, crc
    ljmp y--, more_total
    mov isr, x
    in null, 8
    set y, 3
append_r:
    mov osr, isr
    out null, 14
    out x, 2
    mput mac.wr, x
    in null, 2
    ljmp y--, append_r
    ljmp schedule
more_total:
    mov crc, y
    mov crc, crc swap
    ljmp reply_digit

schedule:
    set x, 0
    mput mac.rd, x
    ; 2464 = (2 * 32 + 13) * 32
    set y, 2
    mov isr, y
    set y, 13
    in y, 5
    in null, 5
    mov y, isr
    mget osr, mac.rdq
until_reply:
    mov x, osr
    mov x, x + time      ; X = this clock - E - 5, modulo 65536
    skip x>=y
    jmp until_reply
    mov y, y + y         ; conservative deadline guard at 4928
    skip x<y
    jmp late
    ; X = 2464 + phase, where phase is 0..3. The next loop
    ; takes 14 - phase ticks. Keep either reply on the same clock.
    mov x, ~x
    mov x, x + isr
    set y, 14
    mov x, x + y
    skip !xneg
    set x, 0
align:
    jmp x--, align
    skip flag 1
    jmp no
    ljmp yes
late:
    ljmp discard
no:
    nop [1]              ; balance ljmp yes
    set pindirs, 1 [29]
    set x, 28 [28]
no_mark:
    jmp x--, no_mark [28]
    set pindirs, 0 [19]
    set x, 8 [31]
no_a:
    jmp x--, no_a [31]
    set pindirs, 1 [31]
    set x, 2 [31]
no_b:
    jmp x--, no_b [31]
    set pindirs, 0 [19]
    set x, 8 [31]
no_c:
    jmp x--, no_c [31]
    set pindirs, 1 [24]
    set x, 1 [24]
no_d:
    jmp x--, no_d [24]
    set pindirs, 0
    ljmp discard

yes:
    set pindirs, 1 [19]
    nop [14]
    set x, 20 [31]
yes_mark:
    jmp x--, yes_mark [29]
    set x, 1
    set y, 0
    mov crc, null
send_run:
    ; 40 fixed ticks, plus two 30*(class+1) delay loops.
    mov pindirs, crc [14]
    mov crc, ~crc
    mput mac.rd, x
    mov isr, x
    set x, 1
    mget osr, mac.rdq
    mov y, y + osr
    mov y, y + x
    set x, 4
    mov osr, ~x
    skip x>=y
    mov y, y + osr
    mov x, y
delay_a:
    jmp x--, delay_a [29]
    mov x, y
delay_b:
    jmp x--, delay_b [29]
    mov x, isr
    mov osr, y
    set y, 10
    jmp x!=y, advance [4]
    nop [3]              ; match the four instructions at advance
    set pindirs, 0
    ljmp discard
advance:
    set y, 1
    mov x, x + y
    mov y, osr
    jmp send_run
