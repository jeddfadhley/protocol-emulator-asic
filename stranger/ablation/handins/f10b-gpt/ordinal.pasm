.program ordinal
; Each tick is 2 clocks. OUT shifts left, IN shifts right.
; Page 0 controls the frame. X = byte index, Y = last index (0 for check).
.wrap_target
frame:
    pull
    out y, 8                ; data length, leaving tag at top of OSR
    set x, 7
    mput mac.mula, x
    set x, 1
    mput mac.mul, x         ; start ACC at 7
    mov y, y + x

    set pins, 7 [19]        ; SOF 3210
    set pins, 3 [19]
    set pins, 1 [19]
    set pins, 0 [31]
    jmp payload [9]

next_byte:
    mov x, ~x [19]
    jmp x--, incremented
incremented:
    mov x, ~x               ; ~(~i - 1) = i + 1
payload:
    pull ifempty
    mov isr, osr
    in null, 8              ; copy top byte without shifting OSR
    mput mac.mula, x
    mput mac.macc, isr
high:
    page 1
    out pc, 4               ; rising edges
high_end:
    set pins, 15 [31]
    page 2 [15]
    out pc, 4               ; falling edges
low_end:
    set pins, 0 [17]
    jmp !y, eof
    jmp x!=y, next_byte

    ; 256 = 5 mod 251. Fold ACC (at most 34687) to at most 930.
    mget osr, mac.acc0
    out isr, 8
    out x, 8
    mov x, x + isr
    mov x, x + isr
    mov x, x + isr
    mov x, x + isr
    mov x, x + isr

    ; Subtract 251 until negative (at most four times), then add it back.
    set y, 5
    mov isr, ~y             ; 0xFFFA
    in isr, 8               ; 0xFAFF
    in null, 8              ; ISR = 250
    mov y, ~isr             ; Y = -251
    mov x, x + y
    skip xneg
    mov x, x + y
    skip xneg
    mov x, x + y
    skip xneg
    mov x, x + y
    mov x, x + isr
    set y, 1
    mov x, x + y
    set y, 0
    in x, 8
    mov osr, isr
    jmp high

eof:
    nop [30]
    set pins, 8 [19]        ; EOF 3012
    set pins, 9 [19]
    set pins, 11 [19]
    set pins, 15 [21]
    set x, 23
quiet:
    jmp x--, quiet [29]
.wrap

    ; Align the first dispatch table to PC 64.
    nop
    nop

; Each table starts with 16 jump targets for OUT PC,4. The label digits
; give the toggle order. SET drives the cumulative levels on Q3..Q0.
; Every LJMP takes 2 ticks, so [17] followed by LJMP takes 20 ticks.

; Page 1, rise (first edge)
    jmp rise0123            ; 0
    jmp rise0132            ; 1
    jmp rise0213            ; 2
    jmp rise0231            ; 3
    jmp rise0312            ; 4
    jmp rise0321            ; 5
    jmp rise1023            ; 6
    jmp rise1032            ; 7
    jmp rise1203            ; 8
    jmp rise1230            ; 9
    jmp rise1302            ; A
    jmp rise1320            ; B
    jmp rise2013            ; C
    jmp rise2031            ; D
    jmp rise2103            ; E
    jmp rise2130            ; F
rise0123:
    set pins, 1 [17]
    ljmp rise0123_rest
rise0132:
    set pins, 1 [17]
    ljmp rise0132_rest
rise0213:
    set pins, 1 [17]
    ljmp rise0213_rest
rise0231:
    set pins, 1 [17]
    ljmp rise0231_rest
rise0312:
    set pins, 1 [17]
    ljmp rise0312_rest
rise0321:
    set pins, 1 [17]
    ljmp rise0321_rest
rise1023:
    set pins, 2 [17]
    ljmp rise1023_rest
rise1032:
    set pins, 2 [17]
    ljmp rise1032_rest
rise1203:
    set pins, 2 [17]
    ljmp rise1203_rest
rise1230:
    set pins, 2 [17]
    ljmp rise1230_rest
rise1302:
    set pins, 2 [17]
    ljmp rise1302_rest
rise1320:
    set pins, 2 [17]
    ljmp rise1320_rest
rise2013:
    set pins, 4 [17]
    ljmp rise2013_rest
rise2031:
    set pins, 4 [17]
    ljmp rise2031_rest
rise2103:
    set pins, 4 [17]
    ljmp rise2103_rest
rise2130:
    set pins, 4 [17]
    ljmp rise2130_rest

; Page 2, fall (first edge)
    jmp fall0123            ; 0
    jmp fall0132            ; 1
    jmp fall0213            ; 2
    jmp fall0231            ; 3
    jmp fall0312            ; 4
    jmp fall0321            ; 5
    jmp fall1023            ; 6
    jmp fall1032            ; 7
    jmp fall1203            ; 8
    jmp fall1230            ; 9
    jmp fall1302            ; A
    jmp fall1320            ; B
    jmp fall2013            ; C
    jmp fall2031            ; D
    jmp fall2103            ; E
    jmp fall2130            ; F
