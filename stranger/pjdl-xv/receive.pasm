.program pjdl_rx
; 1 us ticks. IN_BASE and JMP_PIN both select ui_in[0].
; Shift right, autopush at 16 bits. Each word is [last:valid:byte]
; in bits 9:0. The valid bit distinguishes data from an empty FIFO read.

frame:
    set x, 2
initializer:
    wait 1 pin 0
    wait 0 pin 0
    jmp x--, initializer
    wait 1 pin 0            ; first byte's pad

.wrap_target
    ; Already high, possibly since the previous byte's last 1 bit.
    wait 0 pin 0 [31]       ; t = 0 at pad fall
    set x, 7     [31]       ; t = 32
    set y, 1     [1]        ; t = 64, valid byte
bitloop:
    in pins, 1   [21]       ; t = 66 + 44*k, LSB first
    jmp x--, bitloop [21]

    jmp pin, more           ; t = 418, inside next pad or idle
    set y, 3                ; valid and last
    in y, 8                 ; put flags above the byte and push
    jmp frame
more:
    in y, 8                 ; valid, more to come
.wrap
