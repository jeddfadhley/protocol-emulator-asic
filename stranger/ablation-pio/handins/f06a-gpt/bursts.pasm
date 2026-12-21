.program bursts
; CLK on gpio 8, DAT at IN_BASE 9. OSR is empty outside a frame.
.wrap_target
    wait 1 gpio 8
seen:
    set y, 4
more:
    jmp y--, pulse             ; decrement even on fall-through
pulse:
    wait 0 gpio 8
    ; From this fall, sample DAT at +2 and CLK at +39 and +60.
    mov isr, ~y
    in pins, 1 [4]
    mov x, isr [31]
    jmp pin, bad [20]
    jmp pin, more
    ; ISR = 2(n-5)+d. End is 0, start is 1, data are -8..-1.
    jmp x--, nonend
    jmp !osre, close
nonend:
    jmp !x, start
    jmp !osre, send
bad:
    set flag, 7
close:
    set pins, 2 [2]
    set flag, 1
    out y, 16 [4]              ; empty OSR, recover 17
gap:
    jmp pin, bad [29]          ; +72, +103, ... +599
    jmp y--, gap
.wrap
send:
    mov osr, isr
    out null, 13
bit:
    out pins, 1 [1]            ; MSB first, bit on uio[0]
    set flag, 1 [10]           ; strobe at +68/+108/+148
guard:
    jmp pin, bad [25]          ; +79/+119/+159 (start enters at +159)
    jmp !osre, bit
    set y, 17 [1]
    mov osr, y                 ; mark frame active, save gap loop count
scan:
    jmp pin, seen              ; +189, +192, ... +240
    jmp y--, scan [1]
    ; Timeout falls into start with a full OSR, hence fails.
start:
    jmp !osre, bad [31]
    set pins, 0 [31]           ; clear end tag uio[1]
    jmp guard [31]
