.program staircase
.trap error

; Shared flags: 0 fatal error, 1 request long low, 2 length field,
; 3 check field. MAC scratch RAM 0..3 = staircase widths times 16,
; 4..6 = digit constants, 8..9 = S limits. DMA output starts at 32.

; Page 0. X at the start of a wait is the complement of the last
; timestamp. TIME reads for the two endpoints differ in offset by one
; tick after the first run. Add 1 for that run and 2 thereafter.
start:
    set x, 0
    mput mac.pw, x
    mov crc, null
    set flag, 2
    clr flag, 3
    wait 1 pin 0
    mov x, ~time
    mov isr, x                      ; save first edge for S
    wait 0 pin 0 timeout
    mov x, x + time
    mov osr, ~time
    set y, 1
    mov x, x + y
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mput mac.wr, x
    mov x, osr

    wait 1 pin 0 timeout
    mov x, x + time
    mov osr, ~time
    set y, 2
    mov x, x + y
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mput mac.wr, x
    mov x, osr

    wait 0 pin 0 timeout
    mov x, x + time
    mov osr, ~time
    set y, 2
    mov x, x + y
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mput mac.wr, x
    mov x, osr

    wait 1 pin 0 timeout
    mov x, x + time
    mov osr, ~time
    set y, 2
    mov x, x + y
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mput mac.wr, x
    mov y, ~osr
    mov y, y + isr                  ; Y = S
    ljmp calibrate

error:
    set flag, 0
    jmp error
    nop ; page padding
    nop
    nop
    nop
    nop
    nop
    nop

; Page 1. Let Q = floor(S/4). A width n is k units exactly if
; 16*n + Q - k*S, interpreted unsigned, is less than 2*Q + 1.
calibrate:
    mov x, y
    set y, 8
    mput mac.rd, y
    mget y, mac.rdq
    skip x>=y
    jmp bad_s
    set y, 9
    mput mac.rd, y
    mget y, mac.rdq
    skip x<y
    jmp bad_s
    mov y, x
    mov isr, ::y
    in null, 2
    mov x, ::isr                    ; Q
    mov isr, x
    set x, 1
    mov x, x + isr
    mov x, x + isr
    mput mac.wr, x                  ; 4 = 2*Q+1
    jmp y--, negate
negate:
    mov y, ~y
    mput mac.wr, y                  ; 5 = -S
    mov x, isr
    mov x, x + y
    mov x, x + y
    mput mac.wr, x                  ; 6 = Q-2*S
    set x, 4
    mput mac.pa, x
    set x, 0
    mput mac.bias, x                ; cache words 4 and 5 in ACC
    set x, 6
    mput mac.rd, x                  ; keep word 6 in RDQ
    set x, 16
    mov isr, ::x                    ; sentinel bit 11 for a nibble
    ljmp digit
bad_s:
    ljmp error
    nop ; page padding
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

; Page 2. Exactly two one-bit INs per digit feed both the MSB-first
; byte assembler and CRC-8. OSR keeps the timestamp across all paths.
digit:
    mov x, osr
    wait any edge 0 timeout
    mov x, x + time
    mov osr, ~time
    set y, 2
    mov x, x + y
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mget y, mac.rdq
    mov x, x + y
    mget y, mac.acc0
    skip x>=y
    jmp pair00
    mget y, mac.acc1
    mov x, x + y
    mget y, mac.acc0
    skip x>=y
    jmp pair01
    mget y, mac.acc1
    mov x, x + y
    mget y, mac.acc0
    skip x>=y
    jmp pair10
    mget y, mac.acc1
    mov x, x + y
    mget y, mac.acc0
    skip x<y
    jmp bad_digit
    set x, 1
    in x, 1
    in x, 1
    jmp assembled
pair00:
    in null, 1
    in null, 1
    jmp assembled
pair01:
    set x, 1
    in null, 1
    in x, 1
    jmp assembled
pair10:
    set x, 1
    in x, 1
    in null, 1
assembled:
    mov x, isr
    skip xneg
    jmp digit
    ljmp field
bad_digit:
    ljmp error
    nop ; page padding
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

; Page 3. Strip bit 15. The unused low half of the CRC register holds
; the number of payload bytes remaining minus one. Swap only between INs.
field:
    skip !flag 3
    jmp check
    set y, 1
    mov y, ::y
    mov x, x + y
    skip !flag 2
    jmp length

    mov isr, x
    push
    mov crc, crc swap
    mov y, crc
    jmp y--, more
    set flag, 3
more:
    mov crc, y
    mov crc, crc swap
    jmp new_byte
length:
    clr flag, 2
    mov crc, crc swap
    mov crc, x
    mov crc, crc swap
    set y, 1
    mov x, x + y
    mov isr, x
    push                            ; N, then N payload words
new_byte:
    set x, 1
    mov isr, x
    in null, 7                      ; sentinel bit 7, no CRC step
    ljmp digit

check:
    mov x, crc                      ; residue including check must be zero
    jmp !x, end_pulse
    ljmp error
end_pulse:
    mov x, osr
    wait 0 pin 0 timeout
    mov x, x + time
    set flag, 1                     ; ask low_guard to enforce the gap
    set y, 2
    mov x, x + y
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mget y, mac.rdq
    mov x, x + y
    mget y, mac.acc1
    mov x, x + y
    mov x, x + y
    mov x, x + y
    mov x, x + y                    ; 16*n + Q - 6*S
    mget y, mac.acc0
    skip x<y
    jmp bad_end
    ljmp stairs
bad_end:
    ljmp error
    nop ; page padding
    nop
    nop
    nop
    nop
    nop
    nop

; Page 4. Use the long low to validate the saved staircase. Restore Q
; from word 6 and -S. Compare all four runs before accepting a new frame.
stairs:
    mget x, mac.acc1
    mov x, x + x
    mov x, ~x
    set y, 1
    mov x, x + y
    mget y, mac.rdq
    mov x, x + y
    mov isr, x                      ; Q

    set x, 0
    mput mac.rd, x
    mget y, mac.acc1
    mget x, mac.rdq
    mov x, x + isr
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov x, x + y                    ; 8U
    mget y, mac.acc0
    skip x<y
    jmp bad_stairs

    set x, 1
    mput mac.rd, x
    mget y, mac.acc1
    mget x, mac.rdq
    mov x, x + isr
    mov y, y + y
    mov y, y + y
    mov x, x + y                    ; 4U
    mget y, mac.acc0
    skip x<y
    jmp bad_stairs

    set x, 2
    mput mac.rd, x
    mget y, mac.acc1
    mget x, mac.rdq
    mov x, x + isr
    mov x, x + y
    mov x, x + y                    ; 2U
    mget y, mac.acc0
    skip x<y
    jmp bad_stairs

    set x, 3
    mput mac.rd, x
    mget y, mac.acc1
    mget x, mac.rdq
    mov x, x + isr
    mov x, x + y
    mov x, x + y                    ; 2U
    mget y, mac.acc0
    skip x<y
    jmp bad_stairs
    ljmp start
bad_stairs:
    ljmp error
