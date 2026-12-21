; Shift MSB first. Each PUSH gives one byte, except 0xffff ends a frame.
.program bytes
.define DATA 0
.define BIT_READY 1
.define END_MSG 2
.define ERROR 7

frame:
    set y, 16                   ; byte slots left
byte:
    set x, 7                    ; remaining bit index
bit:
    wake flag END_MSG
    wait 1 flag BIT_READY
    skip !flag END_MSG
    jmp finish
    jmp !y, bad                 ; bit 129
    skip flag DATA
    in null, 1
    skip !flag DATA
    in crc, 1                   ; CRC holds a constant one
    jmp x--, bit
    push
    jmp y--, byte               ; Y was positive
finish:
    clr flag, END_MSG
    mov osr, y
    set y, 7
    jmp x!=y, bad               ; incomplete byte
    mov y, osr
    set x, 16
    skip x!=y
    jmp bad                     ; no complete byte
    mov isr, ~null
    push
    jmp frame
bad:
    set flag, ERROR
    jmp bad
