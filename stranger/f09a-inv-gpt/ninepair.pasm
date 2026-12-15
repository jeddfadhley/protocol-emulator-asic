.program ninepair
; Engine 0, one tick per sample. SET addresses DATA only.
; TX stream per message: n, then ceil(n/16) words, first bit at bit 15.
; Autopull at 16 bits, shift left, no automatic CRC steps.
    set pins, 0
    set pindirs, 1
.wrap_target
    pull block              ; discard any unused bits from the last word
    out x, 16
    jmp x--, init           ; X = remaining bits minus one
init:
    mov crc, null
    mov crc, crc swap       ; H = B = 0
    set y, 1
    mov crc, y              ; V = A = 1
    set y, 8
    mov isr, y              ; MARKER
    jmp emit

; Each pair returns here 20 + 25*b samples after the falling edge.
; Every path to the next rising edge takes 30 more samples.
resume:
    skip !flag 1
    jmp close               ; after C2
    skip !flag 0
    jmp second_check        ; after C1
    skip !xneg
    jmp checks              ; after last payload group

; 6 decision ticks above + 14 for grouping + 7 for sums + 3 to dispatch.
; Each decrement targets the following instruction, even on underflow.
; A skipped OUT takes its tick and contributes a zero without pulling.
group:
    mov isr, null
    out y, 1
    in y, 1
    jmp x--, bit_two
bit_two:
    set y, 0
    skip xneg
    out y, 1
    in y, 1
    jmp x--, bit_three
bit_three:
    set y, 0
    skip xneg
    out y, 1
    in y, 1
    jmp x--, sums
sums:
    mov y, isr
    mov y, y + crc
    mov crc, y              ; A += group
    mov crc, crc swap
    mov y, y + crc
    mov crc, y              ; B += updated A
    mov crc, crc swap
emit:
    page 1
    mov pc, isr             ; index 0..8 into the table at word 64

; After g groups, X = n - 1 - 3*g = -1 - p. Include p in both sums.
; Only the bottom three bits of each sum matter.
checks:
    mov x, ~x               ; keep p for closing
    mov y, crc
    mov y, y + x
    mov isr, null
    in y, 3                 ; C1
    mov crc, crc swap
    mov y, y + crc
    mov crc, y              ; save final B in V
    set flag, 0
    jmp emit [11]           ; 6 + 10 + 11 + 3

second_check:
    mov isr, null
    in crc, 3               ; C2
    set flag, 1
    jmp emit [19]           ; 4 + 4 + 19 + 3

close:
    nop [27]                ; 2 + 28
    set pins, 1 [24]
closing_high:
    jmp x--, closing_high [24]  ; total high = 25 + 25*(p+1)
    set pins, 0
    clr flag, 0
    clr flag, 1
    set y, 31
gap:
    jmp y--, gap [31]       ; 32 * 32 idle samples before acknowledgement
    push block
.wrap

; Page 1. The table selects the high entry point by row and low by column.
; Rewriting the same level extends its run by another 25 samples.
pairs:
    jmp ss
    jmp sm
    jmp sl
    jmp ms
    jmp mm
    jmp ml
    jmp ls
    jmp lm
    jmp ll

ls: set pins, 1 [24]
ms: set pins, 1 [24]
ss: set pins, 1 [24]
    jmp low_s [24]

lm: set pins, 1 [24]
mm: set pins, 1 [24]
sm: set pins, 1 [24]
    jmp low_m [24]

ll: set pins, 1 [24]
ml: set pins, 1 [24]
sl: set pins, 1 [24]
    jmp low_l [24]

low_l:
    set pins, 0 [24]
low_m:
    set pins, 0 [24]
low_s:
    set pins, 0 [17]
    ljmp resume             ; 18 + 2 ticks, plus 25 per low class
