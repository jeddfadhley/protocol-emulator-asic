.program portrait
.trap reject
.define LONG 4
.define END 0
.define HIGH 1
.define SECOND 2
.define ODD 3
.define TIMING 5
.define ERROR 7
; RAM 0..15 output, 16..31 timing scratch, 32.. run lengths + zero.
; X/Y alternate as timestamps. End WAIT at t, read ~TIME at t+2,
; add TIME at u+1. The result is u-t-2, corrected by CRC=2.
    jmp pin, reject
    set x, 16
    mov x, x + x
    mput mac.pw, x
    set x, 2
    mov crc, x
    ; Cap the number of stored runs, including gaps.
    set x, 1
    mov isr, x
    in null, 8
    mov osr, isr
    in null, 3              ; saturate long gaps at 2048
idle:
    wake flag END
    wait 1 pin 0
    nop
    mov x, ~time
    jmp pin, high
    jmp finish
high:
    wait 0 pin 0 timeout
    mov x, x + time
    mov y, ~time
    mov x, x + crc
    mput mac.wr, x
    mov x, osr
    jmp !x, reject
    jmp x--, counted
counted:
    mov osr, x
    wake flag END
    wait 1 pin 0
    mov y, y + time
    mov x, ~time
    mov y, y + crc
    skip !flag LONG
    mov y, isr
    mput mac.wr, y
    jmp pin, high
    jmp finish
reject:
    set flag, ERROR
park:
    jmp park
finish:
    mov isr, null
    mput mac.wr, isr
    set x, 16
    mov x, x + x
    mov crc, x
    mput mac.pw, x
    ljmp start_frame
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
; @page
; CRC is the read pointer. PW follows it, annotating each width
; with the number of halves in bits 15:12 for the timing pass.
; CRC_X holds the number of decoded messages.
start_frame:
    mov x, crc
    mput mac.rd, x
    set y, 1
    mov x, x + y
    mov crc, x
    mget x, mac.rdq
    jmp !x, complete
    set y, 3
    mov isr, y
    in null, 12
    mov x, x + isr
    mput mac.wr, x
    ; Prepend a sentinel and treat the last raw 10 as a synthetic
    ; Manchester zero. At most 1 + 1 + 8 + 4 + 1 + 1 = 16 bits.
    set y, 1
    mov isr, y
    clr flag, HIGH
    set flag, SECOND
    clr flag, ODD
run:
    mov x, crc
    mput mac.rd, x
    set y, 1
    mov x, x + y
    mov crc, x
    mget x, mac.rdq
    jmp !x, invalid
    mov osr, isr
    ; d >= 512 can only be idle. Timing rules subsequently
    ; exclude the entire interval between 208 and 1956.
    set y, 1
    mov isr, y
    in null, 9
    mov y, isr
    skip x<y
    jmp gap
    ; Split at 144 ticks. The two allowed intervals are disjoint.
    set y, 9
    mov isr, y
    in null, 4
    mov y, isr
    skip x<y
    jmp two
    set y, 1
    ljmp expand
two:
    set y, 2
    ljmp expand
gap:
    skip !flag HIGH
    jmp invalid
    skip !flag SECOND
    jmp invalid
    skip flag ODD
    jmp invalid
    mput mac.wr, x
    ljmp fields
invalid:
    ljmp reject
complete:
    mov isr, null
    mput mac.wr, isr
    set x, 1
    mput mac.give, x
    mov crc, crc swap
    mov isr, crc
    push
    set flag, TIMING
    ljmp park
; @page
expand:
    mov isr, y
    in null, 12
    mov x, x + isr
    mput mac.wr, x
    mov isr, osr
    skip flag SECOND
    jmp first_half
    ; A pair always changes level. If this is a double run,
    ; the other half starts the next pair.
    mov x, isr
    skip !xneg
    jmp bad_pair
    skip flag HIGH
    jmp zero
    set x, 1
    in x, 1
    skip flag ODD
    jmp was_even
    clr flag, ODD
    jmp shifted
was_even:
    set flag, ODD
    jmp shifted
zero:
    in null, 1
shifted:
    set x, 2
    jmp x!=y, boundary
    jmp toggle
boundary:
    clr flag, SECOND
    jmp toggle
first_half:
    set x, 1
    jmp x!=y, bad_pair
    set flag, SECOND
toggle:
    skip flag HIGH
    jmp low_done
    clr flag, HIGH
    ljmp run
low_done:
    set flag, HIGH
    ljmp run
bad_pair:
    ljmp reject

fields:
    ; Retain the next read address in the accumulator.
    mov x, crc
    mput mac.mula, x
    set y, 1
    mput mac.mul, y
align:
    skip !osre
    jmp bad_pair
    out x, 1
    jmp !x, align
    out null, 1
    ; Preserve A and O at the high end of CRC and ISR. Shift in
    ; their replacement snapshots at the low end as we go.
    mov crc, osr
    out null, 4
    mov isr, osr
    out null, 4
    set y, 3
    ljmp switch
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
; @page
switch:
    mov x, crc
    skip !xneg
    jmp a_one
    mov x, isr
    skip !xneg
    jmp changed
    ; 00
    in null, 1
    jmp earlier_zero
a_one:
    mov x, isr
    skip xneg
    jmp bad_map
    ; 11
    set x, 1
    in x, 1
    jmp earlier_one
changed:
    out x, 1
    jmp !x, was_off
    in null, 1
earlier_one:
    mov x, crc
    mov x, ~x
    mov x, x + x
    mov crc, ~x
    jmp next_bit
was_off:
    set x, 1
    in x, 1
earlier_zero:
    mov x, crc
    mov x, x + x
    mov crc, x
next_bit:
    jmp y--, switch
    out null, 1             ; parity already checked, including stop
    out x, 1
    jmp !x, bad_map         ; stop = 01
    jmp !osre, bad_map
    in crc, 4               ; low byte = later:earlier
    mov crc, crc swap
    mov x, crc
    set y, 16
    skip x<y
    jmp bad_map
    mput mac.pw, x
    mput mac.wr, isr
    set y, 1
    mov x, x + y
    mov crc, x
    mov crc, crc swap
    mget x, mac.acc0
    mput mac.pw, x
    mov crc, x
    ljmp start_frame
bad_map:
    ljmp reject
