.program seg7_hex
; Hex digit (0-15) -> 7-segment display, all seven segments change on one clock.
; Segment k (A=0 .. G=6) is pin OUT_BASE + k.
; Config: out_base = A pin, out_count = 7. Host: drive pins idle at the
; separator pattern (A only) before starting.
; Each TX FIFO word is one digit 0-15 (only the low 4 bits may be set).
; The digit is shown for 32 ticks, then the separator "A only" (a pattern the
; decoder does not know, so it shows nothing) for 8 ticks, so that two equal
; digits in a row are two changes.
.define TBL 8                   ; must equal the address of label 'table'
.wrap_target
top:
    pull block
    mov x, osr                  ; x = d
    mov y, x
    mov x, x + y                ; 2d
    mov x, x + y                ; 3d (each table entry is 3 words)
    set y, TBL
    mov x, x + y
    mov pc, x                   ; jump to table entry d
table:                          ; set x, segments[6:5]; set y, segments[4:0]
    set x, 1                    ; 0: 0x3F  ABCDEF
    set y, 31
    jmp show
    set x, 0                    ; 1: 0x06  BC
    set y, 6
    jmp show
    set x, 2                    ; 2: 0x5B  ABDEG
    set y, 27
    jmp show
    set x, 2                    ; 3: 0x4F  ABCDG
    set y, 15
    jmp show
    set x, 3                    ; 4: 0x66  BCFG
    set y, 6
    jmp show
    set x, 3                    ; 5: 0x6D  ACDFG
    set y, 13
    jmp show
    set x, 3                    ; 6: 0x7D  ACDEFG
    set y, 29
    jmp show
    set x, 0                    ; 7: 0x07  ABC
    set y, 7
    jmp show
    set x, 3                    ; 8: 0x7F  ABCDEFG
    set y, 31
    jmp show
    set x, 3                    ; 9: 0x6F  ABCDFG
    set y, 15
    jmp show
    set x, 3                    ; A: 0x77  ABCEFG
    set y, 23
    jmp show
    set x, 3                    ; b: 0x7C  CDEFG
    set y, 28
    jmp show
    set x, 1                    ; C: 0x39  ADEF
    set y, 25
    jmp show
    set x, 2                    ; d: 0x5E  BCDEG
    set y, 30
    jmp show
    set x, 3                    ; E: 0x79  ADEFG
    set y, 25
    jmp show
    set x, 3                    ; F: 0x71  AEFG
    set y, 17
    jmp show
show:
    mov isr, null
    in x, 2
    in y, 5                     ; isr = x << 5 | y
    mov pins, isr      [31]     ; all 7 segments at once
    set x, 1
    mov pins, x        [7]      ; separator: A only (unknown to the decoder)
.wrap
