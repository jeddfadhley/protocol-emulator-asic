.program check
; uio[2:0] dispatch table. Normal strobes are 5 (one) and 7 (zero).
; Even addresses are the final length check. Only 0 checks the CRC.
; A failure clears the clean-stop bit left by edges on uio[3].
    mov osr, isr             ; address 0, also entered with ISR zero at boot
    jmp check
fail:
    set pins, 0              ; 2
    jmp init
    jmp fail                 ; 4
    jmp !x, feedback         ; 5
    jmp normal               ; 6, distinguish by uio[0]
    jmp !x, normal           ; 7

; Low byte of ISR holds the remainder. For feedback 1, form
; {old[6:4], ~old[3:1], old[0], 1}, i.e. (old << 1) XOR 0x1d.
feedback:
    mov osr, isr
    out y, 1
    mov osr, ~osr
    out x, 3
    mov isr, ~osr
    in x, 3
    in y, 1
    in pins, 1
.wrap_target
next:
    mov osr, isr
    out null, 7
    out x, 1
    wait 1 flag 1
    mov osr, pins
    out pc, 3
normal:
    jmp pin, shift
    jmp fail
shift:
    in null, 1
    jmp next [3]
check:
    out x, 8
    jmp x--, fail
init:
    set x, 4                 ; 0xff after four implicit leading zero bits
    mov isr, x
    set x, 11
    in x, 4
.wrap
