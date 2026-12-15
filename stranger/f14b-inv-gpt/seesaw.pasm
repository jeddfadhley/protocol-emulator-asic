.program seesaw
; One tick = 5 clocks. SET drives A and B together. DMA supplies n, b0, ...
; CRC_OUT with polynomial 0x0100 rotates the upper byte for every OUT of
; one bit, XORing that bit into the new LSB. Wider OUTs do not clock it.
.wrap_target
    pull block
    mov isr, osr
    in null, 8
    mov crc, isr            ; seed = n in the upper byte
    set y, 1
    mov y, y + osr          ; n data bytes and one check byte

boundary:
    set pins, 1             ; A starts a byte, or terminates the frame
    jmp y--, prepare        ; test before decrement
    nop [5]                 ; final A high for 1 + 1 + 6 ticks
    set pins, 0
    set x, 19
idle:
    jmp x--, idle [24]      ; 20 * 25 ticks = 2500 clocks of idle
    push block              ; signal completion, then wait for the next n
.wrap

prepare:
    jmp !y, check_byte
    pull block              ; byte in low 8 bits, high 8 bits zero
    out null, 7
    out null, 1             ; feed one zero for the extra rotate
    mov osr, osr            ; data now at top, reset OUT count
    jmp gap_a               ; 8 ticks from boundary to gap_a
check_byte:
    mov osr, crc            ; snapshot before shifting out the check itself
    jmp gap_a [3]           ; same 8 ticks

midpoint:
    nop                     ; balance the jump to boundary below
    set pins, 1 [7]         ; A halfway through the byte
gap_a:
    set pins, 0 [7]         ; base gap = 8 + 4 ticks
    out x, 1
    jmp !x, a_low
    nop [29]                ; high bit adds 30 ticks
a_low:
    out x, 1
    jmp !x, pulse_b
    nop [14]                ; low bit adds 15 ticks

pulse_b:
    set pins, 2 [7]
    set pins, 0 [5]         ; base gap = 6 + 4 + 2 ticks
    out x, 1
    jmp !x, b_low
    nop [29]
b_low:
    out x, 1
    jmp !x, half_done
    nop [14]
half_done:
    jmp !osre, midpoint     ; OUT count 4, still two pairs left
    jmp boundary            ; OUT count 8, byte done
