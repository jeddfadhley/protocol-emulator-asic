.program gapquad
; One clock per tick. Use the inactive CRC register as a constant.
    mov isr, ~null
    set x, 5
    in x, 8
    mov crc, isr             ; 0xff05 = -251

.wrap_target
    pull block               ; first raw byte of a new DMA transfer
    set y, 24
idle:
    jmp y--, idle [31]       ; 25 * 32 clocks high, even on the first frame

    set pins, 0 [23]         ; start pulse = 24 + 3 + 128 + 1 + 4 = 160
    set x, 0                 ; running residue
    mov isr, x               ; number of data dibits sent
    set y, 3
start:
    jmp y--, start [31]
    out null, 8              ; discard upper half of RAM word

next_dibit:
    set y, 1
    mov y, y + isr
    mov isr, y               ; one-based weight
    out y, 2                 ; MSB first
data_high:
    set pins, 1
    mov x, x + isr [6]       ; add weight once per T
    jmp y--, data_high [31]  ; 1 + 7 + 32 clocks, repeated d+1 times

    set pins, 0 [21]         ; 22 clocks, then 8 to reduce, then 10 to rise
    ; X <= 250 + 4*64 = 506. Try subtracting 251 twice.
    ; Restore the old X on underflow. Each attempt costs four ticks.
    mov y, x
    mov x, x + crc
    skip !xneg
    mov x, y
    mov y, x
    mov x, x + crc
    skip !xneg
    mov x, y

    jmp !osre, same_byte     ; 1 + 5 + 4
    skip txdata              ; DMA has had at least four symbols to refill
    jmp checksum             ; last byte, 1 + 2 + 1 + 5 + 1
    pull block               ; another byte, 1 + 2 + 3 + 4
    out null, 8
    jmp next_dibit
same_byte:
    jmp next_dibit [4]

checksum:
    mov osr, x
    out null, 8 [4]
check_dibit:
    out y, 2
check_high:
    set pins, 1 [7]
    jmp y--, check_high [31]
    set pins, 0 [31]
    jmp !osre, check_dibit [6]
    nop                      ; final low also lasts 32 + 7 + 1
    set pins, 1
    push block               ; acknowledge completion with data dibit count
.wrap
