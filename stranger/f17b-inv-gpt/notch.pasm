.program notch
; One tick = 5 clocks. Every slot takes 100 ticks.
; DMA supplies N, address, then N bytes, each in its own word.
.wrap_target
    pull
    mov y, osr              ; Y counts data bytes still to load
    pull
    mov isr, osr
    in y, 4                 ; concatenate address and length
    in null, 8
    mov osr, isr            ; transmit from the high byte, MSB first
    mov crc, null

    set pins, 1       [31]  ; HEADER, FRAME rises with MARK low
    nop               [31]
    nop               [31]
    jmp frame          [2]

; At tick 99 the lines are opposite. Copy MARK to FRAME at tick 0.
frame:
    jmp pin, high
    set pins, 0
    jmp symbol
high:
    set pins, 3        [1]
symbol:
    out x, 2                ; tick 2, X = v
    mov isr, y              ; save byte counter

; CRC is scratch storage with automatic CRC updates disabled.
; The low byte of 7*CRC + v + 1 is the next CHECK accumulator.
; During CHECK itself the result is ignored, OSR has the saved byte.
    mov y, crc
    mov y, y + y            ; 2x
    mov y, y + crc          ; 3x
    mov y, y + y            ; 6x
    mov y, y + crc          ; 7x
    mov y, y + x
    mov crc, y
    set y, 1
    mov y, y + crc
    mov crc, y         [4]  ; tick 13

; A skipped MOV still takes its full time. Exactly one toggles MARK.
    set y, 0
    skip x!=y
    mov pins, ~pins   [17]  ; tick 20
    set y, 1
    skip x!=y
    mov pins, ~pins   [17]  ; tick 40
    set y, 2
    skip x!=y
    mov pins, ~pins   [17]  ; tick 60
    set y, 3
    skip x!=y
    mov pins, ~pins         ; tick 80

    mov y, isr
    jmp !osre, same_byte    ; tick 82, threshold is eight bits
    mov x, y
    skip !xneg
    jmp end_message         ; Y was -1, just finished CHECK
    jmp y--, next_data      ; zero falls through and becomes -1
    mov isr, crc
    jmp align_byte
next_data:
    pull
    mov isr, osr
align_byte:
    in null, 8              ; tick 89, move low byte to high half
    mov osr, isr       [7]
    jmp frame
same_byte:
    jmp frame         [15]  ; tick 83, reach frame at 99

end_message:
    nop               [13]  ; tick 86, finish the last slot
    set pins, 0       [18]  ; final FRAME fall, MARK already low
    set x, 15
gap:
    jmp x--, gap      [29]  ; 19 + 1 + 16*30 = 500 ticks idle
    push                    ; one completion per message
.wrap
