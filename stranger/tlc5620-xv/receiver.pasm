.program tlc5620
; CLK = GPIO 8, DATA = IN_BASE 9, LOAD = JMP_PIN 10.
start:
    wait 1 gpio 10          ; LOAD released, ready for a new word
.wrap_target
    wake !pin               ; LOAD falling also ends the CLK-high wait
    wait 1 gpio 8
    jmp pin, sample         ; LOAD still high means we saw CLK high

    mov osr, isr
    out isr, 11             ; OUT_RIGHT keeps only A1 A0 RNG D7..D0
    push block              ; one word per LOAD, clear ISR
    jmp start

sample:
    wait 0 gpio 8           ; first low after CLK high
    in pins, 1              ; shift DATA into bit 0, MSB first
.wrap
