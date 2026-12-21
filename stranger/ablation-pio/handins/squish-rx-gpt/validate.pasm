.program validate
; Count non-wall symbols. A complete message has one per bit plus
; the reference, since every wall adds exactly one non-wall snap.
    mov isr, y             ; constant 129 from setup
.wrap_target
reset:
    mov y, isr
next:
    wait 1 flag 1          ; +20 relative to synchronized flip
    set x, 8
    jmp pin, high [15]     ; +22
; For each n from 8 through 16, the old level must hold at 5n-2.
; A new level at 5n+1 accepts this spacing, otherwise try n+1.
low:
    jmp pin, error [2]     ; +38, 43, ..., 78
    jmp pin, got           ; +41, 46, ..., 81
    jmp x--, low
    set x, 27 [3]          ; +83
gaplow:
    jmp pin, error [4]     ; +87, 93, ..., 249
    jmp x--, gaplow
    jmp end
high:
    jmp pin, check [2]
error:
    set flag, 6            ; sticky for the capture
check:
    jmp pin, more
    jmp got
more:
    jmp x--, high
    set x, 23 [4]
gaphigh:
    jmp pin, continue [5]  ; +88, 95, ..., 249
    jmp error
continue:
    jmp x--, gaphigh
end:
    clr flag, 4            ; +256 for both polarities
    mov osr, y
    out x, 3
    out null, 4
    mov y, osr
    jmp x!=y, error        ; require low 3 and high 9 bits both zero
.wrap
got:
    mov osr, x             ; X = 16 - n
    out x, 3
    jmp !x, next           ; exclude 8 and 16
    jmp y--, next          ; too many symbols if Y was already zero
    jmp error
