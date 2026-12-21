.program wires
; One tick is four clocks. Request a group from ordinal at relative tick 0.
.wrap_target
    wait 1 flag 2
    set pins, 7 [9]         ; SOF 3210
    set pins, 3 [9]
    set pins, 1 [9]
low:
    set pins, 0 [7]
request:
    set flag, 1 [3]
    jmp pin, eof [1]        ; 4: pin 7 distinguishes EOF
    mov x, pins [1]         ; 6: first
    mov y, pins             ; 8: second
    mov osr, pins           ; 9: also contains third if even
    mov isr, ~null
    in pins, 3              ; 11: third if odd
    out null, 4 [1]
    jmp pin, odd            ; 14: pin 7 now holds the low bit
    mov isr, osr
    mov pc, ::pins          ; 16: dispatch on the current Q levels
; Reversed input bits 15..10 are Q3..Q0, pin 15, pin 14 in low-to-high
; order. This yields PC 16 if Q is low, 31 if high.
rise:
    mov pins, x [9]
    mov pins, y [9]
    mov pins, isr [9]
    set pins, 15 [5]
    jmp request
eof:
    set flag, 3 [10]        ; tick 6, tell check to start its guard time
    set pins, 8 [9]         ; tick 17, EOF 3012
    set pins, 9 [9]
    set pins, 11 [9]
    set pins, 15
.wrap
odd:
    mov pc, ::pins [1]      ; same timing as the even path
fall:
    mov pins, ~x [9]
    mov pins, ~y [9]
    mov pins, ~isr [8]
    jmp low
    jmp fall                ; PC 31
