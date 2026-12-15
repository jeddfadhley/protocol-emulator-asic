; Engine 1. Flags 0 and 1 encode trits one and two respectively.
; Flag 2 strobes a trit. Flags 3 and 5 delimit the frame.
.program bytes
frame:
    wait 1 flag 3
    mov crc, null
    mov crc, crc swap
    mov crc, null
    set y, 16               ; byte slots left, including CRC
    set x, 1
    mov isr, x
    in null, 7              ; byte sentinel begins at bit 7

pair:
    wake flag 5
    wait 1 flag 2
    skip !flag 5
    jmp finish
    mov osr, y              ; save remaining space
    set x, 0
    skip !flag 0
    set x, 3
    skip !flag 1
    set x, 6
    wait 1 flag 2
    set y, 0
    skip !flag 0
    set y, 1
    skip !flag 1
    set y, 2
    mov x, x + y            ; 3a + b
    set y, 8
    skip x!=y
    jmp bad                 ; 2,2
    mov y, osr
    mov osr, x
    out null, 13            ; leave just the group, MSB first

bit:
    out x, 1
    in x, 1                 ; also clocks CRC-8
    mov x, isr
    skip xneg
    jmp more
    jmp !y, bad             ; seventeenth byte

    ; Keep the newest byte in CRC_X. Only its predecessor is known
    ; to be payload. Each data word retains the sentinel at bit 15.
    mov crc, crc swap
    mov isr, crc
    mov crc, x
    mov crc, crc swap
    mov x, isr
    jmp !x, first
    push
first:
    set x, 1
    mov isr, x
    in null, 7
    jmp y--, more
more:
    jmp !osre, bit
    jmp pair
bad:
    set flag, 7
    jmp bad

finish:
    ; Constant latency for every valid pad length. At +399 the WAIT
    ; woke on flag 5. Here it is +402 relative to the final fall.
    clr flag, 5
    mov x, y
    set y, 15
    skip x<y                ; 0..14 slots left, so 2..16 bytes
    jmp bad
    mov y, isr
    set x, 16
    mov x, x + x
    mov x, x + x
    mov x, x + x            ; sentinel with zero pad bits
    skip x==y
    mov x, x + x            ; try one zero
    skip x==y
    mov x, x + x            ; try two zeros
    ljmp x!=y, bad

    ; The transmitted CRC drives the LFSR to zero, which stays
    ; zero through padding. Commit with a zero word.
    mov x, crc
    jmp !x, commit
    ljmp bad
commit:
    mov isr, null
    push                    ; +421, reaches packet RAM at +422
    ljmp frame
