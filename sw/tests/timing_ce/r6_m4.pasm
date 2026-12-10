.program m4
; timing-config: crc_fcs
; needs SHIFT.CRC_FCS (source CRC reads bitrev16(~V)); the tool has no such field.
; path A: Y = fcs(V) (labelled "CRC's value"), then CRC = Y (same label). path B: nothing.
; `mov x, crc` then reads fcs(fcs(V)) = V in A and fcs(V) in B, under equal labels.
    jmp pin, b
    mov y, crc
    mov crc, y
    jmp j
b:  nop
    nop
    nop
j:  mov x, crc
    mov y, x
    jmp !x, c
    nop [7]
c:  set pins, 1
    set pins, 0
h:  jmp h