fall0123:
    set pins, 14 [17]
    ljmp fall0123_rest
fall0132:
    set pins, 14 [17]
    ljmp fall0132_rest
fall0213:
    set pins, 14 [17]
    ljmp fall0213_rest
fall0231:
    set pins, 14 [17]
    ljmp fall0231_rest
fall0312:
    set pins, 14 [17]
    ljmp fall0312_rest
fall0321:
    set pins, 14 [17]
    ljmp fall0321_rest
fall1023:
    set pins, 13 [17]
    ljmp fall1023_rest
fall1032:
    set pins, 13 [17]
    ljmp fall1032_rest
fall1203:
    set pins, 13 [17]
    ljmp fall1203_rest
fall1230:
    set pins, 13 [17]
    ljmp fall1230_rest
fall1302:
    set pins, 13 [17]
    ljmp fall1302_rest
fall1320:
    set pins, 13 [17]
    ljmp fall1320_rest
fall2013:
    set pins, 11 [17]
    ljmp fall2013_rest
fall2031:
    set pins, 11 [17]
    ljmp fall2031_rest
fall2103:
    set pins, 11 [17]
    ljmp fall2103_rest
fall2130:
    set pins, 11 [17]
    ljmp fall2130_rest

; Page 3, rise (second and third edges, then a common fourth)
rise0123_rest:
    set pins, 3 [19]
    set pins, 7 [17]
    ljmp high_end
rise0132_rest:
    set pins, 3 [19]
    set pins, 11 [17]
    ljmp high_end
rise0213_rest:
    set pins, 5 [19]
    set pins, 7 [17]
    ljmp high_end
rise0231_rest:
    set pins, 5 [19]
    set pins, 13 [17]
    ljmp high_end
rise0312_rest:
    set pins, 9 [19]
    set pins, 11 [17]
    ljmp high_end
rise0321_rest:
    set pins, 9 [19]
    set pins, 13 [17]
    ljmp high_end
rise1023_rest:
    set pins, 3 [19]
    set pins, 7 [17]
    ljmp high_end
rise1032_rest:
    set pins, 3 [19]
    set pins, 11 [17]
    ljmp high_end
rise1203_rest:
    set pins, 6 [19]
    set pins, 7 [17]
    ljmp high_end
rise1230_rest:
    set pins, 6 [19]
    set pins, 14 [17]
    ljmp high_end
rise1302_rest:
    set pins, 10 [19]
    set pins, 11 [17]
    ljmp high_end
rise1320_rest:
    set pins, 10 [19]
    set pins, 14 [17]
    ljmp high_end
rise2013_rest:
    set pins, 5 [19]
    set pins, 7 [17]
    ljmp high_end
rise2031_rest:
    set pins, 5 [19]
    set pins, 13 [17]
    ljmp high_end
rise2103_rest:
    set pins, 6 [19]
    set pins, 7 [17]
    ljmp high_end
rise2130_rest:
    set pins, 6 [19]
    set pins, 14 [17]
    ljmp high_end

; Page 4, fall (second and third edges, then a common fourth)
fall0123_rest:
    set pins, 12 [19]
    set pins, 8 [17]
    ljmp low_end
fall0132_rest:
    set pins, 12 [19]
    set pins, 4 [17]
    ljmp low_end
fall0213_rest:
    set pins, 10 [19]
    set pins, 8 [17]
    ljmp low_end
fall0231_rest:
    set pins, 10 [19]
    set pins, 2 [17]
    ljmp low_end
fall0312_rest:
    set pins, 6 [19]
    set pins, 4 [17]
    ljmp low_end
fall0321_rest:
    set pins, 6 [19]
    set pins, 2 [17]
    ljmp low_end
fall1023_rest:
    set pins, 12 [19]
    set pins, 8 [17]
    ljmp low_end
fall1032_rest:
    set pins, 12 [19]
    set pins, 4 [17]
    ljmp low_end
fall1203_rest:
    set pins, 9 [19]
    set pins, 8 [17]
    ljmp low_end
fall1230_rest:
    set pins, 9 [19]
    set pins, 1 [17]
    ljmp low_end
fall1302_rest:
    set pins, 5 [19]
    set pins, 4 [17]
    ljmp low_end
fall1320_rest:
    set pins, 5 [19]
    set pins, 1 [17]
    ljmp low_end
fall2013_rest:
    set pins, 10 [19]
    set pins, 8 [17]
    ljmp low_end
fall2031_rest:
    set pins, 10 [19]
    set pins, 2 [17]
    ljmp low_end
fall2103_rest:
    set pins, 9 [19]
    set pins, 8 [17]
    ljmp low_end
fall2130_rest:
    set pins, 9 [19]
    set pins, 1 [17]
    ljmp low_end
