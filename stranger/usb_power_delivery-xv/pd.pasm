.program pd
; CC = IN_BASE = JMP_PIN. One tick per clock, right shifts, no autoshift.
; Count the three transitions of each preamble pair (0,1).
start:
    set x, 31
pair:
    wait any edge 0
    wait any edge 0
    wait any edge 0
    jmp x--, pair

    set y, 0                ; ordered set, then Y counts nibbles per word
    set x, 19               ; read all four K-codes
bit:
    wait any edge 0 [31]    ; t=0, bit boundary
    jmp pin, high [31]      ; t=32, level before any mid-bit transition
    nop [31]
    nop [9]
    in pins, 1              ; t=106, changed iff high
    jmp sampled
high:
    nop [31]
    nop [9]
    mov osr, ~pins          ; t=106, changed iff low
    in osr, 1
sampled:
    jmp x--, bit
    mov osr, isr
    jmp !y, ordered
    out null, 11            ; the last five bits are ISR[15:11]
    page 1
    out pc, 5               ; 4b5b table

; The last two K-codes distinguish all seven legal ordered sets.
; K3 in X, K4 in OSR. K4 bit 0 distinguishes S3 from S2 or R2.
ordered:
    out null, 6
    out x, 5
    set y, 24               ; S1
    jmp x!=y, other
    out x, 1
    set y, 0                ; S1 S2 -> SOP
    skip xodd
    set y, 2                ; S1 S3 -> SOP''
    jmp emit
other:
    set y, 6                ; S3
    jmp x!=y, special
    out x, 1
    set y, 4                ; S3 S2 -> SOP''_Debug
    skip xodd
    set y, 1                ; S3 S3 -> SOP'
    jmp emit
special:
    set y, 7                ; R1
    jmp x!=y, debug
    out x, 1
    set y, 5                ; R1 R2 -> Hard_Reset
    skip xodd
    set y, 6                ; R1 S3 -> Cable_Reset
    jmp emit
debug:
    set y, 3                ; R2 S3 -> SOP'_Debug
emit:
    mov isr, y
    push
    mov x, y
    set y, 5
    skip x<y
    jmp finish
    jmp word
full:
    push                    ; header, object halves and CRC halves
word:
    set y, 4
nibble:
    set x, 4
    jmp bit

; Ignore the trailing transition(s), then arm during idle.
finish:
    set x, 13
settle:
    jmp x--, settle [31]
    jmp start

; Align the computed branch table with page 1.
    nop
    nop
    nop

; Table indices 0..8 are unused by data and EOP. Use them for packing.
; CRC stepping is disabled. CRC holds the partial 16-bit word while ISR
; collects a symbol. Four right shifts by four discard all older bits.
pack:
    mov isr, crc
    in x, 4
    mov crc, isr
    jmp y--, check
check:
    ljmp !y, full
    ljmp nibble
    nop

    jmp d1                  ; 09
    jmp d4
    jmp d5
    jmp end_packet
    jmp end_packet          ; 0d EOP
    jmp d6
    jmp d7
end_packet:
    ljmp finish             ; 10..11
    jmp d8                  ; 12
    jmp d9
    jmp d2
    jmp d3
    jmp da
    jmp db
    jmp end_packet          ; 18
    jmp end_packet
    jmp dc
    jmp dd
    jmp de
    jmp df
    jmp d0
    jmp end_packet          ; 1f

d0: set x, 0
    jmp pack
d1: set x, 1
    jmp pack
d2: set x, 2
    jmp pack
d3: set x, 3
    jmp pack
d4: set x, 4
    jmp pack
d5: set x, 5
    jmp pack
d6: set x, 6
    jmp pack
d7: set x, 7
    jmp pack
d8: set x, 8
    jmp pack
d9: set x, 9
    jmp pack
da: set x, 10
    jmp pack
db: set x, 11
    jmp pack
dc: set x, 12
    jmp pack
dd: set x, 13
    jmp pack
de: set x, 14
    jmp pack
df: set x, 15
    jmp pack
