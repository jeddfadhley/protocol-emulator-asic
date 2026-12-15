.program frames
; Two instances each record six parameter counts. X starts at 0 or 5,
; Y at 7, CRC at 1 (constant), JMP_PIN is D/CX. SCL is GPIO 9.
    jmp !x, first
bypass:
    wait 0 gpio 8
    wait 1 gpio 8
    jmp x--, bypass         ; skip six whole CSX frames on engine 2

first:
    wait 0 gpio 9
    wait 1 gpio 9
    jmp y--, first          ; first byte of the group is always a command
    set x, 0
    wait 0 gpio 9
    wait 1 gpio 9           ; D7 of next byte
    set y, 4                ; four FIFO slots
    jmp d7low

; A parameter adds one to X. Common path for frames 1 through 5.
param:
    mov x, x + crc
    wait 0 gpio 9
    wait 1 gpio 9           ; D7
d7low:
    wait 0 gpio 9
    wait 1 gpio 9           ; D6
d6low:
    wait 0 gpio 9
    wait 1 gpio 9           ; D5
    wait 0 gpio 9
    wait 1 gpio 9           ; D4
    wait 0 gpio 9
    wait 1 gpio 9           ; D3
    wait 0 gpio 9
    wait 1 gpio 9           ; D2
    wait 0 gpio 9
    wait 1 gpio 9           ; D1
    wait 0 gpio 9
    wait 1 gpio 9           ; D0
    jmp pin, param
    jmp !y, sixth           ; command 6 leaves count 5 in X

; Commands 2..5. Save the previous count during the next byte.
    wait 0 gpio 9
    wait 1 gpio 9           ; D7
    mov isr, x
    push
    wait 0 gpio 9
    wait 1 gpio 9           ; D6
    set x, 0
    jmp y--, d6low          ; Y was nonzero

.wrap_target
sixth:
    wait 0 gpio 9
    wait 1 gpio 9           ; D7
    wait 0 gpio 9
    wait 1 gpio 9           ; D6
    wait 0 gpio 9
    wait 1 gpio 9           ; D5
    wait 0 gpio 9
    wait 1 gpio 9           ; D4
    wait 0 gpio 9
    wait 1 gpio 9           ; D3
    wait 0 gpio 9
    wait 1 gpio 9           ; D2
    wait 0 gpio 9
    wait 1 gpio 9           ; D1
    wait 0 gpio 9
    wait 1 gpio 9           ; D0
    jmp pin, last_param
done:
    jmp done                ; next group's command
last_param:
    mov y, y + crc
.wrap
