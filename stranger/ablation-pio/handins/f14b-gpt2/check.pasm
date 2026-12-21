.program check
; One tick = 1 clock. Bus is pins 8..15, so OSR receives it MSB first.
.wrap_target
    wait 1 flag 0
    mov osr, pins
    out y, 8
    mov isr, y              ; low byte is c = n
    jmp y--, data           ; n >= 1
data:
    wait 1 flag 1
    in isr, 8               ; duplicate c in both halves
    mov osr, isr
    out x, 1                ; c[7]
    in x, 1                 ; low byte now rotl8(c, 1)
    mov osr, pins           ; latch b before reusing bus

bit:
    mov pins, isr           ; expose current bit 7 on JMP_PIN
    out x, 1
    jmp pin, invert
    jmp append
invert:
    mov x, ~x
append:
    in x, 1                 ; low bit of X is the XOR
    jmp !osre, bit          ; PULL_THRESH = 8
    jmp y--, data
    mov pins, isr           ; final check ready for transmitter
.wrap
