.program seesaw
; One tick per sample. Y counts remaining data bytes including the
; current one. Y = 0 during the check byte. Flags 0 and 1 are the low
; and high bits of the symbol index, both clear at each byte boundary.
.wrap_target
    pull
    mov y, osr
    mov isr, y             ; initial check = length
    pull                   ; first two bytes, earlier byte high
    set x, 31
prime:
    jmp x--, prime [31]    ; give the FIFO a head start while idle

rotate:
    in isr, 8              ; copy the low check byte into both halves
    in null, 1             ; high half now holds rotl8(check, 1)
pulse_a:
    set pins, 1 [31]
    nop [7]

; While timing each gap, serialize two data bits and update the check.
; Read the top ISR bit by reversing it into X bit 0. Complement for a
; one data bit, then shift the XOR result back into the bottom of ISR.
gap:
    set pins, 0 [31]
    out x, 1
    jmp !x, high_zero
    mov x, ::isr [31]
    mov x, ~x [31]
    nop [31]
    nop [31]
    jmp high_done [22]     ; 151 ticks for one vs 1 for zero
high_zero:
    mov x, ::isr
high_done:
    in x, 1
    out x, 1
    jmp !x, low_zero
    mov x, ::isr [31]
    mov x, ~x [31]
    jmp low_done [11]      ; 76 ticks for one vs 1 for zero
low_zero:
    mov x, ::isr
low_done:
    in x, 1 [8]            ; elapsed = 48 + 75 * symbol

; Each route to the next rising edge takes 12 more ticks.
    skip flag 0
    jmp to_b
    clr flag, 0
    skip flag 1
    jmp halfway
    clr flag, 1            ; byte complete, new check in ISR bits 7..0
    jmp y--, more
    jmp last_a [4]

more:
    jmp !y, check
    pull ifempty           ; only after both bytes of the word
    jmp rotate
check:
    in isr, 8
    mov osr, isr           ; transmit check, ignore further ISR updates
    jmp pulse_a [1]
halfway:
    set flag, 1
    jmp pulse_a [5]
to_b:
    set flag, 0 [9]
    set pins, 2 [31]
    jmp gap [7]

last_a:
    set pins, 1 [31]
    nop [7]
    set pins, 0 [31]
    set x, 25
idle:
    nop [31]
    nop [31]
    jmp x--, idle [31]     ; 32 + 1 + 26 * 96 = 2529 low before wrap
.wrap
