.program crc_xor
.wrap_target
    pull block
    mov crc, null
    set x, 15
bit:
    out null, 1
    jmp x--, bit
    mov isr, crc
    push block
.wrap
