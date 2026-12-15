.program swl4
; One tick per sample. SET controls STB, MOV PINS writes D0..D2.
; TX words are a byte count followed by that many zero-extended bytes.
.wrap_target
    pull block
    mov y, osr              ; Y counts data bytes including the current one
    set x, 10
    in x, 4
    set x, 5
    in x, 4
    in null, 8
    mov crc, isr            ; 0xA500, independent of the previous ISR

; Times t are relative to the last STB fall, when there is one.
next_byte:
    jmp !y, check_byte      ; t=3
    pull block              ; t=4
    out null, 7             ; discard padding, leaving one leading zero
    out null, 1             ; CRC_OUT with poly 0x0100 rotates on a zero
    mov isr, osr            ; save payload in bits 15..8
    set x, 7
feed:
    out null, 1             ; eight more rotates XOR in the byte MSB first
    jmp x--, feed
    mov osr, isr [2]        ; t=25, reset OSR count for two nibbles

nibble:
    mov x, osr              ; t=28, X sign selects the pulse width
    out isr, 4              ; only one-bit OUTs feed CRC
    mov pins, isr [29]      ; t=30, only bits 0..2 reach the pins
    set pins, 1 [19]        ; t=60, rise
    skip xneg
    jmp fall [18]           ; 20 + 1 + 19 = 40 even if cancelled
    nop [31]                ; long pulse adds 32 + 8
    nop [7]
fall:
    set pins, 0             ; t=0
    jmp !osre, second       ; t=1, threshold 8
    jmp y--, next_byte      ; t=2, falls through after check byte
    nop [26]
    mov pins, null          ; t=30, return data to idle
    skip txdata             ; DMA has had both check pulses to refill
    push block              ; acknowledge the batch only when TX is empty
    set x, 11 [17]
gap:
    jmp x--, gap [31]       ; 12 * 32 ticks, wrap at t=435
.wrap

second:
    jmp nibble [25]         ; t=2 -> 28
check_byte:
    mov osr, crc            ; t=4, check is in bits 15..8
    jmp nibble [22]         ; t=5 -> 28
