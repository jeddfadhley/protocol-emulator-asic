.program t55xx
.trap gap

; OSR = 1 for appending a one and incrementing the frame length Y.
; CRC shifts are disabled. Use CRC as a constant for X - 24.
    set x, 1
    mov osr, x
    set x, 23
    mov crc, ~x
    wait 1 gpio 8             ; initial power-up
    mov x, ~null              ; negative X marks sustained carrier

powered:
    set y, 0
power_cycle:
    wait 0 gpio 8
    wait 1 gpio 8 timeout
    jmp power_cycle

; Only timed waits can get here. Power followed by a gap starts a
; frame. Otherwise X = 64 - pulses, so X < 24 means a long burst.
gap:
    skip xneg
    jmp data
    jmp burst
data:
    mov x, x + crc
    skip xneg
    in null, 1
    skip !xneg
    in osr, 1
    mov y, y + osr

burst:
    set x, 16
    mov x, x + x
    mov x, x + x
    wait 1 gpio 8             ; first rise after a gap
rise:
    jmp x--, fall             ; 65th rise falls through with X = -1

; Autopush sent the full 16-bit words. Every allowed frame length
; leaves a partial word. Append its data, then the total bit count.
    push block
    mov isr, y
    push block
    jmp powered
fall:
    wait 0 gpio 8
    wait 1 gpio 8 timeout
    jmp rise
